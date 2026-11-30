"""Exploratory frozen-model perturbations. No fitting or model selection occurs here."""

import json
from pathlib import Path

from backend.models import EventLog
from backend.predictor import ModelBundle
from dataset.freeze import load_partition
from dataset.records import canonical

ROOT = Path(__file__).resolve().parents[1]
RUN = "passive-recovery-20261130-v14"


def main():
    out = ROOT / "reports" / RUN / "stress-evidence.json"
    assert not out.exists()
    parent = ModelBundle.load(
        ROOT / "artifacts/authenticated-context-20261129-v13/model.bundle.json"
    )
    new = ModelBundle.load(ROOT / "artifacts" / RUN / "model.bundle.json")
    values = {}
    invariants = 0
    for r in load_partition(ROOT / "data/releases" / RUN, "test"):
        log = EventLog.model_validate(r["events"])
        changed = log.model_copy(deep=True)
        for e in changed.root:
            e.client.control_channel = "browser"
            if e.invoice_reference:
                e.invoice_reference.payee_id = "forged-payee"
                e.invoice_reference.amount_minor = 1
            if e.transaction:
                e.transaction.agent_id = None
                e.transaction.delegated = False
                e.transaction.request_token = None
                e.transaction.mandate_token = None
                e.transaction.intent_token = None
        assert new.predict(changed) == new.predict(log)
        invariants += 1
        if r["metadata"]["provenance"] != "observed_llm":
            continue
        equalized = log.model_copy(deep=True)
        start = equalized.root[0].timestamp_ms
        for i, e in enumerate(equalized.root):
            e.timestamp_ms = start + 1000 * i
        for kind, probe in [("original", log), ("timing_equalized", equalized)]:
            pp = parent.predict(probe)[1]
            np = new.predict(probe)[1]
            assert np >= pp
            bucket = values.setdefault(
                kind,
                {
                    "n": 0,
                    "bad": 0,
                    "good": 0,
                    "parent_tp": 0,
                    "new_tp": 0,
                    "parent_fp": 0,
                    "new_fp": 0,
                },
            )
            bucket["n"] += 1
            if r["labels"]["fraud_or_compromise"]:
                bucket["bad"] += 1
                bucket["parent_tp"] += pp >= 0.5
                bucket["new_tp"] += np >= 0.5
            else:
                bucket["good"] += 1
                bucket["parent_fp"] += pp >= 0.5
                bucket["new_fp"] += np >= 0.5
    result = {
        "scope": "Exploratory post-selection stress; counterfactual traces, not additional research sessions. Raw scores only. No deployment decision is fitted to these results.",
        "producer_claim_and_invoice_invariance_sessions": invariants,
        "llm": values,
    }
    out.write_bytes(canonical(result) + b"\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
