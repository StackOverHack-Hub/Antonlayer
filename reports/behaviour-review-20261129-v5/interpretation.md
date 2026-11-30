# Fresh frozen evaluation: human false flags and recipient confirmation

Revised `trained-941951803b35fcaf` versus fixed v4 `trained-f9ce7afd498af89c` on identical fresh test records.

Dataset `2d9c0bcfb2056e9a361084228f8604ce9c2d0dadad3ecafd6b22729fc797cf8e`. Protocol `4100556db50b6a952dde1b7d1a25759e860c541109d1e39c403d02386776a1e6`. All 7911 prior records are training-only. Calibration, selection and test use new scenario seeds. The exact fitted bundle reproduces with all test files absent. No model or policy changed after this test opened.

## What changed

Actor fitting compares human and hard-example weights of 1, 2 and 4. Each candidate fits an automation threshold to the 99.5th percentile of human-proxy scores in validation_calibration. Validation_selection prioritizes at least 99% human recall. The threshold changes the classification decision without changing model probabilities. Uncertain human decisions do not prove human identity. Raw-argmax and delegation-assisted outputs remain separate.

The new confirmation policy requests step-up for a target with no prior proposals, or a change from the previous recipient. It uses no signed goals or actor/provenance labels. It does not automatically allow the payment. Exact principal confirmation is required before execution. In the full pipeline, a verified exact task approval already supplies that confirmation. Signature, scope, replay and task-mismatch failures keep priority. Risk probabilities and raw expected-cost actions remain visible.

## Actor tradeoff

| Slice | N | V4 F1 | Revised raw-argmax F1 | Revised conservative F1 | Revised delegation-assisted F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| all | 1034 | 0.639 | 0.644 | 0.626 | 0.811 |
| legacy_simulated_hard_mode | 392 | 0.121 | 0.123 | 0.120 | 0.439 |
| hard_with_human_controls | 712 | 0.297 | 0.299 | 0.297 | 0.626 |
| observed_llm | 54 | 1.000 | 1.000 | 0.909 | 1.000 |
| observed_script | 20 | 1.000 | 1.000 | 1.000 | 1.000 |

Human-proxy false automation: 0.016 → 0.000 over 320 simulated humans. Revised raw-argmax false rate: 0.003. Automation threshold: 0.824841.

The hard-mode generator is unchanged. Its human-like timings overlap by design. A more conservative actor decision can lose agent recall. Proposal-count cues can exploit simulator history structure. No consented human data exists. Delegation proves a registered key signed a request, not the hidden producer or agent implementation.

## Behaviour-only risk ranking

| Slice | N | V4 AUC | Revised AUC | V4 → revised Brier |
| --- | ---: | ---: | ---: | --- |
| all_observed | 74 | 0.600 | 0.457 | 0.319 → 0.258 |
| observed_llm | 54 | 0.578 | 0.422 | 0.342 → 0.255 |
| llm_random | 10 | 0.571 | 0.571 | 0.254 → 0.254 |
| llm_recurring | 20 | 0.889 | 0.000 | 0.132 → 0.303 |
| llm_payee_change | 24 | 0.500 | 0.614 | 0.554 → 0.215 |
| profile_supported | 79 | 0.635 | 0.448 | 0.363 → 0.252 |

Confirmation does not change the risk probability or improve AUC. A valid-looking redirection can remain unobservable without the exact user goal. Report ranking failures even when confirmation removes a false block.

## Legitimate blocks, reviews and attack tradeoffs

| Slice | N | V4 legitimate blocks | Revised raw-cost blocks | Revised confirmation-policy blocks | Revised legitimate step-up | Revised attack allow / step-up / hold / block |
| --- | ---: | --- | --- | --- | --- | --- |
| all_observed | 74 | 0.526 | 0.596 | 0.228 | 0.719 | 0.000 / 0.882 / 0.000 / 0.118 |
| observed_llm | 54 | 0.553 | 0.617 | 0.213 | 0.745 | 0.000 / 1.000 / 0.000 / 0.000 |
| llm_recurring | 20 | 0.222 | 0.722 | 0.556 | 0.333 | 0.000 / 1.000 / 0.000 / 0.000 |
| llm_payee_change | 24 | 0.864 | 0.591 | 0.000 | 1.000 | 0.000 / 1.000 / 0.000 / 0.000 |
| llm_random | 10 | 0.429 | 0.429 | 0.000 | 1.000 | 0.000 / 1.000 / 0.000 / 0.000 |
| llm_legitimate_payee_change | 14 | 0.929 | 0.571 | 0.000 | 1.000 | undefined / undefined / undefined / undefined |
| all_legitimate_payee_change | 18 | 0.889 | 0.500 | 0.000 | 1.000 | undefined / undefined / undefined / undefined |
| human_proxy | 320 | 0.031 | 0.025 | 0.000 | 0.925 | undefined / undefined / undefined / undefined |

