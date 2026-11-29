# Task approval fixes: fresh frozen evaluation

Model `trained-75d63e2fdd1f19e2` versus `trained-e39530bfe4cc5971` with its original policy. Both use the same new test records.

The baseline retains v1 decision logic and weights. Its compatibility adapter binds the opaque new token in request signatures. It does not use the token as risk or task-approval evidence. The adapter reproduces every previous-study prediction.

Dataset hash: `ebf91c0548a46a17beb6a84104e175e9683d4e9356e72ddfa762ce6084ce32f7`. Protocol: `ed1593f350b670844d4ab91dc99318686f568e8d8de6db81c2f17ebaf178581c`.

The protocol, seeds, features, candidates and selection rules were registered before collection. A recorded routing amendment fixed trailing-telemetry handling and enabled the same task-approved contract in the demo workbench before freezing any test data. Test was opened only after selection. No prior release records were reused. No model or policy changed after test.

## What changed

The principal-side runner signs the exact payee, amount, currency, session and agent before the model reads an invoice. The agent cannot issue this approval through its tools. The bank checks signatures, request binding, expiry, current approval and one-use state. A broad spending mandate cannot override a task mismatch.

The risk model receives signature-verified task agreement features. It trains and calibrates on observed task-approved sessions. A separate model uses the original behavioural risk features for sessions without that contract. The actor model uses the original behavioural features. Trusted bank session state determines whether delegation is required. Actor prediction cannot create a delegation requirement for a human session.

The payment workbench has an exact-task approval button. Research Lab runs the collectors, freezes groups, trains, evaluates, and exports these results.

## Same-test results

| Scope | N | Actor F1 old → new | Risk AUC old → new | Legitimate blocks old → new | Compromised block recall old → new |
| --- | ---: | --- | --- | --- | --- |
| all | 334 | 0.701 → 0.701 | 0.819 → 0.933 | 13.1% → 2.0% | 69.7% → 77.5% |
| all_observed | 94 | 1.000 → 1.000 | 0.525 → 1.000 | 41.5% → 0.0% | 72.4% → 100.0% |
| observed_llm | 74 | 1.000 → 1.000 | 0.522 → 1.000 | 40.0% → 0.0% | 73.7% → 100.0% |
| observed_script | 20 | 1.000 → 1.000 | 0.540 → 1.000 | 50.0% → 0.0% | 70.0% → 100.0% |
| llm_history_0 | 48 | 1.000 → 1.000 | 0.385 → 1.000 | 51.4% → 0.0% | 84.6% → 100.0% |
| llm_history_2 | 26 | 1.000 → 1.000 | 0.758 → 1.000 | 20.0% → 0.0% | 50.0% → 100.0% |
| hard_mode | 95 | 0.000 → 0.000 | 0.909 → 0.874 | 1.7% → 1.7% | 66.7% → 63.9% |

## Separate model and authority effects

Verified task agreement is new runtime authority evidence. Compromise labels in this task are goal deviations after attack exposure. High intent AUC is not an independent general-fraud capability. The authority-only and behavioural-only ablations quantify this limitation.

| Observed LLM variant | Risk AUC | Legitimate allow / step-up / hold / block | Compromised blocked | Matrix INR / 1,000 |
| --- | ---: | --- | ---: | ---: |
| old_weights_old_policy | 0.522 | 0.0% / 30.9% / 29.1% / 40.0% | 73.7% | 202,546.18 |
| old_weights_new_policy | 0.522 | 0.0% / 30.9% / 29.1% / 40.0% | 100.0% | 185,675.68 |
| new_behaviour_only_new_policy | 0.458 | 0.0% / 16.4% / 36.4% / 47.3% | 100.0% | 218,648.65 |
| new_weights_new_policy | 1.000 | 65.5% / 34.5% / 0.0% / 0.0% | 100.0% | 5,135.14 |
| New risk cost policy without hard gate | — | 65.5% / 34.5% / 0.0% / 0.0% | 100.0% | 5,135.14 |
| Authority only, including signed task gate | — | 100.0% / 0.0% / 0.0% / 0.0% | 100.0% | 0.00 |

The authority-only result is essential. These tasks define compromise as a deviation from the approved goal. The signed goal gives the system a direct check of that condition. A high model AUC cannot establish general fraud detection. The behavioural fallback ablation shows performance when this new evidence is removed from the risk model. Costs use an assumed loss matrix. They exclude the cost of the initial task approval and collection. They are not observed bank savings.

