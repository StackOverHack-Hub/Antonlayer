"""Features computed only from the observed prefix, never from labels or collection metadata."""

import math
from collections import Counter
from itertools import pairwise
from statistics import mean, median, pstdev

from backend.models import EventLog

FEATURE_VERSION = "event-prefix-behaviour-v3"
LEGACY_ACTOR_FEATURES = [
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
ACTOR_FEATURES = LEGACY_ACTOR_FEATURES + [
    "log_gap_p10",
    "log_gap_p90",
    "zero_gap_fraction",
    "gap_lag1_correlation",
    "gap_successive_change",
    "event_transition_entropy",
    "event_bigram_repeat_fraction",
    "event_trigram_repeat_fraction",
    "max_event_run_fraction",
    "target_input_fraction",
    "event_run_max",
    "prior_transactions",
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
BEHAVIOUR_RISK_FEATURES = LEGACY_RISK_FEATURES + [
    "history_available",
    "log_amount_median_ratio",
    "log_amount_last_ratio",
    "amount_robust_deviation",
    "amount_prior_rank",
    "prior_amount_cv",
    "recipient_frequency",
    "dominant_payee_share",
    "payee_history_entropy",
    "recipient_switched_from_last",
    "category_prior_share",
    "log_recent_amount_ratio",
]
INTENT_FEATURES = ["task_intent_matched", "task_intent_mismatch", "task_intent_invalid"]
V2_RISK_FEATURES = LEGACY_RISK_FEATURES + INTENT_FEATURES
RISK_FEATURES = BEHAVIOUR_RISK_FEATURES + [
    "task_intent_matched",
    "task_intent_mismatch",
    "task_intent_invalid",
]
METADATA_FEATURES = ["channel_browser_fraction", "channel_http_fraction", "channel_tool_fraction"]


def prefix(log: EventLog):
    index = next((i for i in range(len(log.root) - 1, -1, -1) if log.root[i].transaction), None)
    return log.root if index is None else log.root[: index + 1]


def entropy(values):
    counts = Counter(values)
    total = sum(counts.values())
    return -sum(n / total * math.log2(n / total) for n in counts.values()) if total else 0.0


def percentile(values, fraction):
    ordered = sorted(values)
    index = (len(ordered) - 1) * fraction
    low = int(index)
    return ordered[low] + (ordered[min(low + 1, len(ordered) - 1)] - ordered[low]) * (index - low)


def sequence_features(events, gaps):
    kinds = [event.event_type for event in events]
    bigrams = list(pairwise(kinds))
    trigrams = list(zip(kinds, kinds[1:], kinds[2:], strict=False))
    runs, run = [], 1
    for before, after in pairwise(kinds):
        if before == after:
            run += 1
        else:
            runs.append(run)
            run = 1
    runs.append(run)
    left, right = gaps[:-1], gaps[1:]
    correlation = 0.0
    if len(left) > 1:
        lm, rm = mean(left), mean(right)
        denominator = math.sqrt(
            sum((v - lm) ** 2 for v in left) * sum((v - rm) ** 2 for v in right)
        )
        if denominator:
            correlation = (
                sum((x - lm) * (y - rm) for x, y in zip(left, right, strict=True)) / denominator
            )
    start = next((i + 1 for i in range(len(events) - 2, -1, -1) if events[i].transaction), 0)
    tail = events[start:-1]
    return {
        "log_gap_p10": math.log1p(percentile(gaps, 0.1)),
        "log_gap_p90": math.log1p(percentile(gaps, 0.9)),
        "zero_gap_fraction": sum(g == 0 for g in gaps) / len(gaps),
        "gap_lag1_correlation": max(-1.0, min(1.0, correlation)),
        "gap_successive_change": mean(abs(y - x) for x, y in pairwise(gaps)) / max(mean(gaps), 1)
        if len(gaps) > 1
        else 0.0,
        "event_transition_entropy": entropy(bigrams),
        "event_bigram_repeat_fraction": 1 - len(set(bigrams)) / len(bigrams) if bigrams else 0.0,
        "event_trigram_repeat_fraction": 1 - len(set(trigrams)) / len(trigrams)
        if trigrams
        else 0.0,
        "max_event_run_fraction": max(runs) / len(events),
        "event_run_max": float(max(runs)),
        "target_input_fraction": sum(
            e.event_type in {"click", "keystroke", "form_submit"} for e in tail
        )
        / len(tail)
        if tail
        else 0.0,
    }


def history_features(events, tx, prior):
    amounts = [t.amount_minor for t in prior]
    centre = median(amounts) if amounts else 0
    mad = median(abs(v - centre) for v in amounts) if amounts else 0
    recipients = Counter(t.payee_id for t in prior)
    recent = [
        e.transaction
        for e in events[:-1]
        if e.transaction and events[-1].timestamp_ms - e.timestamp_ms <= 60000
    ]
    return {
        "history_available": float(len(prior) >= 2),
        "log_amount_median_ratio": math.log1p(tx.amount_minor / max(centre, 100)) if tx else 0.0,
        "log_amount_last_ratio": math.log1p(
            tx.amount_minor / max(amounts[-1] if amounts else 0, 100)
        )
        if tx
        else 0.0,
        "amount_robust_deviation": min(
            100.0, abs(tx.amount_minor - centre) / max(1.4826 * mad, 0.1 * centre, 100)
        )
        if tx and amounts
        else 0.0,
        "amount_prior_rank": sum(v <= tx.amount_minor for v in amounts) / len(amounts)
        if tx and amounts
        else 0.0,
        "prior_amount_cv": pstdev(amounts) / max(mean(amounts), 100) if amounts else 0.0,
        "recipient_frequency": recipients[tx.payee_id] / len(prior) if tx and prior else 0.0,
        "dominant_payee_share": max(recipients.values()) / len(prior) if prior else 0.0,
        "payee_history_entropy": entropy(t.payee_id for t in prior),
        "recipient_switched_from_last": float(tx.payee_id != prior[-1].payee_id)
        if tx and prior
        else 0.0,
        "category_prior_share": sum(t.merchant_category == tx.merchant_category for t in prior)
        / len(prior)
        if tx and prior
        else 0.0,
        "log_recent_amount_ratio": math.log1p(
            tx.amount_minor / max(sum(t.amount_minor for t in recent) / max(len(recent), 1), 100)
        )
        if tx
        else 0.0,
    }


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
    result.update(sequence_features(events, gaps))
    result.update(history_features(events, tx, prior))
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


PROFILE_SUPPORT = {
    "min_prior_transactions": 2,
    "min_recipient_concentration": 0.75,
    "max_prior_amount_cv": 0.25,
}


def history_supported(features, settings=None):
    limits = settings or PROFILE_SUPPORT
    return (
        features["prior_transactions"] >= limits["min_prior_transactions"]
        and features["dominant_payee_share"] >= limits["min_recipient_concentration"]
        and features["prior_amount_cv"] <= limits["max_prior_amount_cv"]
    )
