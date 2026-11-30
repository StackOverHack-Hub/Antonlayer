"""Auditable JSON model inference. Loading a model never executes pickle/code."""

import json
import math
import struct
from pathlib import Path

from backend.decision_policy import SUPPORTED_REVIEW_POLICIES
from backend.models import EventLog
from dataset.features import (
    ACTOR_FEATURES,
    BEHAVIOUR_RISK_FEATURES,
    FEATURE_VERSION,
    LEGACY_ACTOR_FEATURES,
    LEGACY_RISK_FEATURES,
    RISK_FEATURES,
    V2_RISK_FEATURES,
    extract,
    history_supported,
)
from dataset.joint_features import (
    JOINT_ACTOR_FEATURES,
    JOINT_FEATURE_VERSION,
    JOINT_RISK_FEATURES,
    PHASE_FEATURES,
    extract_joint,
)
from dataset.preparation_features import (
    ACTOR_LOGIT_FEATURES,
    PREPARATION_FEATURES,
    PREPARATION_VERSION,
    extract_preparation,
)
from dataset.records import digest
from dataset.reference_features import (
    AUTHENTICATED_VERSION,
    RECOVERY_VERSION,
    REFERENCE_FEATURES,
    REFERENCE_VERSION,
    extract_reference,
    reference_context,
)
from dataset.sequence_features import SEQUENCE_FEATURES, SEQUENCE_VERSION, extract_sequence


def sigmoid(value):
    if value >= 0:
        return 1 / (1 + math.exp(-min(value, 700)))
    exp = math.exp(max(value, -700))
    return exp / (1 + exp)


def predict_model(model: dict, features: dict):
    values = [features[name] for name in model["features"]]
    if model["kind"] == "logistic":
        values = [
            (x - m) / s for x, m, s in zip(values, model["mean"], model["scale"], strict=True)
        ]
        logits = [
            b + sum(w * x for w, x in zip(row, values, strict=True))
            for row, b in zip(model["coef"], model["intercept"], strict=True)
        ]
        if len(logits) == 1:
            p = sigmoid(logits[0])
            probabilities = [1 - p, p]
        else:
            largest = max(logits)
            weights = [math.exp(v - largest) for v in logits]
            probabilities = [v / sum(weights) for v in weights]
    elif model["kind"] == "forest":
        # sklearn trees compare float32 inputs against float64 thresholds.
        values = [struct.unpack("f", struct.pack("f", x))[0] for x in values]
        probabilities = [0.0] * len(model["classes"])
        for tree in model["trees"]:
            node = 0
            while tree["left"][node] != -1:
                node = (
                    tree["left"][node]
                    if values[tree["feature"][node]] <= tree["threshold"][node]
                    else tree["right"][node]
                )
            leaf = tree["value"][node]
            total = sum(leaf)
            for i, value in enumerate(leaf):
                probabilities[i] += value / total / len(model["trees"])
    else:
        raise ValueError("Unsupported model kind")
    return dict(zip(model["classes"], probabilities, strict=True))


