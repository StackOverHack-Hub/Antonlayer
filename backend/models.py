import json
from itertools import pairwise
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel, field_validator, model_validator

Identifier = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9_.:-]+$")]
Money = Annotated[int, Field(strict=True, gt=0, le=100_000_000)]
Actor = Literal["human", "scripted_bot", "llm_agent"]
Action = Literal["allow", "step_up", "hold", "block"]
Category = Literal["utilities", "services", "personal"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Device(Model):
    kind: Literal["desktop", "mobile"] = "desktop"
    browser: str = Field(default="Demo browser", max_length=80)


class Client(Model):
    control_channel: Literal["browser", "http", "tool"] = "browser"


class Transaction(Model):
    transaction_id: Identifier
    amount_minor: Money
    currency: Literal["INR"] = "INR"
    payee_id: Identifier
    new_payee: bool
    merchant_category: Category
    delegated: bool = False
    agent_id: Identifier | None = None
    mandate_token: str | None = Field(default=None, max_length=8192)
    request_token: str | None = Field(default=None, max_length=8192)
    intent_token: str | None = Field(default=None, max_length=8192)
    nonce: Identifier
    idempotency_key: Identifier


class InvoiceReference(Model):
    """Observed document fields, not principal approval or verified authority."""

    payee_id: Identifier
    amount_minor: Money


class Event(Model):
    event_id: Identifier
    session_id: Identifier
    principal_id: Identifier
    timestamp_ms: Annotated[int, Field(strict=True, ge=0)]
    server_sequence: Annotated[int, Field(strict=True, ge=1)]
    event_type: Literal["page_view", "click", "keystroke", "form_submit", "api_call", "transaction"]
    source: Literal["server", "client"]
    device: Device
    client: Client
    page: str | None = Field(default=None, max_length=100)
    interaction_count: Annotated[int, Field(strict=True, ge=0, le=10000)] | None = None
    transaction: Transaction | None = None
    invoice_reference: InvoiceReference | None = None

    @model_validator(mode="after")
    def match_payload(self):
        if (self.event_type == "transaction") != (self.transaction is not None):
            raise ValueError("Only transaction events must contain a transaction payload")
        if self.invoice_reference is not None and self.event_type != "page_view":
            raise ValueError("Invoice references belong to document page views")
        return self


class EventLog(RootModel[list[Event]]):
    root: Annotated[list[Event], Field(min_length=1, max_length=2000)]

    @model_validator(mode="after")
    def validate_sequence(self):
        events = self.root
        if len({event.session_id for event in events}) != 1:
            raise ValueError("All events must belong to one session")
        if len({event.principal_id for event in events}) != 1:
            raise ValueError("All events must belong to one principal")
        if len({event.event_id for event in events}) != len(events):
            raise ValueError("Event IDs must be unique")
        transaction_ids = [e.transaction.transaction_id for e in events if e.transaction]
        if len(set(transaction_ids)) != len(transaction_ids):
            raise ValueError("Transaction IDs must be unique")
        for before, after in pairwise(events):
            if after.timestamp_ms < before.timestamp_ms:
                raise ValueError("Events must be in chronological order")
            if after.server_sequence <= before.server_sequence:
                raise ValueError("Server sequence numbers must strictly increase")
        return self


class Reason(Model):
    code: str
    message: str
    evidence: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class Decision(Model):
    agent_class: Actor
    behavioral_agent_class: Actor | None = None
    actor_evidence: Literal["behavioral", "verified_agent_request"] = "behavioral"
    agent_class_probabilities: dict[Actor, float]
    actor_uncertain: bool
    actor_assessment: (
        Literal["unresolved", "automation_likely", "behavioural_estimate", "verified_delegation"]
        | None
    ) = None
    trust_score: int = Field(strict=True, ge=0, le=100)
    trust_score_basis: Literal["risk_estimate", "authority_failure", "insufficient_evidence"]
    scoring_contract_version: str = "kya-score-v1.1"
    risk_probability: float | None = Field(default=None, ge=0, le=1)
    diagnostic_risk_score: float | None = Field(default=None, ge=0, le=1)
    invoice_context_status: (
        Literal[
            "missing", "unverified", "consistent_with_verified_goal", "conflicts_with_verified_goal"
        ]
        | None
    ) = None
    risk_evidence: Literal["verified_goal", "insufficient_evidence"] | None = None
    actor_verdict: Literal["verified_agent_request", "unresolved"] | None = None
    calibration_status: Literal[
        "insufficient_evidence",
        "uncalibrated_rules",
        "heldout_sigmoid_development",
        "heldout_sigmoid_observed",
        "conservative_max_of_calibrated_branches_development",
    ] = "uncalibrated_rules"
    data_scope: Literal["rules", "development_mixed", "observed"] = "rules"
    identity_status: Literal["verified", "unverified", "invalid", "not_applicable"]
    mandate_status: Literal[
        "valid", "missing", "expired", "revoked", "out_of_scope", "invalid", "not_applicable"
    ]
    action: Action
    reasons: list[Reason] = Field(min_length=1)
    action_costs_inr: dict[Action, float] | None
    cost_optimal_action: Action | None = None
    cost_policy_status: Literal["evaluated", "insufficient_evidence", "no_transaction"]
    policy_override_reasons: list[str] = Field(default_factory=list)
    scoring_latency_ms: float
    decision_id: str
    state_version: int
    transaction_digest: str | None
    expires_at_ms: int
    model_version: str = "rules-v0.1"
    policy_version: str = "mandate-cost-v0.1"

    @classmethod
    def from_saved_json(cls, payload: str):
        """Read legacy ledger decisions without weakening the public output schema."""
        value = json.loads(payload)
        if "scoring_contract_version" not in value:
            value["scoring_contract_version"] = "kya-score-v1.0"
            missing = value.get("trust_score") is None
            value["trust_score"] = 0 if missing else value["trust_score"]
            value["trust_score_basis"] = "insufficient_evidence" if missing else "risk_estimate"
            costs = value.get("action_costs_inr")
            value["cost_policy_status"] = (
                "evaluated" if costs else "insufficient_evidence" if missing else "no_transaction"
            )
            value["cost_optimal_action"] = min(costs, key=costs.get) if costs else None
        return cls.model_validate(value)


class SessionCreate(Model):
    mode: Literal["human", "agent", "script"] = "human"
    setup: Literal["demo", "observed"] = "demo"


class Telemetry(Model):
    event_type: Literal["page_view", "click", "keystroke", "form_submit"]
    page: Literal["overview", "payments", "mandate"]
    interaction_count: Annotated[int, Field(strict=True, ge=0, le=10000)] | None = None

    invoice_reference: InvoiceReference | None = None

    @model_validator(mode="after")
    def reference_page(self):
        if self.invoice_reference is not None and self.event_type != "page_view":
            raise ValueError("Invoice references belong to document page views")
        return self


class PayeeCreate(Model):
    name: str = Field(min_length=2, max_length=60)
    merchant_category: Category = "services"

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value


class PaymentCreate(Model):
    amount_minor: Money
    payee_id: Identifier


class MandateCreate(Model):
    payee_ids: list[Identifier] = Field(min_length=1, max_length=20)
    max_amount_minor: Money = 500_000
    budget_minor: Money = 1_000_000
    max_transactions: int = Field(strict=True, ge=1, le=100)
    valid_for_seconds: int = Field(strict=True, ge=60, le=3600)


class ExecuteRequest(Model):
    decision_id: Identifier
    idempotency_key: Identifier


class ConfirmExecuteRequest(ExecuteRequest):
    confirm_reviewed_payment: Literal[True]

    @field_validator("confirm_reviewed_payment", mode="before")
    @classmethod
    def require_explicit_confirmation(cls, value):
        if value is not True:
            raise ValueError("Confirm the reviewed payment explicitly")
        return value


class StepUpRequest(Model):
    decision_id: Identifier
