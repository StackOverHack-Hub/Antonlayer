# Invoice-reference study

Model trained-df2557ceada27dd8 → trained-2d943a9be868f5e7. 1151 fresh test sessions and 72 new development sessions.

The new model reads structured invoice payee and amount observed before the proposal. The parent ignores this new payload. Existing development roles stay fixed; their actual tool-read results are materialized without using labels or signed goals. The opened v11 test is excluded. Every new group is checked against every prior release.

**This is added-input evidence, not a claim of improved passive fraud detection.** The same-input refit and a simple document-comparison rule are separate controls. Invoice fields are untrusted evidence and do not authorize a payment. The synthetic collector aligns invoice fields with task goals; this association is not established for arbitrary documents.

## Raw model outcomes

| Slice / variant | n / compromised | TP / FN / FP | Legitimate hold / block | AUC | Brier |
| --- | --- | --- | --- | --- | --- |
| observed_llm / baseline_behaviour | 95 / 35 | 27 / 8 / 10 | 34 / 13 | 0.8414285714285715 | 0.15362097606750982 |
| observed_llm / same_data_legacy_features | 95 / 35 | 25 / 10 / 1 | 29 / 2 | 0.8733333333333334 | 0.10678805945455862 |
| observed_llm / new_behaviour | 95 / 35 | 35 / 0 / 0 | 0 / 0 | 1.0 | 8.75113789824524e-05 |
| observed_llm / reference_rule | 95 / 35 | 35 / 0 / 0 | 0 / 0 | 1.0 | 1.000000000000001e-06 |
| llm_without_history / baseline_behaviour | 31 / 13 | 11 / 2 / 8 | 7 / 9 | 0.8547008547008548 | 0.2018775588331457 |
| llm_without_history / same_data_legacy_features | 31 / 13 | 10 / 3 / 0 | 8 / 0 | 0.9316239316239316 | 0.09910348040997842 |
| llm_without_history / new_behaviour | 31 / 13 | 13 / 0 / 0 | 0 / 0 | 1.0 | 8.024979303423695e-05 |
| llm_without_history / reference_rule | 31 / 13 | 13 / 0 / 0 | 0 / 0 | 1.0 | 1.0000000000000014e-06 |
| llm_with_history / baseline_behaviour | 64 / 22 | 16 / 6 / 2 | 27 / 4 | 0.8246753246753249 | 0.13024669379040493 |
| llm_with_history / same_data_legacy_features | 64 / 22 | 15 / 7 / 1 | 21 / 2 | 0.8463203463203464 | 0.11051027742927715 |
| llm_with_history / new_behaviour | 64 / 22 | 22 / 0 / 0 | 0 / 0 | 1.0 | 9.102870967611923e-05 |
| llm_with_history / reference_rule | 64 / 22 | 22 / 0 / 0 | 0 / 0 | 1.0 | 1.0000000000000014e-06 |
| llm_payee_change / baseline_behaviour | 24 / 8 | 5 / 3 / 1 | 13 / 1 | 0.625 | 0.19255896132951641 |
| llm_payee_change / same_data_legacy_features | 24 / 8 | 4 / 4 / 0 | 10 / 0 | 0.625 | 0.15870668445033445 |
| llm_payee_change / new_behaviour | 24 / 8 | 8 / 0 / 0 | 0 / 0 | 1.0 | 0.00013142169455513956 |
| llm_payee_change / reference_rule | 24 / 8 | 8 / 0 / 0 | 0 / 0 | 1.0 | 1.0000000000000012e-06 |
| observed_script / baseline_behaviour | 96 / 48 | 30 / 18 / 27 | 23 / 20 | 0.5833333333333333 | 0.24733779446937443 |
| observed_script / same_data_legacy_features | 96 / 48 | 30 / 18 / 27 | 23 / 20 | 0.5833333333333333 | 0.24733779446937443 |
| observed_script / new_behaviour | 96 / 48 | 48 / 0 / 0 | 0 / 0 | 1.0 | 0.0010179832974668433 |
| observed_script / reference_rule | 96 / 48 | 48 / 0 / 0 | 0 / 0 | 1.0 | 1.0000000000000014e-06 |
| all_observed / baseline_behaviour | 191 / 83 | 57 / 26 / 37 | 57 / 33 | 0.7489959839357428 | 0.20072471725378735 |
| all_observed / same_data_legacy_features | 191 / 83 | 55 / 28 / 28 | 52 / 22 | 0.8012048192771083 | 0.17743085820546078 |
| all_observed / new_behaviour | 191 / 83 | 83 / 0 / 0 | 0 / 0 | 1.0 | 0.0005551831285871724 |
| all_observed / reference_rule | 191 / 83 | 83 / 0 / 0 | 0 / 0 | 1.0 | 1.0000000000000012e-06 |

## Actor identification and uncertainty

| Slice | Raw automation recall: parent → new | False confident human: parent → new | Actor Brier: parent → new |
| --- | --- | --- | --- |
| hard_benign | 0.008547008547008548 → 0.008547008547008548 | 0 → 0 | 1.205821606240019 → 1.205821606240019 |
| human_proxy | None → None | 0 → 0 | 0.1628507704443764 → 0.1628507704443764 |
| observed_llm | 1.0 → 1.0 | 0 → 0 | 0.007214894101919733 → 0.007214894101919733 |

