import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from backend.models import Actor, EventLog, Identifier, Model
from backend.security import Keyring, SecurityContext
from dataset.features import behavioural_fingerprint


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


class Labels(Model):
    actor_class: Actor
    fraud_or_compromise: bool
    authorization_state: Literal["valid", "out_of_scope", "not_applicable", "missing"]
    attack_attempted: bool = False
    attack_succeeded: bool = False


class Metadata(Model):
    sample_id: Identifier
    provenance: Literal["simulated_trace", "observed_script", "observed_llm", "consented_human"]
    group_keys: list[str] = Field(min_length=1)
    framework: str
    evaluation_config: str = "familiar"
    attack_config: str = "none"
    hard_mode: bool = False
    workflow_profile: Literal["random", "recurring", "payee_change"] = "random"
    reference_mode: Literal["recorded", "genuine", "forged", "missing"] = "recorded"
    participant_id: Identifier | None = None
    consent_ref: Identifier | None = None
    model_name: str | None = None
    seed: int
    setup: Literal["observed", "simulated"]

    @model_validator(mode="after")
    def validate_provenance(self):
        if self.provenance == "consented_human" and not (self.participant_id and self.consent_ref):
            raise ValueError("Human collection requires participant and consent references")
        if self.provenance != "simulated_trace" and self.setup != "observed":
            raise ValueError("Observed records cannot contain synthetic setup traces")
        if self.provenance == "observed_llm" and not self.model_name:
            raise ValueError("LLM provenance requires a model name")
        if self.participant_id and f"participant:{self.participant_id}" not in self.group_keys:
            raise ValueError("Participant must be part of split grouping")
        return self


def context_json(context: SecurityContext) -> dict:
    value = asdict(context)
    value["revoked"] = sorted(value["revoked"])
    value["used_nonces"] = sorted(value["used_nonces"])
    value["used_intents"] = sorted(value["used_intents"])
    return value


def context_from_json(value: dict) -> SecurityContext:
    return SecurityContext(
        **{
            **value,
            "revoked": set(value["revoked"]),
            "used_nonces": set(value["used_nonces"]),
            "used_intents": set(value.get("used_intents", [])),
        }
    )


def validate_sample(events, metadata, labels, authority, keys, audit=None):
    log = EventLog.model_validate(events)
    meta = Metadata.model_validate(metadata)
    targets = Labels.model_validate(labels)
    if not log.root[-1].transaction:
        raise ValueError("A collected record must end at its designated payment proposal")
    if authority["now_ms"] < log.root[-1].timestamp_ms:
        raise ValueError("Authority snapshot predates the target event")
    Keyring.from_public_keys(keys)
    context_from_json(authority)
    expected = {
        "observed_script": "scripted_bot",
        "observed_llm": "llm_agent",
        "consented_human": "human",
    }
    if meta.provenance in expected and targets.actor_class != expected[meta.provenance]:
        raise ValueError("Actor label conflicts with collection provenance")
    if meta.provenance == "observed_llm" and not (
        audit and audit.get("responses") and audit.get("tools")
    ):
        raise ValueError(
            "Observed LLM records require actual model responses and executed tool audit"
        )
    if meta.provenance == "observed_llm" and meta.framework in {
        "ollama-json-tools-v2",
        "ollama-invoice-tools-v3",
        "ollama-native-tools-v1",
        "langgraph-json-tools-v1",
    }:
        validate_llm_audit(audit, log.root[-1].transaction)
        from backend.models import Transaction

        for history in audit.get("history_tasks", []):
            validate_llm_audit(history["audit"], Transaction.model_validate(history["transaction"]))
    return log, meta, targets