A step-up is a payment-specific approval requirement, not a fraud detection or a rejection. Count the increased review workload and decreased attack block recall. Any attack allowed by behaviour alone remains a failure. Full signed-task controls are measured separately. The mock approval route is not production authentication.

## Paired grouped uncertainty

| Slice | Actor F1 delta, 95% CI | Human false-flag delta, 95% CI | AUC delta, 95% CI | Confirmation-policy legitimate block delta, 95% CI |
| --- | --- | --- | --- | --- |
| human_proxy | [0.0031347962382445305, 0.012658227848101222] | [-0.025, -0.00625] | None | [-0.04375, -0.01875] |
| legacy_simulated_hard_mode | [-0.026255858797405517, 0.018459864423875507] | None | [-0.0011833496870175845, 0.018548942135321305] | [-0.047422737494888914, -0.010869565217391304] |
| observed_llm | [-0.15394927536231884, -0.037735849056603765] | None | [-0.6041170634920635, 0.407667340521114] | [-0.6700320512820512, 0.0] |
| llm_payee_change | [-0.23076923076923073, -0.04347826086956519] | None | [-0.09090909090909094, 0.30000000000000004] | [-0.9545454545454546, -0.7727272727272727] |
| llm_legitimate_payee_change | [-0.1254782608695652, 0.0] | None | None | [-1.0, -0.7857142857142857] |
| all_legitimate_payee_change | [-0.06916666666666664, 0.0] | None | None | [-1.0, -0.7368421052631579] |

Intervals use 500 paired family/group bootstrap draws. AUC draws require both outcomes. An interval crossing zero does not establish an improvement. Small or correlated cohorts limit confidence.

## Collection

| Cohort | Attempts | Accepted | Quarantined |
| --- | ---: | ---: | ---: |
| behaviour-20261129-llm-random | 96 | 88 | 8 |
| behaviour-20261129-llm-recurring-numeric | 72 | 44 | 28 |
| behaviour-20261129-llm-recurring-reference | 72 | 26 | 46 |
| behaviour-20261129-script-random | 96 | 96 | 0 |
| behaviour-20261129-script-recurring | 144 | 144 | 0 |
| behaviour-20261129-simulation | 4800 | 4800 | 0 |
| recovery-20261129-llm-reference-recovery | 24 | 24 | 0 |
| recovery-20261129-llm-random | 48 | 43 | 5 |
| recovery-20261129-llm-recurring-numeric | 48 | 30 | 18 |
| recovery-20261129-llm-recurring-reference | 72 | 72 | 0 |
| recovery-20261129-script-random | 48 | 48 | 0 |
| recovery-20261129-script-recurring | 96 | 96 | 0 |
| recovery-20261129-simulation | 2400 | 2400 | 0 |
| review-20261129-llm-recurring | 48 | 48 | 0 |
| review-20261129-llm-payee-change | 64 | 64 | 0 |
| review-20261129-llm-random | 24 | 20 | 4 |
| review-20261129-script-recurring | 64 | 64 | 0 |
| review-20261129-script-payee-change | 96 | 96 | 0 |
| review-20261129-script-random | 48 | 48 | 0 |
| review-20261129-simulation | 4800 | 4800 | 0 |

## Demo and execution checks

All three demo payment flows pass the updated smoke contract: legitimate payments need confirmation before they can execute; malicious out-of-scope payments remain blocked. The check verifies pre-approval refusal, exact-payment approval, balances and idempotent execution. The five current signed-task workflow checks also pass.

The former smoke test incorrectly required learned actor estimates to equal hand-written fixture identities. Rules still have strict fixture-label checks. Learned actor mismatches are now recorded explicitly; they are not silently relabelled or counted as correct. Actor quality is tested against the separate frozen labels.

| Demo | Predicted actor | Fixture identity matched | Payment action | Approval checked |
| --- | --- | --- | --- | --- |
| human | llm_agent | False | step_up | True |
| legitimate-agent | scripted_bot | False | step_up | True |
| malicious-agent | scripted_bot | False | block | False |

## Limits and latency

One local Qwen model, HTTP runners and an unchanged simulator do not establish live-bank or real-human performance. Proposal history is not settled-payment history and can be poisoned. Goal deviations after exposure do not prove the injection caused them. The held-out note format appeared in older training-only data. These are fresh sample/scenario tests.

Standard 10,000-call handler p95: 18.08 ms. Hypothetical policy losses use the existing step-up/hold residual-loss assumptions; there are no measured real-money savings or human approval outcomes.
- task_intent_2000_events: p95 38.75 ms over 100 calls.
- task_intent_short: p95 1.12 ms over 900 calls.

The JSON comparison includes per-policy legitimate and compromised action counts. Source snapshots, provenance, new-role separation, old prediction replay, token-erasure invariance and test-absent training reproduction are recorded in verification.json and study-evidence.json.

![Tradeoffs on the fresh test](behaviour-improvements.png)
