import io
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app


@pytest.fixture
def lab_client(tmp_path):
    with TestClient(create_app(tmp_path / "bank", lab_root=tmp_path / "research")) as client:
        yield client


def wait_job(client, job, timeout=40):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        response = client.get(f"/v1/lab/jobs/{job['id']}")
        response.raise_for_status()
        value = response.json()
        if value["status"] in {"succeeded", "failed", "cancelled", "interrupted"}:
            return value
        time.sleep(0.05)
    raise AssertionError(f"Job did not finish: {value}")


def submit(client, **payload):
    response = client.post("/v1/lab/jobs", json=payload)
    assert response.status_code == 202, response.text
    return response.json()


def test_research_jobs_freeze_train_export_and_activate(lab_client):
    client = lab_client
    generated = wait_job(
        client,
        submit(
            client, kind="simulate", name="unit-simulation", seed=42, families=12, per_family=30
        ),
    )
    assert generated["status"] == "succeeded", generated
    assert generated["result"]["sessions"] == 360
    assert "explicitly simulated" in generated["log"]
    root = client.app.state.lab.root
    assert len(list((root / ".antonlayer/raw/unit-simulation/samples").iterdir())) == 360
    checked = wait_job(
        client, submit(client, kind="validate", name="check-unit", collections=["unit-simulation"])
    )
    assert checked["result"] == {"unit-simulation": 360}
    frozen = wait_job(
        client, submit(client, kind="freeze", name="unit-release", collections=["unit-simulation"])
    )
    assert frozen["status"] == "succeeded", frozen
    assert frozen["result"]["competition_data_gate_passed"] is False
    trained = wait_job(
        client,
        submit(client, kind="experiment", name="unit-run", dataset="unit-release", calls=100),
    )
    assert trained["status"] == "succeeded", trained
    overview = client.get("/v1/lab/overview").json()
    assert overview["runs"][0]["name"] == "unit-run"
    assert overview["releases"][0]["observed_human_sessions"] == 0
    detail = client.get("/v1/lab/runs/unit-run").json()
    assert detail["latency"]["overall"]["calls"] == 100
    assert detail["selection"]["test_labels_opened"] is False
    predictions = client.get(
        "/v1/lab/runs/unit-run/predictions?limit=7&source=simulated_trace"
    ).json()
    assert len(predictions["rows"]) == 7
    exported = client.get("/v1/lab/runs/unit-run/export")
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        assert {"reports/metrics.json", "reports/evaluation.png", "model/model.bundle.json"} <= set(
            archive.namelist()
        )
        assert not any("private" in n for n in archive.namelist())
    csv = client.get("/v1/lab/runs/unit-run/export?format=csv")
    assert csv.headers["content-type"].startswith("text/csv")
    assert "actor_true,actor_predicted" in csv.text
    activated = client.post("/v1/lab/active-model", json={"run": "unit-run"}).json()
    assert client.get("/v1/health").json()["model_version"] == activated["model_version"]
    assert client.post("/v1/lab/active-model", json={"run": None}).status_code == 200
    assert client.get("/v1/health").json()["model_version"] == "rules-v0.1"
    assert (
        client.post(
            "/v1/lab/jobs",
            json={"kind": "freeze", "name": "unit-release", "collections": ["unit-simulation"]},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/v1/lab/jobs",
            json={"kind": "experiment", "name": "unit-run", "dataset": "unit-release"},
        ).status_code
        == 409
    )
    # Completed job state and logs remain available to a new API instance.
    with TestClient(create_app(root / "other-bank", lab_root=root)) as restarted:
        assert restarted.get(f"/v1/lab/jobs/{trained['id']}").json()["status"] == "succeeded"


