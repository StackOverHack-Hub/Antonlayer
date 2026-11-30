# Problem 2 requirement audit

Status: **incomplete**.

| Requirement | Status | Evidence |
| --- | --- | --- |
| observed_session_minimum | pass | {"required": 1000, "actual": 3096} |
| consented_human_minimum | fail | {"required": 50, "actual": 0} |
| human_consent_and_group_references | fail | "Opaque references attest collection; the operator must verify actual identity and written consent." |
| independent_split_groups | pass | {"leaked_group_keys": 0} |
| unseen_observed_configuration_with_controls | pass | {"observed_sessions": 144, "configurations": ["beneficiary-registry-v5"], "both_risk_outcomes": true} |
| model_dataset_and_prediction_identity | pass | {"same_model": true, "same_dataset": true, "test_sessions": 1128, "prediction_rows": 1128} |
| all_three_actor_classes_in_test | pass | ["human", "llm_agent", "scripted_bot"] |
| real_human_actor_evaluation | fail | {"human_test_sessions": 0} |
| prediction_targets_match_frozen_records | pass | {"mismatches": 0, "first_mismatches": []} |
| numeric_trust_score_and_evidence_basis | pass | {"checked_predictions": 1128} |
| ranked_reason_coverage | pass | {"checked_predictions": 1128} |
| metrics_reproduce_from_predictions | pass | {"slices_checked": ["all", "familiar", "unseen_configuration", "hard_mode", "simulated_trace", "observed_script", "observed_llm", "consented_human"], "mismatched_slices": []} |
| paired_group_bootstrap_reproduces | pass | {"groups": 74, "repetitions": 250} |
| behavioural_actor_metrics_separate_from_credentials | pass | {"basis": "behavioural_three_class_prediction"} |
| fraud_ranking_metrics | pass | [0.8800290848320995, 0.8039693054127467] |
| risk_abstentions_disclosed | pass | {"public_estimates": 168, "diagnostic_only": 960} |
| cost_minimum_or_explicit_evidence_override | pass | {"mismatches": 0, "first_mismatches": []} |
| policy_losses_match_supplied_matrix | pass | {"mismatches": 0, "first_mismatches": []} |
| required_cost_baselines_and_friction | pass | ["allow_all", "behaviour_review", "combined", "mandate_only", "risk_only", "rules"] |
| predictions_replay_from_frozen_events | pass | {"checked_predictions": 1128, "mismatches": 0, "first_mismatches": [], "error": null} |
| separate_training_calibration_and_selection | pass | {"calibrated_on": "validation_calibration", "selected_on": "validation_selection"} |
| laptop_cpu_latency | pass | {"p95_ms": 71.78884999999995, "calls": 10000, "hardware": {"architecture": "arm64", "cpu": "Apple M5", "logical_cpus": 10, "platform": "macOS-27.2-arm64-i386-64bit-Mach-O", "python": "3.14.10"}} |

This audit checks recorded evidence. It does not certify consent, identity, legal compliance, or bank transferability.
