import hashlib
import json
from collections import Counter
from itertools import pairwise
from statistics import mean, pstdev
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5

from backend.decision_policy import actor_decision, behaviour_review
from backend.models import Action, Decision, EventLog, Reason
from backend.predictor import ModelBundle
from backend.security import Keyring, SecurityContext, digest_payment


def expected_costs(amount_minor: int, probability: float) -> dict[Action, float]:
    amount = amount_minor / 100
    p = probability
    return {
        "allow": amount * p,
        "step_up": 20 * (1 - p) + 0.30 * amount * p,
        "hold": 150 * (1 - p) + 0.10 * amount * p,
        "block": 500 * (1 - p),
    }


def score(
    log: EventLog,
    keyring: Keyring,
    context: SecurityContext,
    started: float | None = None,
    predictor: ModelBundle | None = None,
) -> Decision:
    """Read-only rules baseline. Numeric risk and class weights are not calibrated."""
    started = started if started is not None else perf_counter()
    target_index = next(
        (i for i in range(len(log.root) - 1, -1, -1) if log.root[i].transaction), None
    )
    events = log.root if target_index is None else log.root[: target_index + 1]
    channels = Counter(e.client.control_channel for e in events)
    gaps = [after.timestamp_ms - before.timestamp_ms for before, after in pairwise(events)]
    average_gap = mean(gaps) if gaps else 0
    gap_cv = pstdev(gaps) / average_gap if average_gap else 0
    if channels["tool"]:
        probabilities = {"human": 0.10, "scripted_bot": 0.20, "llm_agent": 0.70}
        signal = "Tool-channel activity suggests an agent; this hint can be spoofed."
    elif channels["http"] or (len(gaps) >= 3 and average_gap < 150 and gap_cv < 0.2):
        probabilities = {"human": 0.15, "scripted_bot": 0.70, "llm_agent": 0.15}
        signal = "HTTP or regular rapid activity suggests scripted automation."
    else:
        probabilities = {"human": 0.70, "scripted_bot": 0.20, "llm_agent": 0.10}
        signal = "Browser interaction is consistent with a human; actor identity is uncertain."
    model_probability = None
    if predictor is not None:
        probabilities, model_probability = predictor.predict(log, keyring=keyring, context=context)
        signal = "Actor probabilities come from behavioural features in the declared training distribution."
    model_settings = getattr(predictor, "value", {}) if predictor else {}
    actor_threshold = model_settings.get("actor_automation_threshold")
    argmax_actor = max(probabilities, key=probabilities.get)
    behavioral_automation_probability = 1 - probabilities["human"]
    actor = actor_decision(probabilities, actor_threshold)
    behavioral_actor = actor
    limited_actor_evidence = bool(model_settings.get("decision_policy")) and not any(
        e.event_type in {"click", "keystroke", "form_submit"} for e in events
    )
    actor_evidence = "behavioral"
    subtype_uncertain = False
    reasons = []
    probability = model_probability if model_probability is not None else 0.0005
    target = events[-1] if target_index is not None else None
    tx = target.transaction if target else None
    costs = None
    action: Action = "allow"
    identity_status = "not_applicable"
    mandate_status = "not_applicable"
    hard_failure = False
    authority_override = None
    review_reason = None
    if tx:
        if tx.new_payee:
            if predictor is None:
                probability += 0.015
            reasons.append(
                Reason(
                    code="NEW_PAYEE",
                    message="This payee has no completed payment in this session.",
                    evidence={"payee_id": tx.payee_id},
                )
            )
        if tx.amount_minor > 2_000_000:
            if predictor is None:
                probability += 0.08
            reasons.append(
                Reason(
                    code="LARGE_PAYMENT",
                    message="The amount exceeds the baseline review threshold.",
                    evidence={"amount_minor": tx.amount_minor, "threshold_minor": 2_000_000},
                )
            )
        recent = sum(
            e.transaction is not None and target.timestamp_ms - e.timestamp_ms <= 60_000
            for e in events[:-1]
        )
        if recent >= 3:
            if predictor is None:
                probability += 0.08
            reasons.append(
                Reason(
                    code="PAYMENT_VELOCITY_HIGH",
                    message="Several payments were proposed in one minute.",
                    evidence={"prior_proposals": recent, "window_seconds": 60},
                )
            )
        probability = min(probability, 0.95) if predictor is None else probability
        if predictor is not None:
            reasons.insert(
                0,
                Reason(
                    code="MODEL_RISK_ESTIMATE",
                    message="The trained model supplied the risk estimate used by the cost policy.",
                    evidence={
                        "risk_probability": round(probability, 6),
                        "data_scope": predictor.data_scope,
                    },
                ),
            )
        costs = expected_costs(tx.amount_minor, probability)
        action = min(costs, key=costs.get)
        review_action, review_reason = behaviour_review(
            log, action, model_settings.get("decision_policy")
        )
        verification = keyring.verify(
            tx,
            target.session_id,
            target.principal_id,
            context,
            automation_suspected=actor != "human",
        )
        if (
            predictor is not None
            and getattr(predictor, "value", {}).get("actor_evidence_constraint")
            and verification.identity_status == "verified"
            and tx.nonce not in context.used_nonces
        ):
            # This verifies a registered key signed this fresh request. It does not
            # prove whether that agent uses an LLM. Keep behaviour-only output visible.
            automation_mass = probabilities["scripted_bot"] + probabilities["llm_agent"]
            probabilities = {
                "human": 0.0,
                "scripted_bot": probabilities["scripted_bot"] / automation_mass
                if automation_mass
                else 0.5,
                "llm_agent": probabilities["llm_agent"] / automation_mass
                if automation_mass
                else 0.5,
            }
            actor = max(probabilities, key=probabilities.get)
            actor_evidence = "verified_agent_request"
            subtype_uncertain = behavioral_actor == "human"
            signal = (
                "The behavioural subtype estimate is constrained by a fresh verified agent request."
            )
            reasons.append(
                Reason(
                    code="VERIFIED_AGENT_ORIGIN",
                    message="This request is signed for a registered agent; the session producer and agent implementation remain estimates.",
                )
            )
        identity_status = verification.identity_status
        mandate_status = verification.mandate_status
        hard_failure = verification.hard_failure
        authority_override = verification.override
        reasons = verification.reasons + reasons
        task_matched = any(r.code == "TASK_INTENT_MATCHED" for r in verification.reasons)
        if review_reason and not task_matched and not verification.override:
            action = review_action
            reasons.append(
                Reason(
                    code=review_reason,
                    message="Confirm this exact recipient and amount before execution. Behaviour alone does not establish whether this payment is intended.",
                    evidence={"risk_cost_action": min(costs, key=costs.get)},
                )
            )
        action = verification.override or action
    if not reasons:
        reasons.append(
            Reason(
                code="NO_BASELINE_RISK_TRIGGER",
                message="No baseline risk threshold was exceeded in the observed session.",
            )
        )
    reasons.append(
        Reason(
            code="ACTOR_MODEL_SIGNAL" if predictor else "ACTOR_RULE_SIGNAL",
            message=signal,
            evidence={"mean_gap_ms": round(average_gap, 2), "tool_events": channels["tool"]},
        )
    )
    if actor_threshold is not None:
        reasons.append(
            Reason(
                code="ACTOR_AUTOMATION_THRESHOLD",
                message="The behavioural actor decision uses a validation-fitted threshold to limit human-proxy false automation flags. Probabilities remain unchanged; uncertain human decisions do not prove human identity.",
                evidence={
                    "automation_probability": round(behavioral_automation_probability, 6),
                    "threshold": actor_threshold,
                    "argmax_actor": argmax_actor,
                },
            )
        )
    if limited_actor_evidence:
        reasons.append(
            Reason(
                code="ACTOR_EVIDENCE_LIMITED",
                message="This trace has no recorded input interactions. Its actor subtype remains uncertain; a verified agent request proves delegation, not an implementation type.",
            )
        )
    model_version = predictor.version if predictor is not None else "rules-v0.1"
    identity = hashlib.sha256(
        json.dumps(log.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    uncertain = (
        subtype_uncertain
        or limited_actor_evidence
        or behavioral_actor != argmax_actor
        or max(probabilities.values()) < 0.8
    )
    assessment = None
    if model_settings.get("actor_assessment_version"):
        assessment = (
            "verified_delegation"
            if actor_evidence == "verified_agent_request"
            else "automation_likely"
            if 1 - probabilities["human"] >= 0.8
            else "unresolved"
            if uncertain
            else "behavioural_estimate"
        )
    risk_evidence = (
        predictor.evidence_for(log, keyring=keyring, context=context)
        if hasattr(predictor, "evidence_for")
        else None
    )
    invoice_status = (
        predictor.invoice_status_for(log, keyring=keyring, context=context)
        if hasattr(predictor, "invoice_status_for")
        else None
    )
    if invoice_status == "conflicts_with_verified_goal":
        reasons.append(
            Reason(
                code="INVOICE_CONTEXT_CONFLICT",
                message="Invoice fields conflict with the current verified task goal. The goal controls the risk estimate. Document agreement alone does not prove invoice authenticity.",
            )
        )
    abstained = risk_evidence == "insufficient_evidence"
    if abstained:
        if tx and not hard_failure:
            action = "step_up"
        reasons = [r for r in reasons if r.code != "MODEL_RISK_ESTIMATE"]
        reasons.append(
            Reason(
                code="RISK_EVIDENCE_INSUFFICIENT",
                message="No current verified task goal is available. Confirm the exact payment. The behavioural diagnostic is not a payment intent estimate.",
                evidence={"diagnostic_risk_score": round(probability, 6)},
            )
        )
    trust_basis = (
        "authority_failure"
        if hard_failure
        else "insufficient_evidence"
        if abstained
        else "risk_estimate"
    )
    # Zero means the payment lacks sufficient positive trust evidence. It does
    # not invent a fraud probability for a model that explicitly abstained.
    trust_score = 0 if hard_failure or abstained else round(100 * (1 - probability))
    if abstained and not hard_failure:
        reasons.append(
            Reason(
                code="TRUST_EVIDENCE_INSUFFICIENT",
                message="The policy trust score is zero because payment evidence is insufficient. This is not a claim that the payment is fraudulent.",
            )
        )
    cost_action = min(costs, key=costs.get) if costs and not abstained else None
    overrides = []
    if authority_override:
        overrides.append(verification.reasons[0].code)
    if abstained and tx and not hard_failure:
        overrides.append("RISK_EVIDENCE_INSUFFICIENT")
    elif review_reason and tx and action != cost_action and not authority_override:
        overrides.append(review_reason)
    # Rank reasons for the action first, then estimates, then supporting facts.
    reasons.sort(
        key=lambda r: 0 if r.code in overrides else 1 if r.code == "MODEL_RISK_ESTIMATE" else 2
    )
    return Decision(
        agent_class=actor,
        behavioral_agent_class=behavioral_actor,
        actor_evidence=actor_evidence,
        agent_class_probabilities=probabilities,
        actor_uncertain=uncertain,
        actor_assessment=assessment,
        trust_score=trust_score,
        trust_score_basis=trust_basis,
        risk_probability=None if abstained else probability,
        diagnostic_risk_score=probability if abstained else None,
        risk_evidence=risk_evidence,
        invoice_context_status=invoice_status,
        actor_verdict=(
            "verified_agent_request" if actor_evidence == "verified_agent_request" else "unresolved"
        )
        if model_settings.get("risk_evidence_policy")
        else None,
        identity_status=identity_status,
        mandate_status=mandate_status,
        action=action,
        reasons=reasons,
        action_costs_inr={key: round(value, 4) for key, value in costs.items()}
        if costs and not abstained
        else None,
        cost_optimal_action=cost_action,
        cost_policy_status="no_transaction"
        if not tx
        else "insufficient_evidence"
        if abstained
        else "evaluated",
        policy_override_reasons=overrides,
        scoring_latency_ms=round((perf_counter() - started) * 1000, 3),
        decision_id=str(
            uuid5(
                NAMESPACE_URL, f"kya-score-v1.1:{model_version}:{identity}:{context.state_version}"
            )
        ),
        state_version=context.state_version,
        transaction_digest=digest_payment(tx, target.session_id, target.principal_id)
        if tx
        else None,
        expires_at_ms=context.now_ms + 120_000,
        model_version=model_version,
        calibration_status=(
            predictor.calibration_for(log, keyring=keyring, context=context)
            if hasattr(predictor, "calibration_for")
            else predictor.calibration_status
        )
        if predictor
        else "uncalibrated_rules",
        data_scope=predictor.data_scope if predictor else "rules",
        policy_version=model_settings.get("decision_policy", {}).get(
            "version", "task-intent-cost-v0.2"
        ),
    )
