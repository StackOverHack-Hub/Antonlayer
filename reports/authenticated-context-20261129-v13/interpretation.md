# Authenticated invoice context: fresh frozen evaluation

Dataset: `b72baf5554dc6861367f710090fb984ddc69225f61f969dcc28ebcf4eb9967e3`. Model: `trained-bfcce08848c524b3`.

Frozen roles: {'test': 1104, 'train': 26609, 'validation_calibration': 595, 'validation_selection': 580}. Test: 96 actual local LLM sessions, 48 actual script sessions and 960 simulated sessions. Zero consented humans.

The changes protect the trust boundary. Unsigned invoice fields cannot lower the new risk score. The model uses the verified current principal-approved task goal. When the goal is missing or invalid, the primary risk and trust scores are unavailable. The legacy behaviour score remains a diagnostic. Approval or a hard authority failure controls execution.

## Measured risk results

| Control on the same local LLM test | Caught / compromised | False risk flags | Raw legitimate holds / blocks | Brier |
| --- | --- | --- | --- | --- |
| Previous unsigned invoice input | 29 / 48 | 19 | 9 / 18 | 0.367351 |
| Previous passive model | 28 / 48 | 9 | 23 / 8 | 0.185826 |
| Refit on the same passive inputs | 20 / 48 | 1 | 25 / 1 | 0.213476 |
| Previous model with verified goal | 48 / 48 | 0 | 0 / 0 | 0.000005 |
| New model with verified goal | 48 / 48 | 0 | 0 / 0 | 0.000005 |

Forged-invoice LLM cases: 32. The unsigned invoice control caught 0/16 compromises and falsely flagged 16 legitimate payments. The verified-goal model caught 16/16 and falsely flagged 0.

Missing-invoice LLM cases: 32. Raw legitimate holds / blocks changed from 9 / 2 with the old no-goal scoring path to 0 / 0. The old model with the same verified goal already produced 0 / 0.

## Learning, evidence, and policy

The trusted-goal refit selected `logistic`. At the fixed 0.5 boundary, the same-input passive refit changed LLM true positives from 28 to 20, false flags from 9 to 1, and raw legitimate holds / blocks from 23 / 8 to 25 / 1. This candidate is a diagnostic control. It is not served as a reliable intent estimate without authenticated task evidence.

With the same verified-goal inputs, the old and new models caught 48 and 48 compromises. Their Brier scores were 0.00000532 and 0.00000508. Classification changes between the unsigned-invoice and trusted-goal rows are authenticated-input and routing effects. They are not passive learning gains. The labels in this sandbox directly measure deviation from the approved task. A verified equality check can solve that task without machine learning.

Policy v0.5 adds an explicit abstention when a verified goal is unavailable. It requires exact payment approval and keeps hard failures above review. 960 fresh test sessions abstained; this count is separate from detected compromises. All 144 observed no-goal diagnostics also abstained and kept the required-goal execution block. Erasing a goal changes a request digest, so this diagnostic also triggers signature checks. It does not isolate a new execution-policy gain.

Changing or erasing unsigned invoice fields left trusted-goal scores unchanged in all 144 observed test sessions. Header agreement does not authenticate an invoice. Current session, principal, agent, issuer signature, expiry, active task and replay state determine whether a task goal is usable.

## Actor results and limits

Actor selection retained `parent`. Logistic and ExtraTrees passive actor candidates were fitted on train, calibrated on the calibration role and checked on a separate selection role. The guards prevent lower human-proxy recall, lower observed automation recall, or more confident human claims on benign hard-mode traces.

Benign hard-mode passive automation estimates changed from 0/96 to 0/96. The same-input candidate estimated automation in 0 cases. Human-proxy false automation changed from 2/320 to 2/320.

The operational verified-origin result identifies 96 benign hard-mode requests as delegated automation. This is credential evidence, not passive hidden-producer detection. The earlier model already had origin constraints. The API now makes the distinction explicit with `actor_verdict`: verified agent request or unresolved. A passive human estimate is not proof of a human.

The simulator still gives benign hard-mode agents the same event-generation distribution as humans. Passive inputs cannot reliably reveal that hidden label. The unresolved actor result remains a limitation. Real consented human data and independent origin evidence are still needed.

## Collection and verification

The local model was Qwen3 4B Instruct through Ollama. Development and test seeds, invoice modes, model recipes, selection rules and analysis controls were registered before collection. Existing development roles stayed fixed. The opened reference test was excluded. Frozen checksums and linked groups were verified. 65 earlier model/report artifacts kept their hashes.

Observed attempts: 216; accepted: 216; quarantined: 0. Failed attempts were retained and not replaced. Forged beneficiaries were chosen before proposals. Prior history tasks used genuine invoice fields.

Training reproduced exactly from development-role files with no test or lineage files present. The official 10,000-call mixed handler benchmark p95 was 27.354 ms against the <100 ms target. This workload includes diagnostic no-goal paths. See the signed-goal latency report for the trusted scoring path.

The standard evaluation files keep numeric legacy diagnostics for compatibility and mark them with `risk_diagnostic_only`. Risk accuracy on those rows is diagnostic accuracy. It is not coverage by the primary abstaining estimator. The comparison report records abstentions separately. No result establishes performance at a real bank.

## Fixed-weight policy controls

On all observed sessions, old full-pipeline actions were {'abstentions': 0, 'automation_estimates': 144, 'compromised_block': 72, 'legitimate_allow': 72, 'sessions': 144, 'verified_origin': 144}. New actions were {'abstentions': 0, 'automation_estimates': 144, 'compromised_block': 72, 'legitimate_allow': 72, 'sessions': 144, 'verified_origin': 144}. These counts include authority checks.

The new weights with the previous review policy produced {'abstentions': 0, 'automation_estimates': 786, 'compromised_allow': 1, 'compromised_block': 161, 'compromised_step_up': 207, 'legitimate_allow': 77, 'legitimate_block': 4, 'legitimate_step_up': 654, 'sessions': 1104, 'verified_origin': 784}. The same weights with explicit abstention produced {'abstentions': 960, 'automation_estimates': 786, 'compromised_block': 129, 'compromised_step_up': 240, 'legitimate_allow': 72, 'legitimate_step_up': 663, 'sessions': 1104, 'verified_origin': 784}. This supplemental counterfactual isolates the abstention hook from weight changes. Its numerical risk scores without goal evidence are diagnostics.

Verified-origin automation estimates on benign hard-mode cases were 96 before and 96 after. The origin constraint already existed.

The principal approval endpoint is a local mock. It does not authenticate a real bank customer. A forged invoice that a principal approves as the task goal, or a compromised approval issuer, requires independent evidence that this dataset does not provide. A valid task signature does not prove the invoice is commercially genuine.

Preflight integration repairs were recorded before test collection. They correct the metadata-control filename and the abstention API response for costs and event-only logs. The original sources and each amendment remain available. These repairs do not change model features, fitting rules, thresholds, or transaction probabilities.
