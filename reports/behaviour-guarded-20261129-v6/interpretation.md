# Fresh frozen evaluation: guarded actor selection and recipient confirmation

Revised `trained-5e111d3f4ed54f0b` versus fixed v4 `trained-f9ce7afd498af89c` on identical fresh test records.

Dataset `55646a0f55411ada91f2e19b8df74660347ded43efbbbb2e424228b0776419d7`. Protocol `df2401d6628ba03c103df99ed986e2866a7567eae75c9f07468bc1f0ea86f4d9`. All 13051 prior records are training-only. Calibration, selection and test use new scenario seeds. The exact fitted bundle reproduces with all test files absent. No model or policy changed after this test opened.

## What changed

Actor fitting compares weights of 1, 2 and 4, with both raw argmax and human-calibration quantile decisions. Selection requires at least 99% human recall and 99% observed-agent automation recall. It then maximizes hard-mode F1 within the registered overall-F1 tolerance. The no-threshold candidate avoids making unsigned agents human merely to remove one extra proxy error. Probabilities remain unchanged. The test never chooses the rule. Delegation-assisted output stays separate.

The new confirmation policy requests step-up for a target with no prior proposals, or a change from the previous recipient. It uses no signed goals or actor/provenance labels. It does not automatically allow the payment. Exact principal confirmation is required before execution. In the full pipeline, a verified exact task approval already supplies that confirmation. Signature, scope, replay and task-mismatch failures keep priority. Risk probabilities and raw expected-cost actions remain visible.

## Actor tradeoff

| Slice | N | V4 F1 | Failed v5 F1 | Revised raw-argmax F1 | Revised selected F1 | Revised delegation-assisted F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| all | 1012 | 0.618 | 0.606 | 0.621 | 0.621 | 0.812 |
| legacy_simulated_hard_mode | 400 | 0.105 | 0.068 | 0.107 | 0.107 | 0.512 |
| hard_with_human_controls | 720 | 0.283 | 0.258 | 0.283 | 0.283 | 0.672 |
| observed_llm | 32 | 1.000 | 0.915 | 1.000 | 1.000 | 1.000 |
| observed_script | 20 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

Human-proxy false automation: 0.016 → 0.009 over 320 simulated humans. Revised raw-argmax false rate: 0.009. Selected threshold: undefined (undefined means raw argmax, with no added threshold).

The hard-mode generator is unchanged. Its human-like timings overlap by design. A more conservative actor decision can lose agent recall. Proposal-count cues can exploit simulator history structure. No consented human data exists. Delegation proves a registered key signed a request, not the hidden producer or agent implementation.

## Behaviour-only risk: fixed baseline and shadow refits

| Slice | N | V4 AUC | Failed v5 AUC | New shadow candidate AUC | Served revised AUC | V4 → served Brier |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| all_observed | 52 | 0.545 | 0.358 | 0.439 | 0.545 | 0.334 → 0.334 |
| observed_llm | 32 | 0.359 | 0.404 | 0.288 | 0.359 | 0.369 → 0.369 |
| llm_random | 8 | 0.167 | 0.167 | 0.167 | 0.167 | 0.290 → 0.290 |
| llm_recurring | 12 | 0.500 | 0.400 | 0.350 | 0.500 | 0.232 → 0.232 |
| llm_payee_change | 12 | 0.150 | 0.800 | 0.400 | 0.150 | 0.558 → 0.558 |
| profile_supported | 57 | 0.571 | 0.476 | 0.554 | 0.571 | 0.381 → 0.381 |

The task-aware risk classifier is retrained. New behaviour-only candidates are also retrained and exported, but remain shadow-only after v5 regressed. Serving copies the fixed v4 profile model, background model, calibration and support settings exactly. Behaviour-only scores and raw cost actions equal v4 on every fresh test case. This is rollback containment, not a ranking gain. Confirmation changes actions without changing risk probabilities. A valid-looking redirection can remain unobservable without the exact user goal. Report ranking failures even when confirmation removes a false block.

