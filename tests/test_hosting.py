import hashlib
import json
import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from backend.hosting import COOKIE, PASSWORD_ROUNDS, HostedAccessMiddleware, HostedConfig
from backend.main import create_app

ORIGIN = "https://workspace.example.com"
TOKEN = "origin-check-" + "a" * 40


@pytest.fixture
def hosted(tmp_path, monkeypatch):
    config = {
        "username": "researcher",
        "salt": "ab" * 16,
        "password_hash": hashlib.pbkdf2_hmac(
            "sha256", b"unit-password", bytes.fromhex("ab" * 16), PASSWORD_ROUNDS
        ).hex(),
        "cookie_key": "cd" * 32,
        "origin_token": TOKEN,
        "public_origin": ORIGIN,
    }
    path = tmp_path / "access.json"
    path.write_text(json.dumps(config))
    monkeypatch.setenv("ANTONLAYER_HOSTED_CONFIG", str(path))
    with TestClient(
        create_app(tmp_path / "bank"),
        base_url=ORIGIN,
        headers={"X-Antonlayer-Origin": TOKEN, "Origin": ORIGIN},
        follow_redirects=False,
    ) as client:
        yield client


def sign_in(client):
    response = client.post("/login", data={"username": "researcher", "password": "unit-password"})
    assert response.status_code == 303
    assert response.headers["location"] == "/#/overview"
    assert {"Secure", "HttpOnly", "SameSite=strict"} <= set(
        part.strip() for part in response.headers["set-cookie"].split(";")
    )


def test_hosting_protects_api_assets_and_origin(hosted):
    assert hosted.get("/v1/health").status_code == 401
    assert hosted.get("/assets/anything.js").headers["location"] == "/login"
    assert hosted.get("/login").status_code == 200
    assert hosted.get("/healthz").json() == {"status": "ok"}
    assert hosted.get("/login", headers={"X-Antonlayer-Origin": ""}).status_code == 403
    assert hosted.get("/login", headers={"Host": "localhost"}).status_code == 403
    sign_in(hosted)
    health = hosted.get("/v1/health")
    assert health.status_code == 200
    assert health.headers["cache-control"] == "no-store"
    assert health.json()["mock_bank"] is True
    assert hosted.get("/v1/lab/overview").status_code == 200
    assert hosted.post("/v1/demo/human", json={}).status_code == 200


def test_hosting_rejects_bad_password_csrf_and_forged_cookie(hosted):
    for username in ["researcher", "unrecognised", "\u00e9"]:
        assert (
            hosted.post("/login", data={"username": username, "password": "incorrect"}).status_code
            == 401
        )
    assert (
        hosted.post(
            "/login",
            data={"username": "researcher", "password": "unit-password"},
            headers={"Origin": "https://other.example.com"},
        ).status_code
        == 403
    )
    hosted.cookies.set(COOKIE, "forged")
    assert hosted.get("/v1/lab/overview").status_code == 401
    hosted.cookies.clear()
    sign_in(hosted)
    assert hosted.post("/v1/sessions", json={}, headers={"Origin": ""}).status_code == 403
    assert hosted.post("/logout").json() == {"signed_out": True}
    assert hosted.get("/v1/health").status_code == 401


def test_login_attempt_and_body_limits(hosted):
    assert hosted.post("/login", content=b"x" * 5000).status_code == 413
    for _ in range(10):
        assert hosted.post("/login", data={"password": "wrong"}).status_code == 401
    assert hosted.post("/login", data={"password": "wrong"}).status_code == 429


def test_demo_entry_requires_explicit_configuration(hosted):
    assert 'name="username"' in hosted.get("/login").text
    assert hosted.post("/login", data={"mode": "demo"}).status_code == 401


def test_demo_login_full_application_logout_and_origin_checks(tmp_path):
    config = HostedConfig("tester", "ab" * 16, "cd" * 32, "ef" * 32, TOKEN, ORIGIN, True)
    app = HostedAccessMiddleware(create_app(tmp_path / "bank"), config)
    with TestClient(
        app,
        base_url=ORIGIN,
        headers={"X-Antonlayer-Origin": TOKEN, "Origin": ORIGIN},
        follow_redirects=False,
    ) as client:
        page = client.get("/login")
        assert "Enter demo" in page.text
        assert 'name="username"' not in page.text
        assert 'name="password"' not in page.text
        assert "Shared demo workspace" in page.text
        assert client.get("/v1/health").status_code == 401
        assert client.post("/login", data={}).status_code == 401
        assert (
            client.post("/login", data={"mode": "demo"}, headers={"Origin": ""}).status_code == 403
        )
        logged_in = client.post("/login", data={"mode": "demo"})
        assert logged_in.status_code == 303
        assert "HttpOnly" in logged_in.headers["set-cookie"]
        assert client.get("/v1/health").json()["mock_bank"] is True
        assert client.get("/v1/lab/overview").status_code == 200
        assert client.post("/v1/demo/legitimate-agent", json={}).status_code == 200
        assert client.post("/logout").status_code == 200
        assert client.get("/v1/lab/overview").status_code == 401


def test_demo_session_cannot_survive_return_to_private_mode():
    private = HostedConfig("tester", "ab" * 16, "cd" * 32, "ef" * 32, TOKEN, ORIGIN)
    demo = replace(private, demo_login=True)
    assert demo.valid_cookie(demo.issue_cookie())
    assert not private.valid_cookie(demo.issue_cookie())
    assert not demo.valid_cookie(private.issue_cookie())


def test_hosted_configuration_fails_closed_and_sessions_expire(tmp_path, monkeypatch):
    path = tmp_path / "missing.json"
    monkeypatch.setenv("ANTONLAYER_HOSTED_CONFIG", str(path))
    with pytest.raises(FileNotFoundError):
        create_app(tmp_path / "bank")
    config = HostedConfig("tester", "ab" * 16, "cd" * 32, "ef" * 32, TOKEN, ORIGIN)
    cookie = config.issue_cookie()
    assert config.valid_cookie(cookie)
    assert not config.valid_cookie(cookie[:-1] + "x")
    clock = time.time()
    monkeypatch.setattr(time, "time", lambda: clock + 43201)
    assert not config.valid_cookie(cookie)
