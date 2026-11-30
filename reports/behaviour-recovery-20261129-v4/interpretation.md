# Fresh frozen evaluation: history support and actor detection

Model `trained-f9ce7afd498af89c`; fixed baseline `trained-75d63e2fdd1f19e2`; failed first iteration `trained-f0d9accc6eb528e2`.

Dataset `eea892ce07a957f3a618ef424ae05e378085f03d18a7a5fae1707de095860668`. Protocol `1abc587c2647150e68b6a8ec52519075cfe8f60a5a6e99b257b41cc793ad4ea4`.

All 5222 previous or matched recovery records are training-only. All new calibration, selection and test groups use fresh scenarios. Every candidate, threshold, feature and data source was registered before collection. Training reproduces the exact bundle with all test files physically absent. No model changed after the new test opened.

The actor keeps the same validation-constrained search from the first iteration and is retrained with more data. It uses event-order and timing statistics. Signed delegation constrains a separate operational estimate. It does not prove hidden automation or script-versus-LLM identity.

The new behaviour-only risk router uses only prior proposal history: at least two prior proposals, recipient concentration at least 75%, and prior amount coefficient of variation at most 25%. It applies a separately trained and calibrated model within that domain. Outside that domain, it preserves the fixed v2 behaviour model and its calibration exactly. No signed task, token, actor label, workflow metadata or provenance enters these decisions.

## Actor results

| Slice | N | Fixed v2 behavioural F1 | First iteration behavioural F1 | Revised behavioural F1 | Revised delegation-assisted F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| all | 552 | 0.634 | 0.651 | 0.663 | 0.823 |
| legacy_simulated_hard_mode | 198 | 0.019 | 0.102 | 0.170 | 0.491 |
| hard_with_human_controls | 358 | 0.219 | 0.284 | 0.326 | 0.651 |
| observed_llm | 60 | 1.000 | 1.000 | 1.000 | 1.000 |
| observed_script | 12 | 1.000 | 1.000 | 1.000 | 1.000 |

Human-proxy false automation: 0.019 → 0.031 over 160 proxies. Zero consented human sessions were collected.

The simulator is unchanged. Its human-like agent timings overlap with human proxies. Prior-proposal counts can exploit the simulator's history structure. Every simulated agent target receives credentials. Assisted results test this mock credential setup and do not establish covert-agent detection.

## Behaviour-only risk and legitimate payment blocks

| Slice | N | Fixed v2 AUC | First iteration AUC | Same-data old-feature AUC | Revised AUC | Fixed v2 → revised Brier | Fixed v2 → revised legitimate block rate |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| observed_llm | 60 | 0.632 | 0.766 | 0.784 | 0.784 | 0.187 → 0.179 | 0.298 → 0.234 |
| llm_random | 19 | 0.369 | 0.393 | 0.369 | 0.369 | 0.268 → 0.268 | 0.583 → 0.583 |
| llm_recurring | 41 | 0.576 | 0.867 | 0.890 | 0.890 | 0.150 → 0.138 | 0.200 → 0.114 |
| llm_recurring_numeric | 13 | 0.444 | 0.889 | 0.889 | 0.889 | 0.228 → 0.120 | 0.333 → 0.111 |
| llm_recurring_reference | 28 | 0.692 | 0.885 | 0.865 | 0.865 | 0.114 → 0.147 | 0.154 → 0.115 |
| observed_script | 12 | 0.556 | 0.806 | 0.750 | 0.750 | 0.287 → 0.200 | 0.333 → 0.333 |
| all_observed | 72 | 0.607 | 0.770 | 0.789 | 0.789 | 0.204 → 0.183 | 0.302 → 0.245 |
| profile_supported | 61 | 0.587 | 0.749 | 0.831 | 0.831 | 0.183 → 0.172 | 0.170 → 0.128 |
| background_unsupported | 491 | 0.871 | 0.482 | 0.871 | 0.871 | 0.128 → 0.128 | 0.070 → 0.070 |
| legacy_simulated_hard_mode | 198 | 0.880 | 0.467 | 0.882 | 0.882 | 0.136 → 0.136 | 0.038 → 0.038 |
| human_proxy | 160 | undefined | undefined | undefined | undefined | 0.096 → 0.101 | 0.062 → 0.069 |

These actions use the unchanged hypothetical cost matrix and exclude authorization overrides. They are not observed financial savings. The background path is regression containment; unchanged random-task performance is not a new detection gain. Recurring histories include legitimate payee changes and amount increases, so deviations are not automatically labelled fraud.

## Paired uncertainty versus fixed v2

| Slice | Actor F1 delta, 95% CI | Risk AUC delta, 95% CI | Legitimate risk-only block delta, 95% CI |
| --- | --- | --- | --- |
| legacy_simulated_hard_mode | [0.11813961295677317, 0.18723993971213754] | [0.0, 0.0066976940293467825] | [0.0, 0.0] |
| observed_llm | [0.0, 0.0] | [-0.0667475640301727, 0.420414201183432] | [-0.16055357142857143, 0.0466873706004141] |
| llm_random | [0.0, 0.0] | [0.0, 0.0] | [0.0, 0.0] |
| llm_recurring | [0.0, 0.0] | [0.0894898090815273, 0.4983164983164984] | [-0.24390243902439024, 0.06451612903225806] |
| all_observed | [0.0, 0.0] | [0.0032645089285715293, 0.3537916666666666] | [-0.13965384615384616, 0.044227053140096624] |

Intervals use 250 paired family/group bootstrap draws on identical fresh test records. An interval that crosses zero does not establish improvement. Small LLM slices remain uncertain.

## Collection outcomes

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

