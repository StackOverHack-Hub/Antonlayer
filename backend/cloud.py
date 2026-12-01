"""AWS hosts the interface and access gate. All application work stays local."""

import asyncio
import base64
import hmac
import json
import os
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request as URLRequest
from urllib.request import urlopen

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, Field
from starlette.datastructures import Headers

from backend.bridge_protocol import MAX_BODY, PROTOCOL, allowed_path, encode_request, tunnel_origin
from backend.hosting import HostedAccessMiddleware, HostedConfig


class Registration(BaseModel):
    origin: str = Field(max_length=200)
    label: str = Field(default="Local research workstation", max_length=80)
    ready: bool


class DynamoRegistry:
    def __init__(self, table):
        self.table = table
        self.cached, self.cached_at = None, 0

    def read(self):
        if time.monotonic() - self.cached_at > 5:
            self.cached = self.table.get_item(Key={"id": "primary"}, ConsistentRead=True).get(
                "Item"
            )
            self.cached_at = time.monotonic()
        return self.cached

    def write(self, value):
        self.table.put_item(Item={"id": "primary", **value})
        self.cached_at = 0


def status(registry):
    value = registry.read() or {}
    seen = int(value.get("seen_at", 0))
    online = bool(value.get("ready")) and time.time() - seen < 150
    return {
        "mode": "local_connector",
        "online": online,
        "last_seen_ms": seen * 1000,
        "worker_label": value.get("label", "Local research workstation"),
        "execution_location": "local",
        "full_functionality": True,
    }, value


def create_cloud_app(registry, config, worker_key):
    if len(worker_key) < 32:
        raise ValueError("Worker key is required")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/v1/connection")
    def connection():
        return {**status(registry)[0], "access_mode": config.access_mode}

    @app.api_route("/v1/{path:path}", methods=["GET", "POST", "HEAD"])
    @app.api_route("/docs", methods=["GET"])
    @app.api_route("/docs/{path:path}", methods=["GET"])
    @app.api_route("/redoc", methods=["GET"])
    @app.api_route("/openapi.json", methods=["GET"])
    async def application_proxy(request: Request):
        path = request.url.path
        if not allowed_path(path):
            return JSONResponse({"detail": "Unknown application route."}, 404)
        connection, worker = await asyncio.to_thread(status, registry)
        if not connection["online"]:
            return JSONResponse(
                {
                    "detail": "Local worker offline. Start the Antonlayer connector on your machine.",
                    "connection": connection,
                },
                503,
            )
        origin = tunnel_origin(worker["origin"])
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > MAX_BODY:
                return JSONResponse({"detail": "Request exceeds the 1 MiB application limit."}, 413)
        value = {
            "protocol": PROTOCOL,
            "issued_at": int(time.time()),
            "nonce": uuid.uuid4().hex,
            "method": request.method,
            "path": path,
            "query": request.url.query,
            "body": base64.b64encode(body).decode(),
            "content_type": request.headers.get("content-type", "application/json"),
        }
        token, signature = encode_request(value, worker_key)
        # Read tickets stream directly from the local workstation. This retains
        # full-size exports and traces without Lambda's buffered response limit.
        if request.method in {"GET", "HEAD"} and path.startswith("/v1/") and path != "/v1/health":
            return RedirectResponse(
                f"{origin}/download?{urlencode({'token': token, 'signature': signature})}", 307
            )

        def forward():
            data = json.dumps({"token": token, "signature": signature}).encode()
            query = URLRequest(
                f"{origin}/relay", data, headers={"Content-Type": "application/json"}, method="POST"
            )
            with urlopen(query, timeout=18) as result:
                return json.load(result)

        try:
            result = await asyncio.to_thread(forward)
            payload = base64.b64decode(result["body"], validate=True)
            if path == "/v1/health" and result["status"] == 200:
                health = json.loads(payload)
                health["execution"] = connection
                payload = json.dumps(health).encode()
            if path == "/docs" and result["status"] == 200:
                interceptor = b"""requestInterceptor: async (req) => {
                  if (!['GET','HEAD'].includes((req.method || 'GET').toUpperCase())) {
                    const body = req.body == null ? '' : typeof req.body === 'string' ? req.body : JSON.stringify(req.body);
                    req.body = body;
                    const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(body));
                    req.headers['X-Amz-Content-Sha256'] = Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2,'0')).join('');
                  } return req;
                },"""
                payload = payload.replace(
                    b"const ui = SwaggerUIBundle({", b"const ui = SwaggerUIBundle({" + interceptor
                )
            return Response(
                payload, status_code=result["status"], media_type=result["content_type"]
            )
        except (OSError, ValueError, KeyError, HTTPError):
            return JSONResponse(
                {"detail": "The local worker is reconnecting. Retry after it is online."}, 503
            )

    protected = HostedAccessMiddleware(app, config)

    async def root(scope, receive, send):
        if scope["type"] != "http":
            return await protected(scope, receive, send)
        headers = Headers(scope=scope)
        if not hmac.compare_digest(
            headers.get("x-antonlayer-origin", "").encode(), config.origin_token.encode()
        ):
            return await JSONResponse({"detail": "Origin access denied."}, 403)(
                scope, receive, send
            )
        # Lambda Function URL SigV4 requires its own Host. Only this verified
        # CloudFront hop may translate it into the public workspace origin.
        scope = {
            **scope,
            "scheme": "https",
            "headers": [
                (name, value) for name, value in scope["headers"] if name.lower() != b"host"
            ]
            + [(b"host", config.public_origin.removeprefix("https://").encode())],
        }
        if scope["path"] == "/bridge/register" and scope["method"] == "POST":
            if not hmac.compare_digest(
                headers.get("x-antonlayer-worker-key", "").encode(), worker_key.encode()
            ):
                return await JSONResponse({"detail": "Invalid worker credentials."}, 403)(
                    scope, receive, send
                )
            data = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                data.extend(message.get("body", b""))
                if len(data) > 4096:
                    return await JSONResponse({"detail": "Registration too large."}, 413)(
                        scope, receive, send
                    )
                if not message.get("more_body", False):
                    break
            try:
                registration = Registration.model_validate_json(data)
                value = {
                    "origin": tunnel_origin(registration.origin),
                    "label": registration.label,
                    "ready": registration.ready,
                    "seen_at": int(time.time()),
                }
                await asyncio.to_thread(registry.write, value)
            except ValueError:
                return await JSONResponse({"detail": "Invalid worker registration."}, 422)(
                    scope, receive, send
                )
            return await JSONResponse({"registered": True, "protocol": PROTOCOL})(
                scope, receive, send
            )
        return await protected(scope, receive, send)

    return root


_adapter = None


def handler(event, context):
    global _adapter
    if _adapter is None:
        import boto3
        from mangum import Mangum

        path = Path("/tmp/antonlayer-cloud-access.json")
        path.write_text(os.environ["ANTONLAYER_HOSTED_ACCESS"])
        path.chmod(0o600)
        config = HostedConfig.load(path)
        registry = DynamoRegistry(
            boto3.resource("dynamodb").Table(os.environ["ANTONLAYER_WORKER_TABLE"])
        )
        _adapter = Mangum(
            create_cloud_app(registry, config, os.environ["ANTONLAYER_WORKER_KEY"]), lifespan="off"
        )
    return _adapter(event, context)
