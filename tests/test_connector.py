import base64
import hashlib
import io
import json
import time
import uuid
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from backend.bridge_protocol import PROTOCOL, decode_request, encode_request, tunnel_origin
from backend.cloud import create_cloud_app
from backend.connector import create_connector
from backend.hosting import HostedConfig
from backend.main import create_app

KEY = "unit-worker-" + "a" * 48
ORIGIN = "https://antonlayer.test.cloudfront.net"
TUNNEL = "https://unit-research.trycloudflare.com"
TOKEN = "unit-origin-" + "b" * 48


class Registry:
    value = None

    def read(self):
        return self.value

    def write(self, value):
        self.value = value


class RemoteResponse(io.BytesIO):
    def __init__(self, result):
        super().__init__(result.content)
        self.status, self.headers = result.status_code, result.headers


def envelope(path, method="GET", body=b"", issued_at=None):
    return {
        "protocol": PROTOCOL,
        "issued_at": int(time.time()) if issued_at is None else issued_at,
        "nonce": uuid.uuid4().hex,
        "method": method,
        "path": path,
        "query": "",
        "content_type": "application/json",
        "body": base64.b64encode(body).decode(),
    }


@pytest.fixture(params=[False, True], ids=["private", "demo"])
def bridge(tmp_path, monkeypatch, request):
    config = {"target_url": "http://127.0.0.1:8008", "cloud_origin": ORIGIN, "worker_key": KEY}
    salt = "ab" * 16
    access = HostedConfig(
        "researcher",
        salt,
        hashlib.pbkdf2_hmac("sha256", b"test-password", bytes.fromhex(salt), 600000).hex(),
        "cd" * 32,
        TOKEN,
        ORIGIN,
        request.param,
    )
    registry = Registry()
    bank = TestClient(
        create_app(tmp_path / "bank", lab_root=tmp_path / "research"), base_url=config["target_url"]
    )
    local = TestClient(create_connector(config))

    class Opener:
        def open(self, request, timeout):
            parsed = urlsplit(request.full_url)
            result = bank.request(
                request.method,
                parsed.path + (f"?{parsed.query}" if parsed.query else ""),
                content=request.data,
                headers=dict(request.header_items()),
            )
            return RemoteResponse(result)

    monkeypatch.setattr("backend.connector.build_opener", lambda *_: Opener())

    def cloud_forward(request, timeout):
        assert request.full_url == f"{TUNNEL}/relay"
        return RemoteResponse(local.post("/relay", content=request.data))

    monkeypatch.setattr("backend.cloud.urlopen", cloud_forward)
    cloud = TestClient(
        create_cloud_app(registry, access, KEY),
        base_url=ORIGIN,
        headers={"X-Antonlayer-Origin": TOKEN, "Origin": ORIGIN},
        follow_redirects=False,
    )
    yield cloud, local, bank, registry
    cloud.close()
    local.close()
    bank.close()


def sign_in(cloud):
    demo = "Enter demo" in cloud.get("/login").text
    result = cloud.post(
        "/login",
        data={"mode": "demo"} if demo else {"username": "researcher", "password": "test-password"},
    )
    assert result.status_code == 303


def test_bridge_authentication_pairing_and_local_bank_execution(bridge):
    cloud, local, bank, registry = bridge
    assert cloud.get("/v1/connection").status_code == 401
    sign_in(cloud)
    assert cloud.get("/v1/connection").json()["online"] is False
    assert cloud.post("/v1/demo/human", json={}).status_code == 503
    assert cloud.post("/bridge/register", json={"origin": TUNNEL, "ready": True}).status_code == 403
    invalid = cloud.post(
        "/bridge/register",
        headers={"X-Antonlayer-Worker-Key": KEY},
        json={"origin": "https://169.254.169.254", "ready": True},
    )
    assert invalid.status_code == 422
    registered = cloud.post(
        "/bridge/register",
        headers={"X-Antonlayer-Worker-Key": KEY},
        json={"origin": TUNNEL, "ready": True},
    )
    assert registered.json()["protocol"] == PROTOCOL
    assert cloud.get("/v1/connection").json()["full_functionality"] is True
    state = cloud.post("/v1/demo/legitimate-agent", json={})
    assert state.status_code == 200, state.text
    sid = state.json()["session_id"]
    assert bank.get(f"/v1/sessions/{sid}").json()["session_id"] == sid
    read = cloud.get(f"/v1/sessions/{sid}")
    assert read.status_code == 307
    ticket = parse_qs(urlsplit(read.headers["location"]).query)
    response = local.get("/download", params={k: v[0] for k, v in ticket.items()})
    assert response.json()["session_id"] == sid
    assert response.headers["access-control-allow-origin"] == ORIGIN
    health = cloud.get("/v1/health")
    assert health.json()["execution"]["execution_location"] == "local"
    assert health.json()["model_version"] == "rules-v0.1"
    assert "X-Amz-Content-Sha256" in cloud.get("/docs").text
    assert cloud.get("/openapi.json").status_code == 200
    task = cloud.post(
        "/v1/lab/tasks",
        json={
            "collection": "unit-consent-fixture",
            "participant": "unit-participant",
            "consent_ref": "unit-only",
            "written_consent": True,
            "task_index": 1,
        },
    )
    assert task.status_code == 201, task.text
    assert task.json()["open_url"].startswith(ORIGIN + "/?session=")
    task_read = cloud.get("/v1/lab/tasks")
    params = {k: v[0] for k, v in parse_qs(urlsplit(task_read.headers["location"]).query).items()}
    assert local.get("/download", params=params).json()[0]["open_url"].startswith(ORIGIN)
    # This is the original local job dispatcher, not a restricted demo endpoint.
    job = cloud.post(
        "/v1/lab/jobs",
        json={"kind": "simulate", "name": "bridge-test", "families": 4, "per_family": 3},
    )
    assert job.status_code == 202, job.text
    assert job.json()["kind"] == "simulate"
    registry.value["seen_at"] = int(time.time()) - 151
    assert cloud.get("/v1/health").status_code == 503