def test_human_task_requires_consent_exact_goal_and_manual_completion(lab_client):
    client = lab_client
    body = {
        "collection": "test-human",
        "participant": "test-volunteer",
        "consent_ref": "test-consent",
        "written_consent": False,
    }
    assert client.post("/v1/lab/tasks", json=body).status_code == 422
    body["written_consent"] = True
    created = client.post("/v1/lab/tasks", json=body).json()
    sid = created["task"]["session_id"]
    assert "collection=1" in created["open_url"]
    finish = f"/v1/lab/tasks/test-human/{sid}/finish"
    assert client.post(finish, json={}).status_code == 409
    for event in ("page_view", "click", "form_submit"):
        client.post(f"/v1/sessions/{sid}/events", json={"event_type": event, "page": "payments"})
    task = created["task"]
    client.post(
        f"/v1/sessions/{sid}/payments",
        json={"amount_minor": task["goal_amount_minor"], "payee_id": task["goal_payee"]},
    )
    saved = client.post(finish, json={})
    assert saved.status_code == 200, saved.text
    assert client.post(finish, json={}).json()["already_saved"] is True
    assert client.get("/v1/lab/tasks").json()[0]["status"] == "completed"
    sample = saved.json()["sample_id"]
    detail = client.get(f"/v1/lab/collections/test-human/samples/{sample}").json()
    assert detail["checksum_verified"] is True
    assert detail["metadata"]["provenance"] == "consented_human"
    assert "features" in detail
    # This is an isolated unit fixture, never part of the research release.


def test_research_origin_names_and_downloads_are_restricted(lab_client):
    client = lab_client
    payload = {"kind": "simulate", "name": "blocked"}
    assert (
        client.post(
            "/v1/lab/jobs", json=payload, headers={"Origin": "https://unrelated.example"}
        ).status_code
        == 403
    )
    assert client.get("/v1/lab/overview", headers={"Host": "unrelated.example"}).status_code == 403
    assert (
        client.post("/v1/lab/jobs", json={"kind": "simulate", "name": "../escape"}).status_code
        == 422
    )
    assert client.get("/v1/lab/runs/unit/files/private-key.pem").status_code == 404
    assert client.post("/v1/lab/jobs", json={"kind": "freeze", "name": "empty"}).status_code == 422
    assert (
        client.post(
            "/v1/lab/jobs", json={"kind": "experiment", "name": "empty", "dataset": "missing"}
        ).status_code
        == 422
    )


def test_local_model_inventory_and_cloud_rejection(lab_client, monkeypatch):
    monkeypatch.setattr(
        "backend.lab.request_json",
        lambda *a, **k: {
            "models": [
                {"name": "qwen3:4b-instruct", "size": 123},
                {"name": "remote:cloud", "size": 1},
            ]
        },
    )
    assert lab_client.get("/v1/lab/local-models").json()["models"] == [
        {"name": "qwen3:4b-instruct", "size_bytes": 123}
    ]
    assert (
        lab_client.post(
            "/v1/lab/jobs", json={"kind": "llm", "name": "remote", "model": "remote:cloud"}
        ).status_code
        == 422
    )


def test_bad_records_fail_validation_and_job_is_retained(lab_client):
    client = lab_client
    root = client.app.state.lab.raw / "corrupt" / "samples" / "broken"
    root.mkdir(parents=True)
    (root / "checksums.json").write_text("{}")
    job = wait_job(
        client, submit(client, kind="validate", name="bad-input", collections=["corrupt"])
    )
    assert job["status"] == "failed"
    assert "manifest" in job["error"]
    assert "Traceback" in job["log"]
    assert not (root.parent.parent / ".writer.lock").exists()
    assert client.get("/v1/lab/collections/corrupt").json()["samples"][0]["error"]


def test_cancellation_releases_cross_server_job_lock(lab_client):
    client = lab_client
    job = submit(client, kind="simulate", name="cancelled-fixtures", families=100, per_family=100)
    with TestClient(
        create_app(client.app.state.lab.root / "second-bank", lab_root=client.app.state.lab.root)
    ) as second:
        blocked = second.post("/v1/lab/jobs", json={"kind": "simulate", "name": "overlapping"})
        assert blocked.status_code == 409
    until = time.monotonic() + 10
    while time.monotonic() < until:
        status = client.get(f"/v1/lab/jobs/{job['id']}").json()
        if status.get("pid"):
            break
        time.sleep(0.01)
    assert status["status"] == "running"
    assert client.post(f"/v1/lab/jobs/{job['id']}/cancel", json={}).status_code == 200
    final = wait_job(client, job)
    assert final["status"] == "cancelled", final
    assert not (client.app.state.lab.raw / "cancelled-fixtures" / ".writer.lock").exists()
    next_job = submit(client, kind="simulate", name="after-cancellation", families=4, per_family=3)
    assert wait_job(client, next_job)["status"] == "succeeded"
