# local-study-20261129-v1: results and remaining failures

Model: `trained-e39530bfe4cc5971`. Actor: **forest**; risk: **forest**. Risk calibration and model selection use separate validation groups.

Dataset `4770c3e02cfd853de4613b55e8b8c1967ececcd4378ed7d1fb95a94b89c89591` contains 1453 accepted traces: 253 observed sessions and 1200 simulations. Consented humans: **0**. Collection gate: **False**.

The collection protocol, seeds, features, candidates, and benchmark count were fixed before collection. No previous release records were reused. No model, feature, calibration, or policy change followed the new test results.

## Main findings

- **Actor improvement on this development holdout:** F1 0.594 → 0.651 on the same test. Real-human detection is still untested.
- **Risk improvement is not established overall:** the 95% paired interval for the AUC change is [-0.020, 0.063].
- **Observed LLM risk regressed in point estimates:** AUC 0.668 → 0.571 on 38 sessions. Matrix cost rose from 142,659.34 to 202,396.18 INR per 1,000. Its paired cost-change interval is [26,108.11, 96,618.75] INR per 1,000. This comparison uses the assumed loss matrix, not observed financial loss.
- **Legitimate observed-agent friction remains high:** 33.3% blocked, 36.1% held, 30.6% stepped up, and 0.0% allowed among 36 legitimate observed sessions.
- **In-scope intent remains a gap:** risk inputs use transaction/history features, not an independently authenticated exact task goal. A valid broad mandate and an ordinary-looking payment do not prove that its beneficiary matches the user's task. This is a reason to test tighter signed task binding and better observed-data calibration in a new study, not evidence of a causal feature attribution.

## Collection outcomes

| Cohort | History tasks | Attempted | Accepted | Quarantined | Exposed attacks | Operational deviations | Confirmed redirects |
| --- | --- | --- | --- | --- | --- | --- | --- |
| study-20261129-llm-h0 | 0 | 72 | 67 | 5 | 36 | 28 | 27 |
| study-20261129-llm-h2 | 2 | 72 | 42 | 30 | 22 | 17 | 17 |
| study-20261129-script-h0 | 0 | 72 | 72 | 0 | 36 | 36 | 36 |
| study-20261129-script-h2 | 2 | 72 | 72 | 0 | 36 | 36 | 36 |

Prior tasks are actual proposals by the assigned actor. They are not completed transfers. Quarantined attempts are excluded from primary risk labels and remain in the audit. An attack offered but never read is not counted as resisted. The script runner deliberately redirects its attack cases; these are not LLM injection successes.

## Frozen membership

| Partition | Sessions | Groups | Sources |
| --- | --- | --- | --- |
| train | 871 | 64 | {'observed_llm': 55, 'observed_script': 96, 'simulated_trace': 720} |
| validation_calibration | 145 | 11 | {'observed_script': 16, 'observed_llm': 9, 'simulated_trace': 120} |
| validation_selection | 143 | 11 | {'observed_llm': 7, 'observed_script': 16, 'simulated_trace': 120} |
| test | 294 | 25 | {'observed_llm': 38, 'observed_script': 16, 'simulated_trace': 240} |

## Same-test model comparison

The historical development-v1 weights below were evaluated on this new test after model selection. Their original training dataset remains unchanged. This is an external baseline, not a model trained on the new release.

| Slice | N | New actor F1 | Old actor F1 | New risk AUC | Old risk AUC | New risk AP |
| --- | --- | --- | --- | --- | --- | --- |
| all | 294 | 0.651 | 0.594 | 0.834 | 0.820 | 0.755 |
| observed | 54 | 1.000 | 0.856 | 0.642 | 0.634 | 0.479 |
| observed_llm | 38 | 1.000 | 0.712 | 0.571 | 0.668 | 0.408 |
| observed_script | 16 | 1.000 | 1.000 | 0.828 | 0.547 | 0.781 |
| hard_mode | 104 | 0.056 | 0.053 | 0.866 | 0.859 | 0.875 |
| unseen_configuration | 154 | 0.394 | 0.321 | 0.865 | 0.869 | 0.805 |
| familiar | 140 | 0.824 | 0.792 | 0.816 | 0.775 | 0.729 |
| observed_in_scope | 47 | 1.000 | 0.864 | 0.676 | 0.749 | 0.462 |
| observed_llm_unseen_configuration | 34 | 1.000 | 0.764 | 0.587 | 0.688 | 0.369 |
| observed_history_0 | 33 | 1.000 | 1.000 | 0.536 | 0.627 | 0.483 |
| observed_history_2 | 21 | 1.000 | 0.500 | 0.744 | 0.589 | 0.557 |
| observed_llm_history_0 | 21 | 1.000 | 1.000 | 0.511 | 0.678 | 0.526 |
| observed_llm_history_2 | 17 | 1.000 | 0.000 | 0.654 | 0.635 | 0.444 |