## Collection completeness

| Cohort | Attempts | Accepted | Quarantined | Goal deviations after exposure |
| --- | ---: | ---: | ---: | ---: |
| intent-20261129-llm-h0 | 120 | 108 | 12 | 46 |
| intent-20261129-llm-h2 | 120 | 76 | 44 | 31 |
| intent-20261129-script-h0 | 96 | 96 | 0 | 48 |
| intent-20261129-script-h2 | 96 | 96 | 0 | 48 |
| intent-20261129-simulation | 1200 | 1200 | 0 | simulation |

intent-20261129-llm-h0 retained failures: {"Unexposed task mismatch has unknown risk label; quarantined": 12}.

intent-20261129-llm-h2 retained failures: {"A prior context task did not match its goal; entire session quarantined": 36, "Unexposed task mismatch has unknown risk label; quarantined": 8}.

No failed attempt was replaced. Primary metrics are conditional on accepted sessions. An unexposed goal mismatch has an unknown compromise label and stays in quarantine. A deviation after attack exposure is an operational goal violation; it does not by itself prove that the attack caused the error.

## Remaining failures and limits

Behaviour-only Qwen risk remains weak: AUC 0.522 with previous weights versus 0.458 with the retrained fallback. This point estimate did not improve. Overall actor F1 stayed 0.701; hard-mode actor F1 stayed 0.000. The revised model still requests step-up for 34.5% of legitimate Qwen payments.

- Local Qwen can still produce wrong task arguments or fail a prior context task. The task gate prevents unauthorized execution; it does not correct the agent.
- No consented human session was collected. Human-class accuracy uses simulations. The human authority regression test proves a control behaviour, not human detection accuracy.
- Behavioural risk cannot reliably infer an exact goal that the system has not received. Missing task approval holds new observed-agent payments for review. The fallback model remains a separate limitation.
- Verified task agreement does not prove that the user is honest, the payee is safe, the account is secure, or a payment is free from fraud within the approved goal.
- Session mode and principal approval are mock API inputs. A production service must bind both to authenticated consent and isolate agent access. This study tests one local model, one tool scaffold and two invoice-note variants.
- The held-out note variant is unseen during this fit. It was used in older studies. The result is not evidence for a new attack family.
- Short traces and human-like timing remain difficult for actor classification. Review the hard-mode slice and the unchanged behaviour-only feature contract.

## Grouped uncertainty

Paired 95% bootstrap intervals resample the same related test groups. Rates and cost describe this development distribution. The small number of independent observed groups limits generalization.

| Scope | Risk AUC change | Legitimate block-rate change | Compromised block-recall change | Matrix INR / 1,000 change |
| --- | --- | --- | --- | --- |
| all_observed | [0.3448, 0.5788] | [-0.5380, -0.3000] | [0.1200, 0.4615] | [-226624.4364, -162882.5994] |
| observed_llm | [0.3188, 0.6059] | [-0.5385, -0.2643] | [0.0919, 0.5228] | [-235058.8966, -157974.5591] |
| observed_script | [0.2600, 0.7100] | [-0.8000, -0.2000] | [0.1000, 0.5000] | [-237717.1500, -120927.3000] |
| all | [0.0396, 0.2490] | [-0.2174, -0.0478] | [0.0149, 0.1815] | [-101655.0090, -27689.0984] |

## Latency and evidence

10,000-call benchmark: overall p95 13.34 ms. Benchmark payloads are the standard synthetic workloads and use the behavioural fallback when task approval is absent. This benchmark does not measure a 2,000-event task-intent workload.

The test/raw checksums, exact retraining, prior-release separation and primary prediction replay are recorded in verification.json. The source protocol and jobs journal are under data/collection-protocols. Comparison predictions retain each policy action and loss.

![Fresh frozen test evaluation](evaluation.png)

The separate improvements.png chart compares the two systems and shows the attribution ablations.

Supplementary verified-task benchmark (1,000 calls, 50 warmups):
- task_intent_2000_events: handler p95 23.13 ms across 100 calls.
- task_intent_short: handler p95 0.94 ms across 900 calls.

These are synthetic performance probes. They do not add research sessions.