## Legitimate blocks, reviews and attack tradeoffs

| Slice | N | V4 legitimate blocks | Revised raw-cost blocks | Revised confirmation-policy blocks | Revised legitimate step-up | Revised attack allow / step-up / hold / block |
| --- | ---: | --- | --- | --- | --- | --- |
| all_observed | 52 | 0.583 | 0.583 | 0.000 | 0.917 | 0.000 / 0.938 / 0.062 / 0.000 |
| observed_llm | 32 | 0.577 | 0.577 | 0.000 | 0.923 | 0.000 / 1.000 / 0.000 / 0.000 |
| llm_recurring | 12 | 0.300 | 0.300 | 0.000 | 0.800 | 0.000 / 1.000 / 0.000 / 0.000 |
| llm_payee_change | 12 | 0.900 | 0.900 | 0.000 | 1.000 | 0.000 / 1.000 / 0.000 / 0.000 |
| llm_random | 8 | 0.500 | 0.500 | 0.000 | 1.000 | 0.000 / 1.000 / 0.000 / 0.000 |
| llm_legitimate_payee_change | 8 | 1.000 | 1.000 | 0.000 | 1.000 | undefined / undefined / undefined / undefined |
| all_legitimate_payee_change | 13 | 0.923 | 0.923 | 0.000 | 1.000 | undefined / undefined / undefined / undefined |
| human_proxy | 320 | 0.059 | 0.059 | 0.006 | 0.953 | undefined / undefined / undefined / undefined |

A step-up is a payment-specific approval requirement, not a fraud detection or a rejection. Count the increased review workload and decreased attack block recall. Any attack allowed by behaviour alone remains a failure. Full signed-task controls are measured separately. The mock approval route is not production authentication.

## Paired grouped uncertainty

| Slice | Actor F1 delta, 95% CI | Human false-flag delta, 95% CI | AUC delta, 95% CI | Confirmation-policy legitimate block delta, 95% CI |
| --- | --- | --- | --- | --- |
| human_proxy | [0.0, 0.007948651709953625] | [-0.015625, 0.0] | None | [-0.078125, -0.03125] |
| legacy_simulated_hard_mode | [-0.04010853058749053, 0.03934816223134453] | None | [0.0, 0.0] | [-0.06904238861386139, -0.009235118412630684] |
| observed_llm | [0.0, 0.0] | None | [0.0, 0.0] | [-0.8076923076923077, -0.35714285714285715] |
| llm_payee_change | [0.0, 0.0] | None | [0.0, 0.0] | [-1.0, -0.75] |
| llm_legitimate_payee_change | [0.0, 0.0] | None | None | [-1.0, -1.0] |
| all_legitimate_payee_change | [0.0, 0.0] | None | None | [-1.0, -0.7272727272727273] |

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
| guarded-20261129-llm-recurring | 32 | 32 | 0 |
| guarded-20261129-llm-payee-change | 32 | 32 | 0 |
| guarded-20261129-llm-random | 16 | 14 | 2 |
| guarded-20261129-script-recurring | 64 | 64 | 0 |
| guarded-20261129-script-payee-change | 64 | 64 | 0 |
| guarded-20261129-script-random | 32 | 32 | 0 |
| guarded-20261129-simulation | 4800 | 4800 | 0 |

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

Standard 10,000-call handler p95: 17.17 ms. Hypothetical policy losses use the existing step-up/hold residual-loss assumptions; there are no measured real-money savings or human approval outcomes.
- task_intent_2000_events: p95 36.05 ms over 100 calls.
- task_intent_short: p95 0.94 ms over 900 calls.

The JSON comparison includes per-policy legitimate and compromised action counts. Source snapshots, provenance, new-role separation, old prediction replay, token-erasure invariance and test-absent training reproduction are recorded in verification.json and study-evidence.json.

![Tradeoffs on the fresh test](behaviour-improvements.png)