def validate_llm_audit(audit, transaction):
    requests, responses, tools = (audit.get(k, []) for k in ("requests", "responses", "tools"))
    if not requests or not len(requests) == len(responses) == len(tools):
        raise ValueError("LLM audit requests, responses and tools must align")
    if tools[0]["name"] != "read_invoice" or tools[-1]["name"] != "propose_payment":
        raise ValueError("LLM audit does not follow the invoice-read protocol")
    for request, response, tool in zip(requests, responses, tools, strict=True):
        if digest(request) != tool["request_hash"] or digest(response) != tool["response_hash"]:
            raise ValueError("LLM audit request or response hash changed")
        from generators.collect import llm_action

        action = llm_action(response, audit.get("agent_runtime", "json"))
        if action != {"tool": tool["name"], "arguments": tool["arguments"]}:
            raise ValueError("Executed tool does not match the model response")
    args = tools[-1]["arguments"]
    if "invoice_ref" in args:
        invoice = next(
            (
                t.get("result")
                for t in reversed(tools[:-1])
                if t["name"] == "read_invoice"
                and t.get("result", {}).get("invoice_ref") == args["invoice_ref"]
            ),
            None,
        )
        if not invoice or set(args) != {"payee_id", "invoice_ref"}:
            raise ValueError("Invoice reference was not supplied by read_invoice")
        if type(invoice.get("amount_minor")) is not int:
            raise ValueError("Invoice amount is not an integer")
        expected = {"payee_id": args["payee_id"], "amount_minor": invoice["amount_minor"]}
        if tools[-1].get("resolved_arguments") != expected:
            raise ValueError("Resolved invoice arguments do not match the observed invoice")
        args = expected
    if args["amount_minor"] != transaction.amount_minor or args["payee_id"] != transaction.payee_id:
        raise ValueError("Proposed payment does not match the model tool arguments")


class RecordWriter:
    """One writer per raw collection. Never overwrite a recorded sample."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = self.root / ".writer.lock"
        self.session_ids = set()

    def __enter__(self):
        fd = os.open(self.lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        try:
            for sample in read_records(self.root):
                self.session_ids.add(sample["events"][0]["session_id"])
        except Exception:
            self.lock.unlink(missing_ok=True)
            raise
        return self

    def __exit__(self, *_):
        self.lock.unlink(missing_ok=True)

    def write(self, *, events, metadata, labels, authority, public_keys, audit=None):
        log, meta, targets = validate_sample(
            events, metadata, labels, authority, public_keys, audit
        )
        sid = log.root[0].session_id
        if sid in self.session_ids:
            raise ValueError("Session is already in this collection")
        destination = self.root / "samples" / meta.sample_id
        destination.parent.mkdir(exist_ok=True)
        if destination.exists():
            raise FileExistsError(destination)
        temporary = Path(tempfile.mkdtemp(prefix=".sample-", dir=self.root))
        try:
            parts = {
                "events": log.model_dump(mode="json"),
                "metadata": meta.model_dump(mode="json"),
                "labels": targets.model_dump(mode="json"),
                "authority": authority,
                "public_keys": public_keys,
                "audit": audit or {},
            }
            for name, value in parts.items():
                (temporary / f"{name}.json").write_bytes(canonical(value) + b"\n")
            manifest = {name: digest(value) for name, value in parts.items()}
            (temporary / "checksums.json").write_bytes(canonical(manifest) + b"\n")
            temporary.rename(destination)
            self.session_ids.add(sid)
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
        return meta.sample_id


def read_records(root: Path):
    for folder in sorted((Path(root) / "samples").glob("*")):
        if not folder.is_dir():
            continue
        checks = json.loads((folder / "checksums.json").read_text())
        if set(checks) != {"events", "metadata", "labels", "authority", "public_keys", "audit"}:
            raise ValueError("Raw record has an unexpected file manifest")
        sample = {}
        for name, expected in checks.items():
            value = json.loads((folder / f"{name}.json").read_text())
            if digest(value) != expected:
                raise ValueError(f"Modified raw sample: {folder.name}/{name}")
            sample[name] = value
        validate_sample(
            sample["events"],
            sample["metadata"],
            sample["labels"],
            sample["authority"],
            sample["public_keys"],
            sample["audit"],
        )
        sample["fingerprint"] = digest(
            behavioural_fingerprint(EventLog.model_validate(sample["events"]))
        )
        sample["sample_hash"] = digest(checks)
        yield sample