class ModelBundle:
    def __init__(self, value: dict):
        if value.get("schema_version") != 1 or value.get("feature_version") not in {
            PREPARATION_VERSION,
            REFERENCE_VERSION,
            AUTHENTICATED_VERSION,
            RECOVERY_VERSION,
            SEQUENCE_VERSION,
            JOINT_FEATURE_VERSION,
            FEATURE_VERSION,
            "event-prefix-v1",
            "event-prefix-intent-v2",
        }:
            raise ValueError("Unsupported model/feature version")
        if digest({k: v for k, v in value.items() if k != "bundle_hash"}) != value["bundle_hash"]:
            raise ValueError("Model bundle checksum mismatch")
        threshold = value.get("actor_automation_threshold")
        if threshold is not None and (
            isinstance(threshold, bool)
            or not isinstance(threshold, (int, float))
            or not 0.5 <= threshold <= 1
        ):
            raise ValueError("Invalid actor automation threshold")
        if "decision_policy" in value and value["decision_policy"] not in SUPPORTED_REVIEW_POLICIES:
            raise ValueError("Unsupported decision policy")
        version = (
            REFERENCE_VERSION
            if value["feature_version"]
            in {AUTHENTICATED_VERSION, RECOVERY_VERSION, SEQUENCE_VERSION}
            else value["feature_version"]
        )
        actor_columns = (
            ACTOR_FEATURES
            if version
            in {FEATURE_VERSION, JOINT_FEATURE_VERSION, PREPARATION_VERSION, REFERENCE_VERSION}
            else LEGACY_ACTOR_FEATURES
        )
        risk_columns = {
            "event-prefix-v1": LEGACY_RISK_FEATURES,
            "event-prefix-intent-v2": V2_RISK_FEATURES,
            FEATURE_VERSION: RISK_FEATURES,
            JOINT_FEATURE_VERSION: RISK_FEATURES,
            PREPARATION_VERSION: RISK_FEATURES,
            REFERENCE_VERSION: RISK_FEATURES,
        }[version]
        fallback_columns = (
            BEHAVIOUR_RISK_FEATURES
            if version
            in {FEATURE_VERSION, JOINT_FEATURE_VERSION, PREPARATION_VERSION, REFERENCE_VERSION}
            else LEGACY_RISK_FEATURES
        )
        allowed_actor = (
            [actor_columns, JOINT_ACTOR_FEATURES]
            if version == JOINT_FEATURE_VERSION
            else [actor_columns]
        )
        if version in {PREPARATION_VERSION, REFERENCE_VERSION}:
            allowed_actor = [ACTOR_FEATURES, JOINT_ACTOR_FEATURES, PREPARATION_FEATURES]
        if value["feature_version"] == SEQUENCE_VERSION:
            allowed_actor.append(SEQUENCE_FEATURES)
        if (
            value["actor"]["features"] not in allowed_actor
            or value["risk"]["features"] != risk_columns
        ):
            raise ValueError("Model uses an unexpected feature contract")
        if set(value["actor"]["classes"]) != {"human", "scripted_bot", "llm_agent"}:
            raise ValueError("Actor model must contain all three classes")
        if value["risk"]["classes"] != ["0", "1"]:
            raise ValueError("Invalid risk classes")
        if "risk_fallback" in value and (
            value["risk_fallback"]["features"]
            not in (
                [fallback_columns, LEGACY_RISK_FEATURES]
                if "risk_background" in value
                else [fallback_columns]
            )
            or value["risk_fallback"]["classes"] != ["0", "1"]
        ):
            raise ValueError("Invalid fallback risk feature contract")
        if "risk_background" in value and (
            value["risk_background"]["features"]
            not in [LEGACY_RISK_FEATURES, BEHAVIOUR_RISK_FEATURES]
            or value["risk_background"]["classes"] != ["0", "1"]
        ):
            raise ValueError("Invalid background risk feature contract")
        if "risk_temporal" in value and (
            version not in {JOINT_FEATURE_VERSION, PREPARATION_VERSION, REFERENCE_VERSION}
            or value["risk_temporal"]["features"]
            not in [PHASE_FEATURES, JOINT_RISK_FEATURES, BEHAVIOUR_RISK_FEATURES]
            or value["risk_temporal"]["classes"] != ["0", "1"]
        ):
            raise ValueError("Invalid temporal risk feature contract")
        if "risk_observed" in value and (
            version not in {PREPARATION_VERSION, REFERENCE_VERSION}
            or value["risk_observed"]["features"]
            not in [BEHAVIOUR_RISK_FEATURES, JOINT_ACTOR_FEATURES, PREPARATION_FEATURES]
            or value["risk_observed"]["classes"] != ["0", "1"]
        ):
            raise ValueError("Invalid observed risk feature contract")
        if "actor_calibration" in value and (
            version not in {PREPARATION_VERSION, REFERENCE_VERSION}
            or value["actor_calibration"]["features"] != ACTOR_LOGIT_FEATURES
            or set(value["actor_calibration"]["classes"]) != {"human", "llm_agent", "scripted_bot"}
        ):
            raise ValueError("Invalid actor calibration contract")
        if "risk_observed_llm_gate" in value and (
            version not in {PREPARATION_VERSION, REFERENCE_VERSION}
            or value["risk_observed_llm_gate"] != 0.8
        ):
            raise ValueError("Invalid observed LLM risk gate")
        if "risk_observed_conservative" in value and (
            version not in {PREPARATION_VERSION, REFERENCE_VERSION}
            or type(value["risk_observed_conservative"]) is not bool
            or (value["risk_observed_conservative"] and "risk_observed" not in value)
        ):
            raise ValueError("Invalid conservative risk ensemble")
        if "risk_observed_actor_gate" in value and (
            version not in {PREPARATION_VERSION, REFERENCE_VERSION}
            or value["risk_observed_actor_gate"] != "llm_argmax"
        ):
            raise ValueError("Invalid risk actor-class gate")
        if "risk_reference" in value and (
            version != REFERENCE_VERSION
            or value["risk_reference"]["features"]
            not in [REFERENCE_FEATURES, PREPARATION_FEATURES + REFERENCE_FEATURES]
            or value["risk_reference"]["classes"] != ["0", "1"]
        ):
            raise ValueError("Invalid reference risk contract")
        if value["feature_version"] in {
            AUTHENTICATED_VERSION,
            RECOVERY_VERSION,
            SEQUENCE_VERSION,
        } and (
            "risk_reference" in value
            or value.get("risk_evidence_policy") != "require_verified_goal_v1"
        ):
            raise ValueError("Authenticated models cannot trust unsigned invoice fields")
        if value["feature_version"] == RECOVERY_VERSION and (
            "risk_parent_actor" not in value or value.get("risk_recovery_mode") != "parent_floor"
        ):
            raise ValueError("Recovery requires frozen parent risk routing")
        if "risk_recovery" in value and (
            value["feature_version"] not in {RECOVERY_VERSION, SEQUENCE_VERSION}
            or value["risk_recovery"]["features"] != PREPARATION_FEATURES
            or value["risk_recovery"]["classes"] != ["0", "1"]
            or value.get("risk_recovery_mode") != "parent_floor"
        ):
            raise ValueError("Invalid passive recovery head")
        if "risk_parent_actor" in value and (
            value["feature_version"] not in {RECOVERY_VERSION, SEQUENCE_VERSION}
            or value["risk_parent_actor"]["features"]
            not in [ACTOR_FEATURES, JOINT_ACTOR_FEATURES, PREPARATION_FEATURES]
            or set(value["risk_parent_actor"]["classes"]) != {"human", "llm_agent", "scripted_bot"}
        ):
            raise ValueError("Invalid parent risk routing actor")
        if value["feature_version"] == SEQUENCE_VERSION and (
            "risk_parent_actor" not in value
            or value.get("sequence_mode") not in {"parent", "replace", "floor"}
            or (value.get("sequence_mode") != "parent" and "risk_sequence" not in value)
        ):
            raise ValueError("Sequence models require frozen parent routing and a declared mode")
        if "risk_sequence" in value and (
            value["feature_version"] != SEQUENCE_VERSION
            or value["risk_sequence"]["features"] not in [PREPARATION_FEATURES, SEQUENCE_FEATURES]
            or value["risk_sequence"]["classes"] != ["0", "1"]
        ):
            raise ValueError("Invalid passive sequence head")
        self.value = value
        self.version = f"trained-{value['bundle_hash'][:16]}"
        self.data_scope = value["data_scope"]
        self.calibration_status = (
            "conservative_max_of_calibrated_branches_development"
            if value.get("risk_observed_conservative")
            else "heldout_sigmoid_observed"
            if self.data_scope == "observed"
            else "heldout_sigmoid_development"
        )

    @classmethod
    def load(cls, path: Path):
        return cls(json.loads(Path(path).read_text()))

    def predict(self, log: EventLog, *, keyring=None, context=None):
        extractor = (
            extract_joint if self.value["feature_version"] == JOINT_FEATURE_VERSION else extract
        )
        if self.value["feature_version"] == PREPARATION_VERSION:
            extractor = extract_preparation
        if self.value["feature_version"] in {
            REFERENCE_VERSION,
            AUTHENTICATED_VERSION,
            RECOVERY_VERSION,
            SEQUENCE_VERSION,
        }:
            extractor = extract_reference
        if self.value["feature_version"] == SEQUENCE_VERSION:
            extractor = extract_sequence
        features = extractor(log, keyring=keyring, context=context)
        actor = predict_model(self.value["actor"], features)
        routing_actor = (
            predict_model(self.value["risk_parent_actor"], features)
            if "risk_parent_actor" in self.value
            else actor
        )
        raw_llm_class = max(routing_actor, key=routing_actor.get) == "llm_agent"
        raw_llm_probability = routing_actor["llm_agent"]
        if "actor_calibration" in self.value and (
            not self.value["actor_calibration"].get("human_top_only")
            or max(actor, key=actor.get) == "human"
        ):
            actor = predict_model(
                self.value["actor_calibration"],
                {f"log_p_{label}": math.log(max(p, 1e-9)) for label, p in actor.items()},
            )
        target_tx = next(
            (event.transaction for event in reversed(log.root) if event.transaction), None
        )
        risk_model = self.value["risk"]
        retained_risk_model = None
        trusted = bool(context and target_tx and target_tx.intent_token and keyring)
        if self.value["feature_version"] in {
            AUTHENTICATED_VERSION,
            RECOVERY_VERSION,
            SEQUENCE_VERSION,
        }:
            trusted = self.evidence_for(log, keyring=keyring, context=context) == "verified_goal"
        if "risk_fallback" in self.value and not trusted:
            risk_model = self.value["risk_fallback"]
            if "risk_background" in self.value and not history_supported(
                features, self.value["risk_profile_support"]
            ):
                risk_model = self.value["risk_background"]
            if "risk_temporal" in self.value and features["phase_supported"] == 1:
                risk_model = self.value["risk_temporal"]
            if (
                "risk_observed" in self.value
                and features["preparation_observed_support"] == 1
                and raw_llm_probability >= self.value.get("risk_observed_llm_gate", 0.0)
                and (self.value.get("risk_observed_actor_gate") != "llm_argmax" or raw_llm_class)
            ):
                retained_risk_model = risk_model
                risk_model = self.value["risk_observed"]
            if "risk_reference" in self.value and features.get("reference_supported") == 1:
                retained_risk_model = None
                risk_model = self.value["risk_reference"]
        raw = predict_model(risk_model, features)["1"]
        raw = min(max(raw, 1e-9), 1 - 1e-9)
        calibration = risk_model["calibration"]
        risk = sigmoid(calibration["slope"] * math.log(raw / (1 - raw)) + calibration["intercept"])
        if retained_risk_model is not None and self.value.get("risk_observed_conservative"):
            previous = min(max(predict_model(retained_risk_model, features)["1"], 1e-9), 1 - 1e-9)
            c = retained_risk_model["calibration"]
            previous = sigmoid(c["slope"] * math.log(previous / (1 - previous)) + c["intercept"])
            risk = max(previous, risk)
        if (
            not trusted
            and "risk_recovery" in self.value
            and features["preparation_observed_support"] == 1
        ):
            head = self.value["risk_recovery"]
            q = min(max(predict_model(head, features)["1"], 1e-9), 1 - 1e-9)
            c = head["calibration"]
            extra = sigmoid(c["slope"] * math.log(q / (1 - q)) + c["intercept"])
            risk = max(risk, extra)
        if (
            not trusted
            and self.value.get("sequence_mode") in {"replace", "floor"}
            and features["preparation_observed_support"] == 1
        ):
            head = self.value["risk_sequence"]
            q = min(max(predict_model(head, features)["1"], 1e-9), 1 - 1e-9)
            c = head["calibration"]
            q = sigmoid(c["slope"] * math.log(q / (1 - q)) + c["intercept"])
            risk = max(risk, q) if self.value["sequence_mode"] == "floor" else q
        return actor, risk

    def evidence_for(self, log, *, keyring=None, context=None):
        """Invoice fields cannot authenticate themselves. Verify the current issuer goal."""
        if self.value["feature_version"] not in {
            AUTHENTICATED_VERSION,
            RECOVERY_VERSION,
            SEQUENCE_VERSION,
        }:
            return None
        tx = next((e.transaction for e in reversed(log.root) if e.transaction), None)
        status = "unavailable"
        if tx and keyring is not None and context is not None:
            status = keyring.check_intent(
                tx, log.root[0].session_id, log.root[0].principal_id, context
            )
        return "verified_goal" if status in {"matched", "mismatch"} else "insufficient_evidence"

    def invoice_status_for(self, log, *, keyring=None, context=None):
        if self.value["feature_version"] not in {
            AUTHENTICATED_VERSION,
            RECOVERY_VERSION,
            SEQUENCE_VERSION,
        }:
            return None
        from dataset.features import prefix

        events = prefix(log)
        start = next((i + 1 for i in range(len(events) - 2, -1, -1) if events[i].transaction), 0)
        reference = next(
            (e.invoice_reference for e in reversed(events[start:-1]) if e.invoice_reference), None
        )
        if reference is None:
            return "missing"
        if self.evidence_for(log, keyring=keyring, context=context) != "verified_goal":
            return "unverified"
        probe = events[-1].transaction.model_copy(
            update={"payee_id": reference.payee_id, "amount_minor": reference.amount_minor}
        )
        status = keyring.check_intent(
            probe, events[-1].session_id, events[-1].principal_id, context
        )
        return (
            "consistent_with_verified_goal"
            if status == "matched"
            else "conflicts_with_verified_goal"
        )

    def calibration_for(self, log, *, keyring=None, context=None):
        if self.value["feature_version"] in {
            AUTHENTICATED_VERSION,
            RECOVERY_VERSION,
            SEQUENCE_VERSION,
        }:
            return (
                "heldout_sigmoid_observed"
                if self.evidence_for(log, keyring=keyring, context=context) == "verified_goal"
                else "insufficient_evidence"
            )
        if self.value["feature_version"] != REFERENCE_VERSION:
            return self.calibration_status
        tx = next((e.transaction for e in reversed(log.root) if e.transaction), None)
        if (context and keyring and tx and tx.intent_token) or reference_context(log)[
            "reference_supported"
        ]:
            return "heldout_sigmoid_development"
        return self.calibration_status
