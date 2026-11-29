"""Features computed only from the observed prefix, never from labels or collection metadata."""

import math
from collections import Counter
from itertools import pairwise
from statistics import mean, median, pstdev

from backend.models import EventLog

FEATURE_VERSION = "event-prefix-intent-v2"
ACTOR_FEATURES = [
    "log_duration_ms",
    "log_gap_mean",
    "log_gap_median",
    "gap_cv",
    "fast_gap_fraction",
    "long_gap_fraction",
    "event_count",
    "page_view_fraction",
    "click_fraction",
    "keystroke_fraction",
    "form_submit_fraction",
    "api_call_fraction",
    "transaction_fraction",
    "unique_pages",
    "repeat_transition_fraction",
    "page_entropy",
    "interaction_count_mean",
]
LEGACY_RISK_FEATURES = [
    "log_amount_minor",
    "new_payee",
    "prior_transactions",
    "recent_transactions",
    "log_amount_ratio",
    "log_prior_amount_mean",
    "recipient_repeat_count",
    "prior_new_payee_fraction",
    "merchant_utilities",
    "merchant_services",
    "merchant_personal",
]
RISK_FEATURES = LEGACY_RISK_FEATURES + [
    "task_intent_matched",
    "task_intent_mismatch",
    "task_intent_invalid",
]
METADATA_FEATURES = ["channel_browser_fraction", "channel_http_fraction", "channel_tool_fraction"]


def prefix(log: EventLog):
    index = next((i for i in range(len(log.root) - 1, -1, -1) if log.root[i].transaction), None)
    return log.root if index is None else log.root[: index + 1]


def extract(
    log: EventLog, *, metadata_ablation=False, keyring=None, context=None
) -> dict[str, float]:
    events = prefix(log)
    count = len(events)
    gaps = [b.timestamp_ms - a.timestamp_ms for a, b in pairwise(events)] or [0]
    gap_mean = mean(gaps)
    kinds = Counter(e.event_type for e in events)
    pages = [e.page or "" for e in events]
    transitions = list(pairwise(pages))
    page_counts = Counter(pages)
    result = {
        "log_duration_ms": math.log1p(events[-1].timestamp_ms - events[0].timestamp_ms),
        "log_gap_mean": math.log1p(gap_mean),
        "log_gap_median": math.log1p(median(gaps)),
        "gap_cv": pstdev(gaps) / max(gap_mean, 1),
        "fast_gap_fraction": sum(g < 150 for g in gaps) / len(gaps),
        "long_gap_fraction": sum(g > 2000 for g in gaps) / len(gaps),
        "event_count": float(count),
        "unique_pages": float(len(page_counts)),
        "repeat_transition_fraction": 1 - len(set(transitions)) / max(len(transitions), 1),
        "page_entropy": -sum((n / count) * math.log2(n / count) for n in page_counts.values()),
        "interaction_count_mean": mean(e.interaction_count or 0 for e in events),
    }
    for kind in ("page_view", "click", "keystroke", "form_submit", "api_call", "transaction"):
        result[f"{kind}_fraction"] = kinds[kind] / count
    tx = events[-1].transaction
    prior = [e.transaction for e in events[:-1] if e.transaction]
    prior_mean = mean(t.amount_minor for t in prior) if prior else 0
    result.update(
        {
            "log_amount_minor": math.log1p(tx.amount_minor) if tx else 0,
            "new_payee": float(tx.new_payee) if tx else 0,
            "prior_transactions": float(len(prior)),
            "recent_transactions": float(
                sum(
                    e.transaction is not None and events[-1].timestamp_ms - e.timestamp_ms <= 60000
                    for e in events[:-1]
                )
            ),
            "log_amount_ratio": math.log1p(tx.amount_minor / max(prior_mean, 100)) if tx else 0,
            "log_prior_amount_mean": math.log1p(prior_mean),
            "recipient_repeat_count": float(sum(t.payee_id == tx.payee_id for t in prior))
            if tx
            else 0,
            "prior_new_payee_fraction": mean(t.new_payee for t in prior) if prior else 0,
        }
    )
    for category in ("utilities", "services", "personal"):
        result[f"merchant_{category}"] = float(tx.merchant_category == category) if tx else 0
    status = "unavailable"
    if tx and keyring is not None and context is not None:
        status = keyring.check_intent(tx, events[-1].session_id, events[-1].principal_id, context)
    result.update(
        {
            "task_intent_matched": float(status == "matched"),
            "task_intent_mismatch": float(status == "mismatch"),
            "task_intent_invalid": float(status not in {"unavailable", "matched", "mismatch"}),
        }
    )
    if metadata_ablation:
        channels = Counter(e.client.control_channel for e in events)
        result.update(
            {f"channel_{c}_fraction": channels[c] / count for c in ("browser", "http", "tool")}
        )
    return result


def behavioural_fingerprint(log: EventLog) -> list[dict]:
    """Ignore IDs/tokens/absolute clocks. Detect renamed copies across partition boundaries."""
    events = prefix(log)
    start = events[0].timestamp_ms
    result = []
    for event in events:
        tx = event.transaction
        result.append(
            {
                "time": event.timestamp_ms - start,
                "type": event.event_type,
                "page": event.page,
                "count": event.interaction_count,
                "amount": tx.amount_minor if tx else None,
                "new_payee": tx.new_payee if tx else None,
                "category": tx.merchant_category if tx else None,
            }
        )
    return result
