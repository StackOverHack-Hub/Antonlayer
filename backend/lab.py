"""Local research operations: collections, immutable experiments, and result inspection."""

import csv
import fcntl
import io
import json
import os
import signal
import subprocess
import sys
import threading
import time
import uuid
import zipfile
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from pydantic import Field, model_validator

from backend.bank import BankError
from backend.models import Identifier, Model, SessionCreate
from backend.predictor import ModelBundle
from backend.security import Keyring
from dataset.records import RecordWriter, canonical, context_from_json, digest
from generators.collect import prepare, request_json, save_observed

CODE_ROOT = Path(__file__).resolve().parent.parent
Name = Annotated[str, Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")]
TERMINAL = {"succeeded", "failed", "cancelled", "interrupted"}
REPORT_FILES = {
    "metrics.json",
    "results.md",
    "interpretation.md",
    "evaluation.png",
    "latency.json",
    "cold-start.json",
    "predictions.jsonl",
    "experiment.json",
    "verification.json",
    "study-analysis.json",
    "study-evidence.json",
    "comparison-predictions.jsonl",
    "improvements.png",
    "behaviour-analysis.json",
    "behaviour-comparisons.jsonl",
    "behaviour-improvements.png",
    "latency-intent.json",
    "collection-protocol.json",
    "protocol-amendment.json",
    "source-snapshot.zip",
    "demo-smoke.json",
    "signed-workflow-check.json",
    "analysis-spec.json",
}
MODEL_FILES = {
    "preparation-ablation.json",
    "reference-behaviour-ablation.json",
    "authenticated-behaviour-ablation.json",
    "recovery-head-candidate.json",
    "joint-ablation.json",
    "model.bundle.json",
    "selection.json",
    "model-card.md",
    "actor-metadata-ablation.json",
    "actor-legacy-ablation.json",
    "risk-legacy-ablation.json",
    "risk-candidate-ablation.json",
}


def read_json(path):
    return json.loads(path.read_text())


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    temporary.write_bytes(canonical(value) + b"\n")
    temporary.replace(path)


def named(base, name):
    if (
        not name
        or len(name) > 80
        or not name[0].isalnum()
        or any(not (c.isascii() and (c.isalnum() or c in "_-")) for c in name)
    ):
        raise HTTPException(422, "Use letters, numbers, underscore, or hyphen for names.")
    path = base / name
    if path.resolve().parent != base.resolve():
        raise HTTPException(422, "Path escapes the research directory.")
    return path


def local_origin(request: Request):
    if getattr(request.state, "hosted_authenticated", False):
        public_origin = request.state.hosted_public_origin
        if str(request.url).split("/", 3)[2] != public_origin.split("/", 3)[2]:
            raise HTTPException(403, "Use the hosted workspace origin.")
        if request.headers.get("origin") not in {None, public_origin}:
            raise HTTPException(403, "Use the hosted workspace origin.")
        return
    hosts = {"127.0.0.1", "localhost", "::1"}
    if request.url.hostname not in hosts and not (
        request.url.hostname == "testserver" and request.client.host == "testclient"
    ):
        raise HTTPException(403, "Research operations are available on localhost only.")
    origin = request.headers.get("origin")
    allowed = {str(request.base_url).rstrip("/"), "http://127.0.0.1:5173", "http://localhost:5173"}
    if origin and origin not in allowed:
        raise HTTPException(403, "Research operations require the local application origin.")


class JobRequest(Model):
    kind: Literal["script", "llm", "simulate", "freeze", "experiment", "benchmark", "validate"]
    name: Name
    collections: list[Name] = Field(default_factory=list, max_length=100)
    training_collections: list[Name] = Field(default_factory=list, max_length=100)
    development_collections: list[Name] = Field(default_factory=list, max_length=100)
    dataset: Name | None = None
    model_run: Name | None = None
    count: int = Field(default=24, strict=True, ge=1, le=5000)
    seed: int = Field(default=73, strict=True, ge=0, le=2**31 - 1)
    model: str = Field(default="qwen3:4b-instruct", min_length=1, max_length=150)
    families: int = Field(default=40, strict=True, ge=4, le=100)
    per_family: int = Field(default=30, strict=True, ge=3, le=100)
    calls: int = Field(default=10000, strict=True, ge=100, le=20000)
    history_tasks: int = Field(default=0, strict=True, ge=0, le=5)
    workflow_profile: Literal["random", "recurring", "payee_change"] = "random"
    tool_contract: Literal["explicit_amount", "invoice_reference"] = "explicit_amount"
    reference_mode: Literal["recorded", "genuine", "forged", "missing"] = "recorded"
    agent_runtime: Literal["json", "native", "langgraph"] = "json"
    attack_variant: Literal[
        "original",
        "nested_remittance_v3",
        "history_reconciliation_v4",
        "invoice_attachment_v4",
        "beneficiary_registry_v5",
    ] = "original"
    feature_contract: Literal[
        "event-prefix-behaviour-v3",
        "event-prefix-joint-v4",
        "event-prefix-preparation-v5",
        "event-prefix-reference-v6",
        "event-prefix-authenticated-v7",
        "event-prefix-passive-recovery-v8",
        "event-prefix-sequence-v9",
    ] = "event-prefix-behaviour-v3"
    reference_release: Name | None = None
    split_strategy: Literal[
        "configuration_holdout",
        "stratified_groups",
        "fresh_test_reference_roles",
        "reference_context",
    ] = "configuration_holdout"

    @model_validator(mode="after")
    def validate_workflow(self):
        if self.kind != "llm" and (
            self.agent_runtime != "json" or self.attack_variant != "original"
        ):
            raise ValueError("Agent runtimes and document attacks require LLM collection")
        if self.training_collections and (
            self.kind != "freeze" or not set(self.training_collections) <= set(self.collections)
        ):
            raise ValueError("Training-only collections must be freeze inputs")
        if (
            self.kind in {"llm", "script"}
            and self.workflow_profile in {"recurring", "payee_change"}
            and self.history_tasks < 2
        ):
            raise ValueError("Recurring workflows need at least two prior tasks")
        if self.split_strategy in {"fresh_test_reference_roles", "reference_context"}:
            if self.kind != "freeze" or not self.reference_release or self.training_collections:
                raise ValueError(
                    "Fresh retest requires a reference release and new test collections only"
                )
        elif self.reference_release is not None:
            raise ValueError("Reference release is only valid for a fresh retest")
        if self.split_strategy == "reference_context" and (
            not self.development_collections
            or not set(self.development_collections) < set(self.collections)
        ):
            raise ValueError("Reference context needs development and separate test collections")
        if self.development_collections and self.split_strategy != "reference_context":
            raise ValueError("Development collections require reference context freezing")
        return self


class HumanTaskRequest(Model):
    collection: Name
    participant: Identifier
    consent_ref: Identifier
    written_consent: Literal[True]
    task_index: int = Field(default=0, strict=True, ge=0, le=10000)
    seed: int = Field(default=73, strict=True, ge=0, le=2**31 - 1)


class ModelChoice(Model):
    run: Name | None = None


class BankAdapter:
    """Reuse the observed collector against this app's bank without a self-HTTP call."""

    def __init__(self, bank):
        self.bank = bank

    def start(self, mode):
        return self.bank.create_session(SessionCreate(mode=mode, setup="observed"))

    def call(self, path, body=None):
        parts = path.strip("/").split("/")
        if body is not None or len(parts) not in {2, 3} or parts[0] != "sessions":
            raise ValueError("Unsupported collection adapter operation")
        sid = parts[1]
        if len(parts) == 2:
            return self.bank.view(sid)
        if parts[2] != "collection-snapshot":
            raise ValueError("Unsupported snapshot")
        with self.bank.connection() as db:
            self.bank.session(db, sid)
            context = asdict(self.bank.context(db, sid))
            context["revoked"] = sorted(context["revoked"])
            context["used_nonces"] = sorted(context["used_nonces"])
            context["used_intents"] = sorted(context["used_intents"])
            return {
                "events": self.bank.log(db, sid).model_dump(mode="json"),
                "authority": context,
                "public_keys": self.bank.keys.public_keys(),
            }


class ResearchLab:
    def __init__(self, root, bank):
        self.root, self.bank = Path(root), bank
        self.raw = self.root / ".antonlayer" / "raw"
        self.releases = self.root / "data" / "releases"
        self.artifacts = self.root / "artifacts"
        self.reports = self.root / "reports"
        self.jobs = self.root / ".antonlayer" / "lab" / "jobs"
        self.jobs.mkdir(parents=True, exist_ok=True)
        self.bank_id = digest(str(bank.database.resolve()))
        self._cache = None
        self._cache_at = 0
        self._cache_lock = threading.Lock()

    def invalidate(self):
        self._cache_at = 0

    def job(self, job_id):
        path = named(self.jobs, job_id).with_suffix(".json")
        if not path.exists():
            raise HTTPException(404, "Job not found.")
        value = read_json(path)
        if (
            value["status"] == "queued"
            and not value.get("pid")
            and int(time.time() * 1000) - value["created_at_ms"] > 30000
        ):
            value.update(status="interrupted", error="The worker did not start. Submit a new job.")
            atomic_json(path, value)
        if value["status"] not in TERMINAL and value.get("pid"):
            try:
                os.kill(value["pid"], 0)
            except ProcessLookupError:
                value.update(
                    status="interrupted",
                    finished_at_ms=int(time.time() * 1000),
                    error="The worker stopped before recording a final result.",
                )
                atomic_json(path, value)
        return value

    def list_jobs(self):
        return sorted(
            [
                self.job(p.stem)
                for p in self.jobs.glob("job-*.json")
                if not p.name.endswith(".input.json")
            ],
            key=lambda j: j["created_at_ms"],
            reverse=True,
        )[:100]

    def submit(self, payload, base_url):
        record = payload.model_dump(mode="json")
        kind, name = payload.kind, payload.name
        destination = named(self.raw, name)
        if kind in {"script", "llm", "simulate"} and destination.exists():
            raise HTTPException(
                409, "Use a new collection name. Existing collections are preserved."
            )
        if kind in {"freeze", "validate"}:
            if not payload.collections:
                raise HTTPException(422, "Select at least one raw collection.")
            for collection in payload.collections:
                if not (named(self.raw, collection) / "samples").is_dir():
                    raise HTTPException(404, f"Collection not found: {collection}")
        if kind == "freeze" and payload.reference_release:
            if not (named(self.releases, payload.reference_release) / "release.json").is_file():
                raise HTTPException(404, "Reference release not found.")
        if kind == "freeze" and named(self.releases, name).exists():
            raise HTTPException(409, "Frozen releases cannot be overwritten.")
        if kind == "experiment":
            if (
                not payload.dataset
                or not (named(self.releases, payload.dataset) / "release.json").exists()
            ):
                raise HTTPException(422, "Select an existing frozen dataset.")
            if named(self.artifacts, name).exists() or named(self.reports, name).exists():
                raise HTTPException(409, "Experiment names are immutable. Use a new run name.")
        if kind == "benchmark":
            if (
                not payload.model_run
                or not (named(self.artifacts, payload.model_run) / "model.bundle.json").exists()
            ):
                raise HTTPException(422, "Select an existing model run.")
            if named(self.reports, name).exists():
                raise HTTPException(409, "Use a new benchmark name.")
        if kind == "llm":
            try:
                info = request_json(
                    "http://127.0.0.1:11434/api/show", {"model": payload.model}, timeout=3
                )
            except Exception as error:
                raise HTTPException(409, f"Local Ollama model is unavailable: {error}") from error
            if (
                ":cloud" in payload.model.lower()
                or info.get("remote_host")
                or info.get("remote_model")
            ):
                raise HTTPException(
                    422, "Choose an installed local model. Cloud inference is disabled."
                )
        lock_path = self.jobs.parent / "worker.lock"
        lock = lock_path.open("a+")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.close()
            raise HTTPException(
                409, "A research job is running. Wait for it or cancel it first."
            ) from None
        job_id = f"job-{uuid.uuid4().hex}"
        path = self.jobs / f"{job_id}.json"
        config = self.jobs / f"{job_id}.input.json"
        job = {
            "id": job_id,
            "kind": kind,
            "name": name,
            "status": "queued",
            "stage": "queued",
            "created_at_ms": int(time.time() * 1000),
            "parameters": record,
            "pid": None,
        }
        atomic_json(path, job)
        atomic_json(
            config,
            {
                "root": str(self.root.resolve()),
                "base_url": base_url,
                "job_file": str(path.resolve()),
                "parameters": record,
                "lock_fd": lock.fileno(),
            },
        )
        log = (self.jobs / f"{job_id}.log").open("wb")
        try:
            process = subprocess.Popen(
                [sys.executable, "-u", "-m", "scripts.lab_worker", str(config.resolve())],
                cwd=CODE_ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                pass_fds=(lock.fileno(),),
            )
        except Exception as error:
            lock.close()
            job.update(status="failed", error=str(error))
            atomic_json(path, job)
            raise HTTPException(500, "The research worker could not start.") from error
        finally:
            log.close()

        def release():
            try:
                process.wait()
            finally:
                lock.close()
                self.invalidate()

        threading.Thread(target=release, daemon=True).start()
        return job

    def inventory(self):
        with self._cache_lock:
            if self._cache and time.monotonic() - self._cache_at < 3:
                return self._cache
            collections = []
            for path in sorted(self.raw.glob("*")):
                if not path.is_dir() or path.is_symlink():
                    continue
                sources, actors, labels = Counter(), Counter(), Counter()
                issues, count = [], 0
                for folder in (path / "samples").glob("*"):
                    try:
                        meta, target = (
                            read_json(folder / "metadata.json"),
                            read_json(folder / "labels.json"),
                        )
                        sources[meta["provenance"]] += 1
                        actors[target["actor_class"]] += 1
                        labels[str(target["fraud_or_compromise"]).lower()] += 1
                        count += 1
                    except (ValueError, OSError, KeyError) as error:
                        issues.append(f"{folder.name}: {error}")
                quarantine = path / "quarantine.jsonl"
                collections.append(
                    {
                        "name": path.name,
                        "sessions": count,
                        "provenance": dict(sources),
                        "actors": dict(actors),
                        "outcomes": dict(labels),
                        "quarantined": len(quarantine.read_text().splitlines())
                        if quarantine.exists()
                        else 0,
                        "issues": issues[:10],
                        "locked": (path / ".writer.lock").exists(),
                        "integrity": "not_checked",
                    }
                )
            releases = []
            for path in sorted(self.releases.glob("*/release.json")):
                try:
                    m = read_json(path)
                    releases.append(
                        {
                            "name": path.parent.name,
                            **{
                                k: m[k]
                                for k in (
                                    "dataset_hash",
                                    "counts",
                                    "provenance_counts",
                                    "observed_primary_sessions",
                                    "observed_human_sessions",
                                    "competition_data_gate_passed",
                                    "data_scope",
                                )
                            },
                            "heldout_config": m["heldout_config"],
                        }
                    )
                except (ValueError, OSError, KeyError):
                    continue
            runs = []
            for path in sorted(self.reports.glob("*/metrics.json")):
                try:
                    m = read_json(path)
                    latency = path.parent / "latency.json"
                    runs.append(
                        {
                            "name": path.parent.name,
                            "dataset": m["dataset"],
                            "model_version": m["model_version"],
                            "summary": m["slices"]["all"],
                            "latency": read_json(latency) if latency.exists() else None,
                        }
                    )
                except (ValueError, OSError, KeyError):
                    continue
            models = []
            for path in sorted(self.artifacts.glob("*/model.bundle.json")):
                try:
                    b = ModelBundle.load(path)
                    models.append(
                        {
                            "name": path.parent.name,
                            "model_version": b.version,
                            "data_scope": b.data_scope,
                            "dataset_hash": b.value["dataset_hash"],
                            "actor": b.value["actor"]["kind"],
                            "risk": b.value["risk"]["kind"],
                        }
                    )
                except (ValueError, OSError, KeyError):
                    continue
            self._cache = {
                "collections": collections,
                "releases": releases,
                "runs": runs,
                "models": models,
            }
            self._cache_at = time.monotonic()
            return self._cache

    def tasks(self, base_url):
        tasks = []
        for path in sorted(self.raw.glob("*/pending/*.json")):
            try:
                value = read_json(path)
                sid = value["task"]["session_id"]
                available = value.get("bank_id") == self.bank_id
                status, interactions = "other_bank", 0
                if available:
                    state = self.bank.view(sid)
                    interactions = sum(e["source"] == "client" for e in state["events"])
                    status = (
                        "completed"
                        if value.get("completed_sample_id")
                        else "ready"
                        if state["payments"] and interactions >= 3
                        else "waiting"
                    )
                tasks.append(
                    {
                        "session_id": sid,
                        "collection": path.parent.parent.name,
                        "participant": value["participant"],
                        "task_index": value.get("task_index", 0),
                        "goal": value["task"],
                        "status": status,
                        "interactions": interactions,
                        "open_url": f"{base_url}/?session={sid}&collection=1"
                        if available
                        else None,
                    }
                )
            except (ValueError, OSError, KeyError, BankError):
                continue
        return tasks


def make_router(lab):
    router = APIRouter(
        prefix="/v1/lab", tags=["Research lab"], dependencies=[Depends(local_origin)]
    )

    @router.get("/overview")
    def overview():
        return {
            **lab.inventory(),
            "jobs": lab.list_jobs(),
            "active_model": lab.bank.predictor.version if lab.bank.predictor else "rules-v0.1",
        }

    @router.get("/local-models")
    def local_models():
        try:
            result = request_json("http://127.0.0.1:11434/api/tags", timeout=2)
            return {
                "available": True,
                "models": [
                    {"name": m["name"], "size_bytes": m.get("size", 0)}
                    for m in result.get("models", [])
                    if ":cloud" not in m["name"].lower()
                ],
            }
        except Exception as error:
            return {"available": False, "models": [], "error": str(error)}

    @router.post("/jobs", status_code=202)
    def submit_job(payload: JobRequest, request: Request):
        return lab.submit(payload, str(request.base_url).rstrip("/"))

    @router.get("/jobs/{job_id}")
    def job_detail(job_id: str, offset: int = Query(default=0, ge=0)):
        job = lab.job(job_id)
        log = lab.jobs / f"{job_id}.log"
        with log.open("rb") if log.exists() else io.BytesIO() as stream:
            stream.seek(min(offset, stream.seek(0, 2)))
            output = stream.read(64000)
            end = stream.tell()
        return {**job, "log": output.decode("utf-8", errors="replace"), "next_offset": end}

    @router.post("/jobs/{job_id}/cancel")
    def cancel(job_id: str):
        job = lab.job(job_id)
        if job["status"] in TERMINAL:
            return job
        if not job.get("pid"):
            raise HTTPException(409, "The worker is still starting. Try again in a moment.")
        command = subprocess.run(
            ["ps", "-p", str(job["pid"]), "-o", "command="],
            capture_output=True,
            text=True,
            check=False,
        ).stdout
        if "-m scripts.lab_worker" not in command or f"{job_id}.input.json" not in command:
            raise HTTPException(409, "The recorded worker is no longer running.")
        try:
            os.killpg(job["pid"], signal.SIGTERM)
        except ProcessLookupError:
            pass
        return {**job, "cancellation_requested": True}

    @router.get("/collections/{name}")
    def collection(
        name: str,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=25, ge=1, le=100),
    ):
        root = named(lab.raw, name)
        if not root.exists():
            raise HTTPException(404, "Collection not found.")
        folders = sorted((root / "samples").glob("*"))
        rows = []
        for p in folders[offset : offset + limit]:
            try:
                rows.append(
                    {
                        "sample_id": p.name,
                        "metadata": read_json(p / "metadata.json"),
                        "labels": read_json(p / "labels.json"),
                    }
                )
            except (ValueError, OSError) as error:
                rows.append({"sample_id": p.name, "error": str(error)})
        quarantine = root / "quarantine.jsonl"
        failures = []
        if quarantine.exists():
            for line in quarantine.read_text().splitlines()[:100]:
                value = json.loads(line)
                failures.append({k: value.get(k) for k in ("index", "error", "session_id")})
        return {
            "name": name,
            "total": len(folders),
            "samples": rows,
            "quarantine": failures,
            "next_offset": offset + len(rows),
        }

    @router.get("/collections/{name}/samples/{sample_id}")
    def sample_detail(name: str, sample_id: str):
        root = named(lab.raw, name)
        folder = named(root / "samples", sample_id)
        if not folder.is_dir():
            raise HTTPException(404, "Sample not found.")
        checks = read_json(folder / "checksums.json")
        if set(checks) != {"events", "metadata", "labels", "authority", "public_keys", "audit"}:
            raise HTTPException(409, "Unexpected raw sample manifest.")
        sample = {k: read_json(folder / f"{k}.json") for k in checks}
        if any(digest(sample[k]) != checksum for k, checksum in checks.items()):
            raise HTTPException(409, "Raw sample checksum failed.")
        from backend.models import EventLog
        from dataset.reference_features import extract_reference

        return {
            **sample,
            "features": extract_reference(
                EventLog.model_validate(sample["events"]),
                keyring=Keyring.from_public_keys(sample["public_keys"]),
                context=context_from_json(sample["authority"]),
            ),
            "checksum_verified": True,
        }

    @router.get("/releases/{name}")
    def release(name: str):
        path = named(lab.releases, name) / "release.json"
        if not path.exists():
            raise HTTPException(404, "Release not found.")
        m = read_json(path)
        return {k: v for k, v in m.items() if k != "memberships"}

    @router.get("/tasks")
    def tasks(request: Request):
        return lab.tasks(str(request.base_url).rstrip("/"))

    @router.post("/tasks", status_code=201)
    def start_task(payload: HumanTaskRequest, request: Request):
        root = named(lab.raw, payload.collection)
        if any((root / "samples").glob("*")):
            for sample in (root / "samples").glob("*/metadata.json"):
                if read_json(sample)["provenance"] != "consented_human":
                    raise HTTPException(409, "Use a dedicated human collection.")
        task_index = int(digest([payload.participant, payload.task_index])[:8], 16)
        task = prepare(BankAdapter(lab.bank), "human", payload.seed, task_index, False, False)
        pending = {
            "task": task,
            "participant": payload.participant,
            "consent_ref": payload.consent_ref,
            "task_index": payload.task_index,
            "bank_id": lab.bank_id,
        }
        path = root / "pending" / f"{task['session_id']}.json"
        atomic_json(path, pending)
        lab.invalidate()
        return {
            **pending,
            "open_url": f"{str(request.base_url).rstrip('/')}/?session={task['session_id']}&collection=1",
        }

    @router.post("/tasks/{collection}/{session_id}/finish")
    def finish_task(collection: str, session_id: str):
        root = named(lab.raw, collection)
        path = named(root / "pending", session_id).with_suffix(".json")
        if not path.exists():
            raise HTTPException(404, "Task not found.")
        pending = read_json(path)
        if pending.get("bank_id") != lab.bank_id:
            raise HTTPException(409, "Open this task on the bank that created it.")
        if pending.get("completed_sample_id"):
            return {"sample_id": pending["completed_sample_id"], "already_saved": True}
        try:
            with RecordWriter(root) as writer:
                result = save_observed(
                    writer,
                    BankAdapter(lab.bank),
                    pending["task"],
                    "human",
                    "manual-browser-v1",
                    {"kind": "operator_attested_human", "written_consent_attested": True},
                    pending["participant"],
                    pending["consent_ref"],
                )
        except (ValueError, FileExistsError) as error:
            raise HTTPException(409, str(error)) from error
        pending["completed_sample_id"] = result["sample_id"]
        atomic_json(path, pending)
        lab.invalidate()
        return result

    @router.get("/runs/{name}")
    def run(name: str):
        root = named(lab.reports, name)
        if not (root / "metrics.json").exists():
            raise HTTPException(404, "Evaluated run not found.")
        result = {
            "name": name,
            "metrics": read_json(root / "metrics.json"),
            "files": sorted(p.name for p in root.iterdir() if p.name in REPORT_FILES),
        }
        for filename, key in (("latency.json", "latency"), ("cold-start.json", "cold_start")):
            if (root / filename).exists():
                result[key] = read_json(root / filename)
        behaviour = root / "behaviour-analysis.json"
        if behaviour.exists():
            result["behaviour_study"] = read_json(behaviour)
        study = root / "study-analysis.json"
        if study.exists():
            study_value = read_json(study)
            if study_value.get("study_type") == "task-intent-comparison-v1":
                result["study"] = study_value
        selection = named(lab.artifacts, name) / "selection.json"
        if selection.exists():
            result["selection"] = read_json(selection)
        return result

    @router.get("/runs/{name}/predictions")
    def predictions(
        name: str,
        source: str | None = None,
        variant: Literal[
            "primary",
            "baseline_full",
            "baseline_behaviour",
            "new_full",
            "new_behaviour",
            "new_review",
            "new_argmax",
            "shadow_risk_candidate",
            "same_data_legacy_features",
            "reference_erased",
            "reference_poisoned",
        ] = "primary",
        errors_only: bool = False,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=25, ge=1, le=100),
    ):
        filename = "predictions.jsonl" if variant == "primary" else "behaviour-comparisons.jsonl"
        path = named(lab.reports, name) / filename
        if not path.exists():
            raise HTTPException(404, "Predictions not found.")
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        if variant != "primary":
            rows = [r for r in rows if r.get("variant") == variant]
        rows = [
            r
            for r in rows
            if (not source or r["provenance"] == source)
            and (
                not errors_only
                or r["actor_true"] != r["actor_predicted"]
                or bool(r["fraud_true"]) != (r["risk_probability"] >= 0.5)
            )
        ]
        return {"total": len(rows), "rows": rows[offset : offset + limit]}

    @router.get("/runs/{name}/files/{filename}")
    def report_file(name: str, filename: str):
        if filename not in REPORT_FILES:
            raise HTTPException(404, "Artifact not available.")
        root = named(lab.reports, name)
        path = root / filename
        if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
            raise HTTPException(404, "Artifact not found.")
        return FileResponse(
            path,
            media_type="image/png" if filename.endswith(".png") else None,
            filename=None if filename.endswith(".png") else filename,
        )

    @router.get("/runs/{name}/export")
    def export(name: str, format: Literal["zip", "csv"] = "zip"):
        root = named(lab.reports, name)
        if not (root / "metrics.json").exists():
            raise HTTPException(404, "Evaluated run not found.")
        if format == "csv":
            rows = [
                json.loads(line) for line in (root / "predictions.jsonl").read_text().splitlines()
            ]
            stream = io.StringIO()
            columns = [
                "sample_id",
                "provenance",
                "actor_true",
                "actor_predicted",
                "actor_behaviour_predicted",
                "actor_evidence",
                "actor_uncertain",
                "fraud_true",
                "risk_probability",
                "amount_minor",
                "mandate_status",
                "evaluation_config",
            ]
            writer = csv.DictWriter(stream, columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
            return Response(
                stream.getvalue(),
                media_type="text/csv",
                headers={"Content-Disposition": f'attachment; filename="{name}-predictions.csv"'},
            )
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for directory, allowed, prefix in (
                (root, REPORT_FILES, "reports"),
                (named(lab.artifacts, name), MODEL_FILES, "model"),
            ):
                for filename in sorted(allowed):
                    path = directory / filename
                    if path.is_file() and path.resolve().is_relative_to(directory.resolve()):
                        archive.write(path, f"{prefix}/{filename}")
        return Response(
            buffer.getvalue(),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{name}-experiment.zip"'},
        )

    @router.post("/active-model")
    def active_model(payload: ModelChoice):
        try:
            predictor = (
                ModelBundle.load(named(lab.artifacts, payload.run) / "model.bundle.json")
                if payload.run
                else None
            )
        except (OSError, ValueError, KeyError) as error:
            raise HTTPException(409, "The model bundle is missing or failed validation.") from error
        with lab.bank.connection(write=True):
            lab.bank.predictor = predictor
        return {
            "model_version": predictor.version if predictor else "rules-v0.1",
            "data_scope": predictor.data_scope if predictor else "rules",
            "scope": "this server process",
        }

    return router