def test_connector_rejects_replay_forgery_expiry_and_unsafe_paths(bridge):
    _, local, _, _ = bridge
    value = envelope("/v1/health")
    token, signature = encode_request(value, KEY)
    assert local.post("/relay", json={"token": token, "signature": "bad"}).status_code == 403
    assert local.post("/relay", json={"token": token, "signature": signature}).status_code == 200
    assert local.post("/relay", json={"token": token, "signature": signature}).status_code == 403
    for path in ["/etc/passwd", "/v1/../private", "/v1/%2e%2e/private", "https://evil.example"]:
        token, signature = encode_request(envelope(path), KEY)
        assert (
            local.get("/download", params={"token": token, "signature": signature}).status_code
            == 403
        )
    token, signature = encode_request(envelope("/v1/health", issued_at=int(time.time()) - 100), KEY)
    with pytest.raises(ValueError):
        decode_request(token, signature, KEY)
    with pytest.raises(ValueError):
        tunnel_origin("https://unit.trycloudflare.com.evil.example")
    with pytest.raises(ValueError):
        create_connector(
            {"target_url": "http://169.254.169.254", "cloud_origin": ORIGIN, "worker_key": KEY}
        )


def test_full_size_exports_stream_and_tasks_keep_hosted_links(bridge, monkeypatch):
    cloud, local, bank, registry = bridge
    registry.write({"origin": TUNNEL, "ready": True, "seen_at": int(time.time())})
    sign_in(cloud)

    class LargeOpener:
        def open(self, request, timeout):
            result = io.BytesIO(b"full-export" * 700000)
            result.status = 200
            result.headers = {
                "Content-Type": "application/zip",
                "Content-Disposition": 'attachment; filename="full.zip"',
            }
            return result

    monkeypatch.setattr("backend.connector.build_opener", lambda *_: LargeOpener())
    redirect = cloud.get("/v1/lab/runs/example/export?format=zip")
    params = {k: v[0] for k, v in parse_qs(urlsplit(redirect.headers["location"]).query).items()}
    result = local.get("/download", params=params)
    assert len(result.content) == 7_700_000
    assert result.headers["content-disposition"] == 'attachment; filename="full.zip"'
    assert result.headers["access-control-allow-origin"] == ORIGIN


@pytest.mark.parametrize("ready", [None, False, True])
def test_worker_registration_hash_matches_actual_wire_body(monkeypatch, ready):
    from scripts.local_connector import register

    monkeypatch.setattr("scripts.local_connector.app_ready", lambda _: True)
    captured = {}

    def send(request, timeout):
        captured["request"] = request
        return io.BytesIO(b'{"registered":true}')

    monkeypatch.setattr("scripts.local_connector.urlopen", send)
    assert register({"cloud_origin": ORIGIN, "worker_key": KEY}, TUNNEL, ready=ready)["registered"]
    request = captured["request"]
    assert request.get_header("X-amz-content-sha256") == hashlib.sha256(request.data).hexdigest()
    assert json.loads(request.data)["ready"] is (True if ready is None else ready)


def test_tunnel_health_probe_checks_the_signed_public_route(monkeypatch):
    from scripts.local_connector import tunnel_ready

    nonces = []

    def send(url, timeout):
        parsed = urlsplit(url)
        assert parsed.netloc == urlsplit(TUNNEL).netloc and parsed.path == "/download"
        query = parse_qs(parsed.query)
        value = decode_request(query["token"][0], query["signature"][0], KEY)
        assert value["method"] == "GET" and value["path"] == "/v1/health"
        assert value["body"] == "" and timeout == 8
        nonces.append(value["nonce"])
        return io.BytesIO(b'{"mock_bank":true}')

    monkeypatch.setattr("scripts.local_connector.urlopen", send)
    assert tunnel_ready({"worker_key": KEY}, TUNNEL)
    assert tunnel_ready({"worker_key": KEY}, TUNNEL)
    assert len(set(nonces)) == 2


@pytest.mark.parametrize("payload", [b'{"mock_bank":false}', b"not-json", b"null"])
def test_unhealthy_tunnel_responses_are_not_advertised_as_ready(monkeypatch, payload):
    from scripts.local_connector import tunnel_ready

    monkeypatch.setattr("scripts.local_connector.urlopen", lambda *_a, **_k: io.BytesIO(payload))
    assert not tunnel_ready({"worker_key": KEY}, TUNNEL)


def test_expired_tunnel_dns_is_not_ready(monkeypatch):
    from urllib.error import URLError

    from scripts.local_connector import tunnel_ready

    def unavailable(*_args, **_kwargs):
        raise URLError("Unit expired tunnel DNS")

    monkeypatch.setattr("scripts.local_connector.urlopen", unavailable)
    assert not tunnel_ready({"worker_key": KEY}, TUNNEL)
