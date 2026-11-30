"""Pre-proposal document context. This evidence is not authority or actor identity."""

import math
from copy import deepcopy

from dataset.features import prefix
from dataset.preparation_features import extract_preparation

REFERENCE_VERSION = "event-prefix-reference-v6"
AUTHENTICATED_VERSION = "event-prefix-authenticated-v7"
RECOVERY_VERSION = "event-prefix-passive-recovery-v8"
REFERENCE_FEATURES = [
    "reference_supported",
    "reference_recipient_changed",
    "reference_log_amount_ratio",
    "reference_amount_deviation",
    "reference_reads",
    "reference_age_events",
]


def reference_context(log):
    events = prefix(log)
    start = next((i + 1 for i in range(len(events) - 2, -1, -1) if events[i].transaction), 0)
    reads = [
        (i, e.invoice_reference)
        for i, e in enumerate(events[start:-1], start)
        if e.invoice_reference is not None
    ]
    tx = events[-1].transaction
    out = dict.fromkeys(REFERENCE_FEATURES, 0.0)
    if not reads or tx is None:
        return out
    index, reference = reads[-1]
    out.update(
        reference_supported=1.0,
        reference_recipient_changed=float(tx.payee_id != reference.payee_id),
        reference_log_amount_ratio=math.log(tx.amount_minor / reference.amount_minor),
        reference_amount_deviation=abs(tx.amount_minor - reference.amount_minor)
        / reference.amount_minor,
        reference_reads=float(len(reads)),
        reference_age_events=float(len(events) - 1 - index),
    )
    return out


def extract_reference(log, *, keyring=None, context=None):
    return {**extract_preparation(log, keyring=keyring, context=context), **reference_context(log)}


def materialize_reference(events, audit):
    """Backfill only actual recorded read_invoice results, never labels or task goals."""
    result = deepcopy(events)
    phases = [h.get("audit", {}) for h in audit.get("history_tasks", [])] + [audit]
    ends = [i for i, e in enumerate(result) if e.get("transaction")]
    changed = 0
    if len(phases) != len(ends):
        return result, changed
    start = 0
    for end, phase in zip(ends, phases, strict=True):
        tools = phase.get("tools", [])
        reads = [
            t for t in tools if t.get("name") in {"read_invoice", "get_balance", "list_payees"}
        ]
        pages = [i for i in range(start, end) if result[i]["event_type"] == "page_view"]
        if reads:
            if len(reads) != len(pages):
                raise ValueError("Tool audit and observed reads do not align")
            for index, tool in zip(pages, reads, strict=True):
                if tool["name"] != "read_invoice":
                    continue
                invoice = tool["result"]
                reference = {k: invoice[k] for k in ("payee_id", "amount_minor")}
                existing = result[index].get("invoice_reference")
                if existing is not None and existing != reference:
                    raise ValueError("Observed reference differs from executed tool result")
                if existing is None:
                    result[index]["invoice_reference"] = reference
                    changed += 1
        start = end + 1
    return result, changed