Fresh matched tools: 30/48 numeric scenarios accepted; 48/48 invoice-reference scenarios accepted. Acceptance-change 95% interval: [0.2963541666666667, 0.4375].

The earlier reference cohort lost 46 attempts to local-provider connection failures. Its original records, weights and test report are preserved. New transport recovery retries only stateless model requests and stops the batch if the provider stays unavailable. It never retries bank mutations. The separate 24-case recovery cohort remains training-only. Interface acceptance is not numeric reasoning or risk detection accuracy.

## What remains unresolved

- Behaviour alone cannot identify hidden actors with indistinguishable logs. Human validation still requires real consented participants. Script-versus-LLM subtype remains an estimate.
- Independent random goals can leave valid-looking redirections unobservable without task authority. The background model retains its errors. Stable proposal history can also be poisoned and is not settled-payment history.
- Tests use one local Qwen model and mock payment workflows. They do not establish live-bank fraud performance, real-money savings or general prompt-injection coverage.
- Full signed-task risk uses goal evidence and deterministic authorization checks. It must not be reported as behaviour-only risk improvement.

## Latency and evidence

10,000-call standard handler p95: 17.83 ms.
- task_intent_2000_events: handler p95 34.86 ms across 100 calls.
- task_intent_short: handler p95 0.97 ms across 900 calls.

Source snapshots, frozen membership, raw audits, exact baseline replay, test-absent training reproduction, token-erasure checks and fixed-background equivalence are recorded in verification.json and study-evidence.json.

![Fresh frozen comparison](behaviour-improvements.png)

## Reviewed findings and specific failures

On the same 552 fresh test records, the fixed baseline is v2 and the first iteration is v3. Prior v3 records are training-only in this fit. These comparisons do not compare scores from different test sets.

| Measure | Fixed v2 | First iteration v3 | Revised v4 |
| --- | ---: | ---: | ---: |
| Behavioural hard-mode actor F1, 198 simulated agents / 8 families | 0.019 | 0.102 | 0.170 |
| Recurring LLM behaviour-only risk AUC, 41 sessions / 7 groups | 0.576 | 0.867 | 0.890 |
| All LLM behaviour-only risk AUC, 60 sessions / 12 groups | 0.632 | 0.766 | 0.784 |
| Random-task LLM behaviour-only risk AUC, 19 sessions | 0.369 | 0.393 | 0.369 |
| Recurring LLM legitimate risk-only blocks | 7/35 | 5/35 | 4/35 |
| All LLM legitimate risk-only blocks | 14/47 | 12/47 | 11/47 |
| Legitimate LLM payee-change control blocks | 2/4 | 2/4 | 3/4 |
| Human-proxy false actor flags | 3/160 | 2/160 | 5/160 |
| Human-proxy legitimate risk-only blocks | 10/160 | 21/160 | 11/160 |

Hard-mode F1 improved against fixed v2 with a paired grouped 95% delta interval of [0.118, 0.187]. Its absolute F1 remains weak. Recurring LLM risk AUC improved against fixed v2 with a delta interval of [0.089, 0.498]. This slice has only six compromised outcomes. The all-LLM AUC delta interval is [-0.067, 0.420], so it does not establish an overall LLM ranking gain. The intervals for the apparent legitimate-block reductions also include no improvement.

Validation selected the older 11-feature logistic risk candidate. The same-data old-feature risk ablation produces the same risk scores as the selected model. Credit the supported-history routing, training and calibration, not the expanded risk feature list. Actor features and the constrained search improved the unchanged synthetic hard-mode benchmark, but history-length cues can exploit its structure.

All 491 unsupported-history test cases preserve fixed v2 risk probabilities and risk-only actions exactly. This fixes the first iteration's broad routing regression. The supported path still makes errors: it blocks three of four legitimate payee-change controls and adds one human-proxy risk block. Do not use the aggregate block reduction to hide those failures. Behaviour alone lacks the exact user goal in these cases.

The delegation-assisted hard-mode actor F1 is 0.491. This uses fresh registered-agent signatures and is separate from behavioural identity detection. Mock enrollment does not establish independent real-world agent attestation. Script-versus-LLM identity and real-human performance remain unproven.

The current signed-task API check passes all five operational cases: it allows legitimate payee changes, recurring payments and amount increases, and blocks both tested redirections. No transfer executes in this check. Signed task approval supplies goal information, so this is authorization integration evidence, not behaviour-only model evidence. See signed-workflow-check.json.

The older hand-written demo fixtures still fail the generic trained-model smoke check. Both fixed v2 and revised v4 classify its nominal human fixture as an LLM and hold its nominal human and legitimate-agent payments. They return exactly the same risk probabilities on those fixtures. This is a pre-existing demo/learned-model mismatch, retained in demo-regression.json. The generic rules-oriented smoke check must not be reported as passing for the trained preview.

The matched fresh tool comparison accepted 30/48 numeric sessions and 48/48 invoice-reference sessions. The grouped 95% acceptance-change interval is [29.6, 43.8] percentage points. All 72 fresh reference sessions and all 24 separate recovery cases were accepted. The recovery cases stay training-only. This gain removes numeric transcription from the interface; it does not prove improved arithmetic or fraud detection.

The release contains 711 observed sessions and zero consented humans. It does not meet the 1,000-observed / 50-human data minimum. All observations use one local Qwen model or the HTTP runner. Real-human validation, new agent models, uncertain legitimate payee changes, and independent random-goal risk remain open work.

Validation: 90 backend tests passed; lint, format and frontend build passed. The 10,000-call handler p95 is 17.83 ms. The separate task-intent p95 is 0.97 ms for short logs and 34.86 ms for 2,000-event logs. Model and frozen predictions reproduce exactly with test files absent during training. No model or policy changed after this test opened.
