"""Payment preparation features from the observed prefix, without task or source labels."""

import math
from statistics import mean, median, pstdev

from dataset.features import ACTOR_FEATURES, BEHAVIOUR_RISK_FEATURES, extract, prefix

JOINT_FEATURE_VERSION = "event-prefix-joint-v4"
PHASE_FEATURES = ["phase_supported"] + [
    name
    for field in ("duration", "decision_gap", "events", "inputs")
    for name in (
        f"target_{field}",
        f"phase_{field}_ratio",
        f"phase_{field}_deviation",
        f"prior_phase_{field}_cv",
    )
]
JOINT_ACTOR_FEATURES = list(
    dict.fromkeys(ACTOR_FEATURES + BEHAVIOUR_RISK_FEATURES + PHASE_FEATURES)
)
JOINT_RISK_FEATURES = BEHAVIOUR_RISK_FEATURES + PHASE_FEATURES


def extract_joint(log, *, keyring=None, context=None):
    result = extract(log, keyring=keyring, context=context)
    events = prefix(log)
    stages, start = [], 0
    for index, event in enumerate(events):
        if event.transaction:
            segment = events[start : index + 1]
            preparation = segment[:-1]
            stages.append(
                (
                    event.timestamp_ms - segment[0].timestamp_ms,
                    event.timestamp_ms - preparation[-1].timestamp_ms if preparation else 0,
                    len(preparation),
                    sum(e.event_type in {"click", "keystroke", "form_submit"} for e in preparation),
                )
            )
            start = index + 1
    target = stages[-1] if stages else (0, 0, 0, 0)
    # Consecutive historical transactions do not provide measured preparation phases.
    prior = [stage for stage in stages[:-1] if stage[0] > 0 and stage[2] > 0]
    result["phase_supported"] = float(len(prior) >= 2 and target[0] > 0 and target[2] > 0)
    for index, field in enumerate(("duration", "decision_gap", "events", "inputs")):
        values = [stage[index] for stage in prior]
        centre = median(values) if values else 0
        result[f"target_{field}"] = math.log1p(target[index])
        result[f"phase_{field}_ratio"] = math.log1p(target[index] / max(centre, 1))
        result[f"phase_{field}_deviation"] = min(
            100.0, abs(target[index] - centre) / max(0.1 * centre, 1)
        )
        result[f"prior_phase_{field}_cv"] = pstdev(values) / max(mean(values), 1) if values else 0.0
    return result
