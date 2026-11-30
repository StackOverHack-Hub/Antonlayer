"""Ordered payment-stage telemetry. No document, identity, authority, or audit inputs."""

import math
from itertools import pairwise
from statistics import median

from dataset.features import prefix
from dataset.preparation_features import PREPARATION_FEATURES, extract_preparation

SEQUENCE_VERSION = "event-prefix-sequence-v9"
KINDS = ("page_view", "click", "keystroke", "form_submit", "api_call", "transaction")
SEQUENCE_ONLY = (
    [f"stage_first_gap_{i}" for i in range(6)]
    + [f"stage_last_gap_{i}" for i in range(6)]
    + [f"stage_gap_change_{i}" for i in range(6)]
    + [f"stage_kind_{i}_{kind}" for i in range(6) for kind in KINDS]
    + [f"transition_{a}_{b}" for a in KINDS for b in KINDS]
    + [
        "target_stage_fraction",
        "stage_read_gap_median",
        "stage_read_gap_history_ratio",
        "stage_last_gap_history_ratio",
        "stage_input_after_read",
        "stage_input_before_read",
        "history_same_payee_streak",
        "history_amount_signed_change",
    ]
)
SEQUENCE_FEATURES = PREPARATION_FEATURES + SEQUENCE_ONLY


def extract_sequence(log, *, keyring=None, context=None):
    values = extract_preparation(log, keyring=keyring, context=context)
    events = prefix(log)
    stages, start = [], 0
    for i, event in enumerate(events):
        if event.transaction:
            stages.append(events[start : i + 1])
            start = i + 1
    target = stages[-1] if stages else events
    gaps = [b.timestamp_ms - a.timestamp_ms for a, b in pairwise(target)]
    old = [s for s in stages[:-1] if len(s) > 1]
    prior_gaps = [[b.timestamp_ms - a.timestamp_ms for a, b in pairwise(s)] for s in old]
    first = [i for i, e in enumerate(target[:-1]) if e.event_type == "page_view"]
    read_gaps = [gaps[i - 1] for i in first if i > 0]
    old_reads = [
        s[i].timestamp_ms - s[i - 1].timestamp_ms
        for s in old
        for i in range(1, len(s) - 1)
        if s[i].event_type == "page_view"
    ]
    out = dict.fromkeys(SEQUENCE_ONLY, 0.0)
    for i in range(6):
        out[f"stage_first_gap_{i}"] = math.log1p(gaps[i]) if i < len(gaps) else 0.0
        out[f"stage_last_gap_{i}"] = math.log1p(gaps[-1 - i]) if i < len(gaps) else 0.0
        if i < len(gaps) and prior_gaps:
            reference = [g[-1 - i] for g in prior_gaps if len(g) > i]
            if reference:
                out[f"stage_gap_change_{i}"] = max(
                    -12.0, min(12.0, math.log((1 + gaps[-1 - i]) / (1 + median(reference))))
                )
        if i < len(target):
            key = f"stage_kind_{i}_{target[-1 - i].event_type}"
            if key in out:
                out[key] = 1.0
    for a, b in pairwise(target):
        key = f"transition_{a.event_type}_{b.event_type}"
        if key in out:
            out[key] += 1 / max(1, len(target) - 1)
    centre = median(old_reads) if old_reads else 0
    now = median(read_gaps) if read_gaps else 0
    previous_last = median(g[-1] for g in prior_gaps) if prior_gaps else 0
    prior_tx = [e.transaction for e in events[:-1] if e.transaction]
    tx = events[-1].transaction
    streak = 0
    for prior in reversed(prior_tx):
        if prior.payee_id != prior_tx[-1].payee_id:
            break
        streak += 1
    out.update(
        target_stage_fraction=len(target) / len(events),
        stage_read_gap_median=math.log1p(now),
        stage_read_gap_history_ratio=math.log1p(now / max(1, centre)),
        stage_last_gap_history_ratio=math.log1p((gaps[-1] if gaps else 0) / max(1, previous_last)),
        stage_input_after_read=float(
            sum(
                e.event_type in {"click", "keystroke", "form_submit"}
                for e in target[first[0] + 1 : -1]
            )
        )
        if first
        else 0.0,
        stage_input_before_read=float(
            sum(e.event_type in {"click", "keystroke", "form_submit"} for e in target[: first[0]])
        )
        if first
        else 0.0,
        history_same_payee_streak=float(streak),
        history_amount_signed_change=math.log(tx.amount_minor / prior_tx[-1].amount_minor)
        if tx and prior_tx
        else 0.0,
    )
    return {**values, **out}
