"""Auditable JSON model inference. Loading a model never executes pickle/code."""

import json
import math
import struct
from pathlib import Path

from backend.models import EventLog
from dataset.features import (
    ACTOR_FEATURES,
    FEATURE_VERSION,
    LEGACY_RISK_FEATURES,
    RISK_FEATURES,
    extract,
)
from dataset.records import digest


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
            FEATURE_VERSION,
            "event-prefix-v1",
        }:
            raise ValueError("Unsupported model/feature version")
        if digest({k: v for k, v in value.items() if k != "bundle_hash"}) != value["bundle_hash"]:
            raise ValueError("Model bundle checksum mismatch")
        if value["actor"]["features"] != ACTOR_FEATURES or value["risk"]["features"] != (
            LEGACY_RISK_FEATURES if value["feature_version"] == "event-prefix-v1" else RISK_FEATURES
        ):
            raise ValueError("Model uses an unexpected feature contract")
        if set(value["actor"]["classes"]) != {"human", "scripted_bot", "llm_agent"}:
            raise ValueError("Actor model must contain all three classes")
        if value["risk"]["classes"] != ["0", "1"]:
            raise ValueError("Invalid risk classes")
        if "risk_fallback" in value and (
            value["risk_fallback"]["features"] != LEGACY_RISK_FEATURES
            or value["risk_fallback"]["classes"] != ["0", "1"]
        ):
            raise ValueError("Invalid fallback risk feature contract")
        self.value = value
        self.version = f"trained-{value['bundle_hash'][:16]}"
        self.data_scope = value["data_scope"]
        self.calibration_status = (
            "heldout_sigmoid_observed"
            if self.data_scope == "observed"
            else "heldout_sigmoid_development"
        )

    @classmethod
    def load(cls, path: Path):
        return cls(json.loads(Path(path).read_text()))

    def predict(self, log: EventLog, *, keyring=None, context=None):
        features = extract(log, keyring=keyring, context=context)
        actor = predict_model(self.value["actor"], features)
        target_tx = next(
            (event.transaction for event in reversed(log.root) if event.transaction), None
        )
        risk_model = self.value["risk"]
        if "risk_fallback" in self.value and not (
            context and target_tx and target_tx.intent_token and keyring
        ):
            risk_model = self.value["risk_fallback"]
        raw = predict_model(risk_model, features)["1"]
        raw = min(max(raw, 1e-9), 1 - 1e-9)
        calibration = risk_model["calibration"]
        risk = sigmoid(calibration["slope"] * math.log(raw / (1 - raw)) + calibration["intercept"])
        return actor, risk
