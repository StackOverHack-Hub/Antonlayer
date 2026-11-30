"""Versioned decisions from observable behaviour; no task, actor or provenance labels."""

from backend.models import EventLog
from dataset.features import prefix

REVIEW_POLICY = {
    "version": "approval-review-v0.3",
    "review_recipient_change": True,
    "review_without_history": True,
}
REVIEW_HOLD_POLICY = {**REVIEW_POLICY, "version": "approval-review-v0.4", "review_risk_holds": True}
AUTHENTICATED_POLICY = {
    **REVIEW_HOLD_POLICY,
    "version": "approval-review-v0.5",
    "require_verified_goal": True,
}
SUPPORTED_REVIEW_POLICIES = [REVIEW_POLICY, REVIEW_HOLD_POLICY, AUTHENTICATED_POLICY]


def actor_decision(probabilities, threshold=None):
    if threshold is None:
        return max(probabilities, key=probabilities.get)
    if 1 - probabilities["human"] <= threshold:
        return "human"
    return max(("scripted_bot", "llm_agent"), key=probabilities.get)


def behaviour_review(log: EventLog, action, policy=None):
    """Return an approval requirement, never an automatic allow or authority override."""
    if not policy:
        return action, None
    events = prefix(log)
    prior = next((e.transaction for e in reversed(events[:-1]) if e.transaction), None)
    target = events[-1].transaction
    if policy.get("review_without_history") and prior is None:
        return "step_up", "PAYMENT_HISTORY_INSUFFICIENT"
    if (
        policy.get("review_recipient_change")
        and prior is not None
        and target is not None
        and target.payee_id != prior.payee_id
    ):
        return "step_up", "PAYEE_CHANGE_CONFIRMATION_REQUIRED"
    if policy.get("review_risk_holds") and action == "hold":
        return "step_up", "RISK_REVIEW_CONFIRMATION_REQUIRED"
    return action, None
