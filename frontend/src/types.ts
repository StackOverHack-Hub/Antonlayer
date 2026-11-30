export type Action = "allow" | "step_up" | "hold" | "block";
export type Scenario = "human" | "legitimate-agent" | "malicious-agent";
export type Decision = {
  agent_class: "human" | "scripted_bot" | "llm_agent";
  agent_class_probabilities: Record<string, number>;
  actor_uncertain: boolean;
  actor_assessment?: "unresolved" | "automation_likely" | "behavioural_estimate" | "verified_delegation" | null;
  behavioral_agent_class?: "human" | "scripted_bot" | "llm_agent";
  actor_evidence?: "behavioral" | "verified_agent_request";
  trust_score: number;
  trust_score_basis: "risk_estimate" | "authority_failure" | "insufficient_evidence";
  scoring_contract_version: string;
  risk_probability: number | null;
  diagnostic_risk_score?: number | null;
  invoice_context_status?: "missing" | "unverified" | "consistent_with_verified_goal" | "conflicts_with_verified_goal" | null;
  risk_evidence?: "verified_goal" | "insufficient_evidence" | null;
  actor_verdict?: "verified_agent_request" | "unresolved" | null;
  identity_status: string;
  mandate_status: string;
  action: Action;
  reasons: {
    code: string;
    message: string;
    evidence: Record<string, unknown>;
  }[];
  action_costs_inr: Record<Action, number> | null;
  cost_optimal_action: Action | null;
  cost_policy_status: "evaluated" | "insufficient_evidence" | "no_transaction";
  policy_override_reasons: string[];
  scoring_latency_ms: number;
  decision_id: string;
  state_version: number;
  expires_at_ms: number;
  transaction_digest: string;
  model_version: string;
  calibration_status: string;
  data_scope: "rules" | "development_mixed" | "observed";
};
export type Transaction = {
  transaction_id: string;
  amount_minor: number;
  payee_id: string;
  idempotency_key: string;
  delegated: boolean;
};
export type Receipt = {
  receipt_id: string;
  status: string;
  amount_minor: number;
  payee_id: string;
};
export type Payment = {
  transaction: Transaction;
  decision: Decision | null;
  receipt: Receipt | null;
};
export type BankEvent = {
  event_id: string;
  session_id: string;
  principal_id: string;
  timestamp_ms: number;
  server_sequence: number;
  event_type: string;
  page?: string;
  source: string;
  transaction?: Transaction;
  invoice_reference?: { payee_id: string; amount_minor: number } | null;
};
export type Snapshot = {
  version: number;
  session_id: string;
  principal_id: string;
  mode: "human" | "agent" | "script";
  setup: "demo" | "observed";
  balance_minor: number;
  payees: {
    id: string;
    name: string;
    merchant_category: string;
    known: number;
  }[];
  mandates: {
    id: string;
    revoked: number;
    claims: { payee_ids: string[]; max_amount_minor: number; exp: number };
  }[];
  events: BankEvent[];
  payments: Payment[];
};
