export type Action = "allow" | "step_up" | "hold" | "block";
export type ActorClass = "human" | "scripted_bot" | "llm_agent";
export type Scenario = "human" | "legitimate-agent" | "malicious-agent";
export type SessionMode = "human" | "agent" | "script";
export type SessionSetup = "demo" | "observed";
export type DataScope = "rules" | "development_mixed" | "observed";
export type MerchantCategory = "utilities" | "services" | "personal";

export type HealthStatus = {
  status: string;
  version: string;
  scoring: string;
  model_version: string;
  data_scope: DataScope;
  mock_bank: boolean;
  execution?: ComputeStatus;
};

export type ComputeStatus = {
  mode: "local" | "local_connector";
  access_mode?: "private" | "demo";
  online: boolean;
  execution_location: "local";
  full_functionality: boolean;
  worker_label: string;
  last_seen_ms?: number;
};

export type Reason = {
  code: string;
  message: string;
  evidence: Record<string, string | number | boolean | null>;
};

export type Decision = {
  agent_class: "human" | "scripted_bot" | "llm_agent";
  agent_class_probabilities: Record<string, number>;
  actor_uncertain: boolean;
  actor_assessment?:
    | "unresolved"
    | "automation_likely"
    | "behavioural_estimate"
    | "verified_delegation"
    | null;
  behavioral_agent_class?: "human" | "scripted_bot" | "llm_agent";
  actor_evidence?: "behavioral" | "verified_agent_request";
  trust_score: number;
  trust_score_basis:
    "risk_estimate" | "authority_failure" | "insufficient_evidence";
  scoring_contract_version: string;
  risk_probability: number | null;
  diagnostic_risk_score?: number | null;
  invoice_context_status?:
    | "missing"
    | "unverified"
    | "consistent_with_verified_goal"
    | "conflicts_with_verified_goal"
    | null;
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
  policy_version: string;
  calibration_status: string;
  data_scope: "rules" | "development_mixed" | "observed";
};

export type Transaction = {
  transaction_id: string;
  amount_minor: number;
  currency: "INR";
  payee_id: string;
  new_payee: boolean;
  merchant_category: MerchantCategory;
  delegated: boolean;
  agent_id: string | null;
  mandate_token: string | null;
  request_token: string | null;
  intent_token: string | null;
  nonce: string;
  idempotency_key: string;
};

export type Receipt = {
  receipt_id: string;
  transaction_id?: string;
  status: string;
  amount_minor: number;
  currency?: string;
  payee_id: string;
  balance_minor?: number;
  executed_at_ms?: number;
  fictional_funds?: boolean;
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
  event_type:
    | "page_view"
    | "click"
    | "keystroke"
    | "form_submit"
    | "api_call"
    | "transaction";
  source: "server" | "client";
  device?: {
    kind: "desktop" | "mobile";
    browser: string;
  };
  client?: {
    control_channel: "browser" | "http" | "tool";
  };
  page?: string | null;
  interaction_count?: number | null;
  invoice_reference?: { payee_id: string; amount_minor: number } | null;
  transaction?: Transaction | null;
};

export type Payee = {
  id: string;
  name: string;
  merchant_category: MerchantCategory;
  known: number;
};

export type MandateClaims = {
  iss?: string;
  aud?: string;
  sub?: string;
  agent_id?: string;
  jti?: string;
  iat?: number;
  nbf?: number;
  exp: number;
  version?: number;
  payee_ids: string[];
  max_amount_minor: number;
  budget_minor?: number;
  max_transactions?: number;
  window_seconds?: number;
  currency?: string;
};

export type Mandate = {
  id: string;
  revoked: number;
  claims: MandateClaims;
};

export type Snapshot = {
  version: number;
  session_id: string;
  principal_id: string;
  mode: SessionMode;
  setup: SessionSetup;
  balance_minor: number;
  created_at_ms?: number;
  active_intent_id?: string | null;
  data_provenance?:
    | "observed_local_interactions"
    | "synthetic_demo_setup_and_local_interactions";
  payees: Payee[];
  mandates: Mandate[];
  events: BankEvent[];
  payments: Payment[];
};