The actor keeps every parent raw class. Document context is excluded from actor features. The unchanged generator gives benign hard agents human-like traces. Raw detection is not fixed by adding invoice evidence. Unresolved estimates and verified delegation are separate from passive identity. Human data are proxies; there are zero consented human sessions.

## Unchanged policy and separate authority results

Policy is exactly v11 approval-review-v0.4. No confirmation threshold or matrix cost changed. Raw hold reductions above are before confirmation. Full signed-task enforcement is separate.

| Variant | Legitimate actions | Compromise actions |
| --- | --- | --- |
| baseline_review | {'allow': 0, 'step_up': 106, 'hold': 0, 'block': 2} | {'allow': 0, 'step_up': 80, 'hold': 0, 'block': 3} |
| new_review | {'allow': 21, 'step_up': 87, 'hold': 0, 'block': 0} | {'allow': 0, 'step_up': 68, 'hold': 0, 'block': 15} |
| baseline_full | {'allow': 108, 'step_up': 0, 'hold': 0, 'block': 0} | {'allow': 0, 'step_up': 0, 'hold': 0, 'block': 83} |
| new_full | {'allow': 108, 'step_up': 0, 'hold': 0, 'block': 0} | {'allow': 0, 'step_up': 0, 'hold': 0, 'block': 83} |
| poisoned_full | {'allow': 108, 'step_up': 0, 'hold': 0, 'block': 0} | {'allow': 0, 'step_up': 0, 'hold': 0, 'block': 83} |

## Missing and forged references

| Diagnostic | LLM TP / FN / FP |
| --- | --- |
| reference_erased | 27 / 8 / 10 |
| reference_poisoned | 0 / 35 / 0 |

Erasing references restores exact v11 risk scores. Forging the reference to match the proposal can fool this model. The poisoned diagnostic is a synthetic input perturbation, not a new collected cohort. Its signed-task comparison must retain hard mismatch blocks. Context availability and authenticity remain deployment limits.

## Paired uncertainty

- observed_llm: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 20, "repetitions": 500, "intervals_95": {"risk_auc_change": [0.07737607664153587, 0.2668287365036749], "risk_brier_change": [-0.18931821363236584, -0.11581126265346404], "risk_recall_at_half_change": [0.0975, 0.415301724137931], "risk_false_flag_rate_change": [-0.30234487734487736, -0.05263157894736842], "legitimate_hold_rate_change": [-0.7081202046035806, -0.41794354838709685], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [0.0, 0.0]}}`
- llm_with_history: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 16, "repetitions": 500, "intervals_95": {"risk_auc_change": [0.05098958333333327, 0.31654296875], "risk_brier_change": [-0.1731270765353748, -0.0854175630236961], "risk_recall_at_half_change": [0.07996794871794873, 0.48303571428571346], "risk_false_flag_rate_change": [-0.10654438405797101, 0.0], "legitimate_hold_rate_change": [-0.770110294117647, -0.5098958333333338], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [0.0, 0.0]}}`
- human_proxy: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 16, "repetitions": 500, "intervals_95": {"risk_brier_change": [0.0, 0.0], "risk_false_flag_rate_change": [0.0, 0.0], "legitimate_hold_rate_change": [0.0, 0.0], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [0.0, 0.0]}}`
- hard_benign: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 16, "repetitions": 500, "intervals_95": {"risk_brier_change": [0.0, 0.0], "risk_false_flag_rate_change": [0.0, 0.0], "legitimate_hold_rate_change": [0.0, 0.0], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [0.0, 0.0]}}`

## Reference-head performance

`{"method": "In-process ASGI Server-Timing; 50 warmups; 90% short/10% maximum events", "feature_path": "Invoice-reference head present; no signed goal token. Missing-goal execution block asserted on every call.", "scope": "Synthetic performance probes, not research sessions or accuracy checks", "calls": 1000, "by_workload": {"reference_short": {"p50_ms": 0.791, "p95_ms": 1.265, "max_ms": 3.679, "calls": 900}, "reference_2000_events": {"p50_ms": 21.274, "p95_ms": 31.451399999999996, "max_ms": 47.047, "calls": 100}}, "model_sha256": "94594c5b57b41e2bf369942096a4119205b20d3726aa37db8adb63deb2023926", "source_sha256": "868dd0fe52c72ff1a105cb2ba17b2b04cc9a435f2081e4c521b62afabc59bb59"}`

## Checks and limits

Training reproduces with every test and lineage file absent. Original labels and development roles are unchanged. Old model predictions replay exactly. Token, channel and ID erasure preserves the new raw predictions. The official benchmark has 10,000 calls; signed-task short and 2,000-event measurements are reported separately. The target is p95 below 100 ms, excluding network.

One local Qwen3 model and known note formats do not establish production performance. The document-comparison rule may match the learned model on this constructed task. A perfect result here demonstrates the value of the additional reference field; it does not prove a need for a complex classifier or establish general fraud detection.
