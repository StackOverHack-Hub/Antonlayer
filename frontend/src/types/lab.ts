export type Job = {
  id: string;
  name: string;
  kind: string;
  status: string;
  stage: string;
  message?: string;
  error?: string;
  created_at_ms: number;
  finished_at_ms?: number;
  log?: string;
  next_offset?: number;
  result?: unknown;
  parameters: Record<string, unknown>;
};
export type Collection = {
  name: string;
  sessions: number;
  provenance: Record<string, number>;
  actors: Record<string, number>;
  outcomes: Record<string, number>;
  quarantined: number;
  issues: string[];
  locked: boolean;
};
export type Release = {
  name: string;
  dataset_hash: string;
  counts: Record<string, number>;
  provenance_counts: Record<string, number>;
  observed_primary_sessions: number;
  observed_human_sessions: number;
  competition_data_gate_passed: boolean;
  data_scope: string;
  heldout_config?: string;
};
export type Policy = {
  cost_per_1000_inr: number;
  legitimate_action_rates: Record<string, number | null>;
  compromise_action_rates?: Record<string, number | null>;
  legitimate_action_counts?: Record<string, number>;
  compromise_action_counts?: Record<string, number>;
};
export type Slice = {
  status: string;
  sessions: number;
  groups?: number;
  fraud_sessions?: number;
  legitimate_sessions?: number;
  actor_macro_f1?: number;
  actor_behaviour_macro_f1?: number;
  human_proxy_automation_false_positive_rate?: number | null;
  agent_automation_recall?: number | null;
  mean_risk_probability?: number;
  risk_tp?: number;
  risk_fn?: number;
  risk_fp?: number;
  risk_tn?: number;
  risk_recall_at_half?: number | null;
  actor_brier?: number;
  false_confident_human_assertions?: number;
  common_rule_unresolved_rate?: number;
  verified_actor_evidence_rate?: number;
  actor_recall?: Record<string, number | null>;
  actor_confusion_matrix?: number[][];
  risk_roc_auc?: number | null;
  risk_pr_auc_average_precision?: number | null;
  risk_brier?: number;
  risk_log_loss?: number;
  reason_coverage?: number;
  policies?: Record<string, Policy>;
  metadata_actor_macro_f1?: number;
  rule_actor_macro_f1?: number;
  reliability_bins?: {
    lower: number;
    upper: number;
    count: number;
    mean_prediction: number | null;
    observed_rate: number | null;
  }[];
};
export type Latency = {
  overall: { p50_ms: number; p95_ms: number; calls: number };
  by_workload: Record<
    string,
    { p50_ms: number; p95_ms: number; calls: number }
  >;
  concurrency_4?: { p95_ms: number };
  hardware: { cpu?: string; architecture: string };
  p95_below_100ms: boolean;
};
export type Run = {
  name: string;
  model_version: string;
  dataset: Release;
  summary: Slice;
  latency: Latency | null;
};
export type ModelRun = {
  name: string;
  model_version: string;
  data_scope: string;
  dataset_hash: string;
  actor: string;
  risk: string;
};
export type Overview = {
  collections: Collection[];
  releases: Release[];
  runs: Run[];
  models: ModelRun[];
  jobs: Job[];
  active_model: string;
};
export type Task = {
  session_id: string;
  collection: string;
  participant: string;
  task_index: number;
  goal: { goal_payee: string; goal_amount_minor: number };
  status: string;
  interactions: number;
  open_url: string | null;
};
export type Prediction = {
  sample_id: string;
  provenance: string;
  actor_true: string;
  actor_predicted: string;
  fraud_true: boolean;
  risk_probability: number;
  risk_diagnostic_only?: boolean;
  amount_minor: number;
  actions: Record<string, string>;
};
export type RunDetail = {
  name: string;
  metrics: {
    dataset: Release;
    model_version: string;
    actor_evidence_constraint?: string;
    slices: Record<string, Slice>;
    bootstrap: { intervals_95: Record<string, number[]> };
  };
  latency?: Latency;
  files: string[];
  selection?: unknown;
  behaviour_study?: {
    study_type?: string;
    development_roles_reused?: string[];
    behaviour_risk_frozen?: boolean;
    baseline_version: string;
    model_version: string;
    paired_model_intervals?: Record<
      string,
      {
        intervals_95: Record<string, [number, number]>;
      }
    >;
    comparison: Record<
      string,
      {
        baseline_behaviour: Slice;
        new_behaviour: Slice;
        component_behaviour?: Slice;
        reference_erased?: Slice;
        reference_poisoned?: Slice;
        reference_rule?: Slice;
        poisoned_full?: Slice;
        new_full: Slice;
        same_data_legacy_features: Slice;
        previous_iteration_behaviour?: Slice;
        new_review?: Slice;
        new_argmax?: Slice;
        shadow_risk_candidate?: Slice;
        baseline_review?: Slice;
        baseline_full?: Slice;
        new_old_policy_review?: Slice;
        timing_equalized?: Slice;
      }
    >;
    paired_tool_test?: {
      matched_scenarios: number;
      numeric_accepted: number;
      reference_accepted: number;
    };
  };
  study?: {
    baseline_version: string;
    model_version: string;
    comparison: Record<
      string,
      {
        old_weights_old_policy: Slice;
        new_weights_new_policy: Slice;
      }
    >;
  };
};

export type ReliabilityBin = {
  lower: number;
  upper: number;
  count: number;
  mean_prediction: number | null;
  observed_rate: number | null;
};

export type LatencyEntry = {
  p50_ms: number;
  p95_ms: number;
  calls: number;
};

export type CollectionDetail = {
  name: string;
  total: number;
  samples: {
    sample_id: string;
    metadata: Record<string, unknown>;
    labels: Record<string, unknown>;
    error?: string;
  }[];
  quarantine: { index: number; error: string; session_id?: string }[];
  next_offset: number;
};

export type LocalModelsResponse = {
  available: boolean;
  models: { name: string; size_bytes: number }[];
  error?: string;
};
