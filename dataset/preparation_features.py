"""Within-session planning baselines, including the first payment preparation."""

import math
from statistics import median

from dataset.features import prefix
from dataset.joint_features import JOINT_ACTOR_FEATURES, extract_joint

PREPARATION_VERSION = "event-prefix-preparation-v5"
PLANNING_FEATURES = [
    "log_planning_gap",
    "decision_planning_ratio",
    "decision_planning_difference",
    "planning_history_ratio",
    "decision_history_ratio",
    "target_read_count",
    "target_api_count",
    "target_input_count",
    "preparation_observed_support",
]
PREPARATION_FEATURES = JOINT_ACTOR_FEATURES + PLANNING_FEATURES
ACTOR_LOGIT_FEATURES = ["log_p_human", "log_p_llm_agent", "log_p_scripted_bot"]


def observed_preparation_supported(log):
    events = prefix(log)
    return (
        events[0].event_type == "api_call"
        and events[0].page == "session_start"
        and any(e.event_type == "form_submit" and e.page == "mandate_approval" for e in events)
        and events[-1].transaction is not None
        and any(e.event_type == "page_view" for e in events[:-1])
    )


def extract_preparation(log, *, keyring=None, context=None):
    values = extract_joint(log, keyring=keyring, context=context)
    events = prefix(log)
    stages, start = [], 0
    for index, event in enumerate(events):
        if not event.transaction:
            continue
        preparation = events[start:index]
        reads = [i for i in range(start, index) if events[i].event_type == "page_view"]
        first = reads[0] if reads else start
        planning = (
            events[first].timestamp_ms - events[max(0, first - 1)].timestamp_ms if reads else 0
        )
        decision = event.timestamp_ms - preparation[-1].timestamp_ms if preparation else 0
        stages.append(
            (
                planning,
                decision,
                len(reads),
                sum(e.event_type == "api_call" for e in preparation),
                sum(e.event_type in {"click", "keystroke", "form_submit"} for e in preparation),
            )
        )
        start = index + 1
    target = stages[-1] if stages else (0, 0, 0, 0, 0)
    old = [s for s in stages[:-1] if s[0] > 0 and s[1] > 0]
    planning, decision = target[:2]
    values.update(
        {
            "log_planning_gap": math.log1p(planning),
            "decision_planning_ratio": math.log1p(decision / max(planning, 1)),
            "decision_planning_difference": max(
                -100, min(100, (decision - planning) / max(planning, 1))
            ),
            "planning_history_ratio": math.log1p(
                planning / max(median(s[0] for s in old) if old else 0, 1)
            ),
            "decision_history_ratio": math.log1p(
                decision / max(median(s[1] for s in old) if old else 0, 1)
            ),
            "target_read_count": float(target[2]),
            "target_api_count": float(target[3]),
            "target_input_count": float(target[4]),
            "preparation_observed_support": float(observed_preparation_supported(log)),
        }
    )
    return values