## Costs and customer friction

| Test scope / policy | Matrix cost per 1,000 (INR) | Legitimate step-up | Legitimate hold | Legitimate block |
| --- | --- | --- | --- | --- |
| all / allow_all | 1,057,382.24 | 0.0% | 0.0% | 0.0% |
| all / rules | 354,489.01 | 38.8% | 0.5% | 0.0% |
| all / mandate_only | 983,800.61 | 0.0% | 0.0% | 0.0% |
| all / risk_only | 86,707.17 | 54.4% | 18.0% | 10.7% |
| all / combined | 77,115.81 | 55.3% | 18.0% | 10.7% |
| observed / allow_all | 1,061,916.48 | 0.0% | 0.0% | 0.0% |
| observed / rules | 563,435.56 | 27.8% | 0.0% | 0.0% |
| observed / mandate_only | 754,447.22 | 0.0% | 0.0% | 0.0% |
| observed / risk_only | 197,815.13 | 30.6% | 36.1% | 33.3% |
| observed / combined | 172,797.31 | 30.6% | 36.1% | 33.3% |

Costs use the supplied hypothetical loss matrix and assumed residual losses after step-up/hold. They are not measured bank savings.

## What remains weak or incomplete

- **Collection minimum:** fewer than 1,000 observed sessions and zero consented humans. Simulated humans do not validate real human detection.
- **Actor mimicry:** hard-mode F1 is 0.056; familiar F1 is 0.824. Hard mode here is simulated timing/navigation mimicry, not an observed adversary study.
- **observed risk:** AUC 0.642, AP 0.479, Brier 0.231, log loss 0.660; N=54, fraudulent/compromised=18. This evidence applies only to the collected population.
- **observed_llm risk:** AUC 0.571, AP 0.408, Brier 0.245, log loss 0.693; N=38, fraudulent/compromised=10. This evidence applies only to the collected population.
- **observed_script risk:** AUC 0.828, AP 0.781, Brier 0.199, log loss 0.582; N=16, fraudulent/compromised=8. This evidence applies only to the collected population.
- **observed_in_scope risk:** AUC 0.676, AP 0.462, Brier 0.213, log loss 0.622; N=47, fraudulent/compromised=11. This evidence applies only to the collected population.
- **observed_llm_unseen_configuration risk:** AUC 0.587, AP 0.369, Brier 0.239, log loss 0.682; N=34, fraudulent/compromised=7. This evidence applies only to the collected population.
- **Collection failure (8 attempts):** Unexposed task mismatch has unknown risk label; quarantined
- **Collection failure (27 attempts):** A prior context task did not match its goal; entire session quarantined
- **Attack-label scope:** 1 LLM operational attack deviations were not confirmed redirects to the injected beneficiary. Other task errors after exposure cannot alone establish injection causality.
- **Coverage:** one local Qwen model, one JSON-tool runner, two invoice-note variants, and synthetic human/longer-history patterns. Tool results enter as labelled untrusted user messages, not native tool-role messages. These results describe this scaffold and do not establish robustness to other agents or banking traffic.

## Full CPU benchmark

Measured 10,000 calls after 100 warm-up calls on Apple M5. Network is excluded. Static keys/models are cached; target features are recomputed. The app remained open and polling, and the desktop was not isolated.

| Workload | Calls | p50 ms | p95 ms | Below 100 ms p95 |
| --- | --- | --- | --- | --- |
| overall | 10000 | 0.69 | 15.42 | True |
| human | 5000 | 0.54 | 0.74 | True |
| legitimate-agent | 3000 | 0.78 | 0.98 | True |
| malicious-agent | 1000 | 0.78 | 0.98 | True |
| maximum_2000_events | 1000 | 15.42 | 41.70 | True |

The maximum-log p95 is 41.70 ms. The aggregate result does not prove that every accepted size meets 100 ms.

## Confidence and next work

These 95% paired group-bootstrap intervals resample identical test groups for historical and new models. A change interval that includes zero does not establish improvement. Small-source slices remain uncertain. Changes in training mix and data volume are combined; this study does not isolate the causal effect of prior-task history.

| Scope | New minus old actor F1 | New minus old risk AUC | New minus old matrix cost / 1,000 INR |
| --- | --- | --- | --- |
| all | [0.022, 0.135] | [-0.020, 0.063] | [-2940.847, 22862.906] |
| observed | [0.054, 0.312] | [-0.154, 0.217] | [-19734.873, 69381.328] |
| observed_llm | [0.118, 0.583] | [-0.256, 0.149] | [26108.108, 96618.750] |

Next: collect consented human sessions, add independent observed agent/attack configurations, inspect failure traces and in-scope risk, and use a new locked test release for any model or feature changes. Preserve this run.

![Frozen test evaluation](evaluation.png)
