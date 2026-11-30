"""Authenticated loopback proxy. It never accepts shell commands or a target URL."""

import asyncio
import base64
import json
import threading
import time
from collections import OrderedDict
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
from urllib.request import Request as URLRequest

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from backend.bridge_protocol import MAX_BODY, decode_request


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        raise ValueError("Local API redirects are not allowed")


def create_connector(config):
    target = urlsplit(config["target_url"])
    if (
        target.scheme != "http"
        or target.hostname not in {"127.0.0.1", "localhost", "::1"}
        or target.username
        or target.path not in {"", "/"}
        or target.query
        or target.fragment
        or len(config["worker_key"]) < 32
        or not config["cloud_origin"].startswith("https://")
    ):
        raise ValueError("Invalid local connector configuration")
    base = config["target_url"].rstrip("/")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    recent, lock = OrderedDict(), threading.Lock()

    def public_task_links(path, payload):
        if path != "/v1/lab/tasks":
            return payload
        value = json.loads(payload)
        items = value if isinstance(value, list) else [value]
        for item in items:
            if isinstance(item, dict) and isinstance(item.get("open_url"), str):
                url = urlsplit(item["open_url"])
                if url.hostname in {"127.0.0.1", "localhost", "::1"}:
                    item["open_url"] = (
                        config["cloud_origin"] + url.path + (f"?{url.query}" if url.query else "")
                    )
        return json.dumps(value).encode()

    def verify(token, signature):
        value = decode_request(token, signature, config["worker_key"])
        with lock:
            while recent and next(iter(recent.values())) < time.time() - 90:
                recent.popitem(last=False)
            if value["nonce"] in recent:
                raise ValueError("Connector request was already used")
            if len(recent) >= 4096:
                raise ValueError("Connector is busy. Try again shortly.")
            recent[value["nonce"]] = time.time()
        return value

    def open_local(value):
        body = base64.b64decode(value.get("body", ""), validate=True)
        if len(body) > MAX_BODY:
            raise ValueError("Request exceeds the application body limit")
        url = f"{base}{value['path']}" + (f"?{value['query']}" if value.get("query") else "")
        # The cloud gate has already checked the signed-in user's origin. This
        # authenticated loopback hop is a local API client, not a public listener.
        headers = {"Origin": base, "Content-Type": value.get("content_type", "application/json")}
        request = URLRequest(
            url,
            body if value["method"] == "POST" else None,
            headers=headers,
            method=value["method"],
        )
        try:
            return build_opener(NoRedirect).open(request, timeout=120)
        except HTTPError as response:
            return response

    @app.post("/relay")
    async def relay(request: Request):
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > 2 * MAX_BODY:
                return JSONResponse({"detail": "Connector request too large."}, 413)
        try:
            envelope = json.loads(data)
            value = verify(envelope["token"], envelope["signature"])

            def fetch():
                with open_local(value) as result:
                    payload = result.read(5_000_001)
                    if len(payload) > 5_000_000:
                        raise ValueError("Use a download ticket for this response")
                    if result.status < 300:
                        payload = public_task_links(value["path"], payload)
                    return {
                        "status": result.status,
                        "content_type": result.headers.get("Content-Type", "application/json"),
                        "body": base64.b64encode(payload).decode(),
                    }

            return await asyncio.to_thread(fetch)
        except (ValueError, KeyError, TypeError) as error:
            return JSONResponse({"detail": str(error)}, 403)
        except OSError:
            return JSONResponse({"detail": "The local application is unavailable."}, 503)

    @app.api_route("/download", methods=["GET", "HEAD"])
    def download(token: str, signature: str, request: Request):
        try:
            value = verify(token, signature)
            if value["method"] not in {"GET", "HEAD"}:
                raise ValueError("A read ticket cannot run a mutation")
            result = open_local(value)
        except (ValueError, KeyError, TypeError):
            return JSONResponse({"detail": "Invalid or expired download ticket."}, 403)
        except OSError:
            return JSONResponse({"detail": "The local application is unavailable."}, 503)
        response_headers = {
            "Access-Control-Allow-Origin": config["cloud_origin"],
            "Access-Control-Expose-Headers": "Content-Disposition, Content-Type",
            "Vary": "Origin",
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
        }
        if result.headers.get("Content-Disposition"):
            response_headers["Content-Disposition"] = result.headers["Content-Disposition"]
        if value["path"] == "/v1/lab/tasks" and result.status < 300:
            with result:
                payload = public_task_links(value["path"], result.read())
            return Response(
                payload,
                status_code=result.status,
                headers=response_headers,
                media_type="application/json",
            )

        def chunks():
            try:
                while chunk := result.read(65536):
                    yield chunk
            finally:
                result.close()

        if value["method"] == "HEAD":
            result.close()
            return Response(status_code=result.status, headers=response_headers)
        return StreamingResponse(
            chunks(),
            status_code=result.status,
            headers=response_headers,
            media_type=result.headers.get("Content-Type", "application/octet-stream"),
        )

    return app
