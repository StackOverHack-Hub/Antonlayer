"""Supplemental fixed-weight policy controls on the already-frozen test."""

import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

from backend.models import EventLog
from backend.predictor import ModelBundle
from backend.scoring import score
from backend.security import Keyring
from dataset.freeze import load_partition
from dataset.records import canonical, context_from_json

ROOT = Path(__file__).resolve().parents[1]
RUN = "authenticated-context-20261129-v13"


class PreviousPolicy:
    def __init__(self, model):
        self.model = model
        self.value = deepcopy(model.value)
        self.value["decision_policy"].pop("require_verified_goal", None)
        self.value["decision_policy"]["version"] = "approval-review-v0.4"
        self.value.pop("risk_evidence_policy")
        self.version = model.version + "-previous-policy-control"
        self.calibration_status = model.calibration_status
        self.data_scope = model.data_scope

    def predict(self, log, **kwargs):
        return self.model.predict(log, **kwargs)


def main():
    out = ROOT / "reports" / RUN / "policy-controls.json"
    assert not out.exists()
    parent = ModelBundle.load(ROOT / "artifacts/reference-context-20261129-v12/model.bundle.json")
    new = ModelBundle.load(ROOT / "artifacts" / RUN / "model.bundle.json")
    models = {"parent_full": parent, "new_weights_old_policy": PreviousPolicy(new), "new_full": new}
    result = {}
    rows = load_partition(ROOT / "data/releases" / RUN, "test")
    for r in rows:
        log = EventLog.model_validate(r["events"])
        keys = Keyring.from_public_keys(r["public_keys"])
        ctx = context_from_json(r["authority"])
        names = ["all"]
        if r["metadata"]["provenance"].startswith("observed"):
            names.append("all_observed")
        if r["labels"]["actor_class"] == "human":
            names.append("human_proxy")
        if (
            r["metadata"]["hard_mode"]
            and r["labels"]["actor_class"] != "human"
            and not r["labels"]["fraud_or_compromise"]
        ):
            names.append("hard_benign")
        for key, m in models.items():
            d = score(log, keys, ctx, predictor=m)
            for name in names:
                counter = result.setdefault(name, {}).setdefault(key, Counter())
                counter["sessions"] += 1
                counter[
                    ("compromised_" if r["labels"]["fraud_or_compromise"] else "legitimate_")
                    + d.action
                ] += 1
                counter["automation_estimates"] += d.agent_class != "human"
                counter["verified_origin"] += d.actor_evidence == "verified_agent_request"
                counter["abstentions"] += d.risk_probability is None
    out.write_bytes(
        canonical(
            {
                "scope": "Supplemental policy control. All weights and test rows are fixed. The old-policy view uses the new numeric diagnostic scores without the evidence abstention hook. It is a counterfactual, not a served model. Execution authority and verified-origin logic stay active.",
                "comparison": result,
            }
        )
        + b"\n"
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
