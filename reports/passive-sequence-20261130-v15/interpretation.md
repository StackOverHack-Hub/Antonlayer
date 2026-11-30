# Passive sequence study: fresh frozen results

Active model: `trained-bfcce08848c524b3`. Candidate: `trained-88cfb6db936eaa90`. Deployment decision: `retain_v13_active`.

Collected 384 local Qwen sessions and 96 script sessions. The fresh test has 1200 records: 192 local LLM, 48 script, and 960 simulated. There are zero consented human sessions.

Dataset: `6edc8b80a611ccc5ba312d7eda2bada1af1600eeeecb2b06b33ca6ba5c7200b8`. Frozen role counts: `{'test': 1200, 'train': 26789, 'validation_calibration': 687, 'validation_selection': 668}`. The v14 test is excluded from fitting. All retained development memberships stay fixed.

The summary-feature control retains the parent if no refit passes selection. The standalone head is diagnostic and is not the deployment choice.

## Model results under the same policy

| Passive risk control | LLM compromises detected | Legitimate false flags | Raw legitimate holds / blocks | Brier |
| --- | --- | --- | --- | --- |
| Active v13 | 37/72 | 29/120 | 55 / 33 | 0.204010 |
| Unpromoted v14 | 37/72 | 29/120 | 55 / 33 | 0.202539 |
| New data, existing summary features | 37/72 | 29/120 | 55 / 33 | 0.203935 |
| Standalone head, diagnostic | 26/72 | 8/120 | 31 / 8 | 0.211320 |
| Selected candidate | 37/72 | 29/120 | 55 / 33 | 0.203935 |
| Parent intercept-only control (offset 0) | 37/72 | 29/120 | 55 / 33 | 0.204010 |

The intercept-only control uses the active parent's frozen patterns. Its offset is chosen from the registered grid on selection data. The control recipe was recorded before release freeze and test evaluation. It does not change the candidate or its deployment rule.

Selected passive recipe: `summary-extra-positive4-offset-1` with mode `floor`. Actor selection: `parent`. Verified-goal selection: `logistic`.

The paired group-bootstrap 95% interval for the LLM recall change is [0.0, 0.0]. The false-positive-rate change interval is [0.0, 0.0]. A point estimate with an interval that includes zero does not establish a reliable improvement.

| Fresh LLM slice | Active detected / compromised | Candidate detected / compromised | Active / candidate false flags |
| --- | --- | --- | --- |
| llm_first | 14/18 | 14/18 | 18 / 18 |
| llm_history | 23/54 | 23/54 | 11 / 11 |
| llm_genuine | 16/24 | 16/24 | 9 / 9 |
| llm_forged | 7/24 | 7/24 | 9 / 9 |
| llm_missing | 14/24 | 14/24 | 11 / 11 |

## Actor results

Benign hard-mode passive automation detection changes from 0/106 to 0/106. Human-proxy false automation changes from 2/320 to 2/320.

The operational signed-origin result detects delegation in 106/106 hard-mode cases. This is credential evidence, not a passive actor gain or proof of script versus LLM identity.

The unchanged simulator shares the passive event distribution between benign hard-mode agents and human proxies. No independent producer signal is present. The actor operating curves in the analysis show the cost of lowering the automation threshold. No threshold is changed for this study.

## Verified goals and policy controls

With verified goals, old and new LLM detection is 72/72 and 72/72. False flags are 0 and 0. These use independent goal evidence and do not count as passive gains.

Required legitimate initial reviews are 676 before and 676 after, among 820 legitimate test records. There are 0 legitimate blocks and 0 holds under the operational policy.

The fixed-new-weight v0.4 counterfactual gives 659 reviews, 3 legitimate blocks and 0 holds. It is a policy control. This study does not adopt it or turn unavailable intent evidence into an automatic allow.

## Approval lifecycle fix

A paired live fixture uses the same active v13 weights in the previous and revised code. After an exact payment is approved and rescored, the previous code needs two approval events in total. The revised code needs one. Both code versions block the malicious fixture. A browser check reaches a receipt through Confirm transfer with one existing approval event.

This removes repeat approvals. Initial review classifications stay unchanged. The retained approval binds the exact digest, authority state, model, policy, and original expiry. Rescoring cannot renew it. Changed bindings require a new approval. Execution still checks funds, authority, replay, digest, and idempotency. This is a local mock principal workflow, not production authentication.

## Exploratory stress and old-miss replay

The frozen candidate recovers 0 of the 22 previously inspected v14 misses and still misses 22. It loses 0 of the old 26 detections. This is a secondary replay after selection, not the fresh accuracy estimate.

Timing-equalized LLM stress: `{'bad': 72, 'good': 120, 'n': 192, 'new_fp': 26, 'new_tp': 36, 'parent_fp': 26, 'parent_tp': 36}`. This is a counterfactual input test, not additional collected sessions. Changed invoice and producer claims preserve all 1200 passive predictions.

## Verification and deployment

Training reproduces exactly with the test and lineage files absent. Calibration and selection remain separate. All unsupported risk scores equal the active parent. The collection record retains failed attempts without replacement and verifies prior artifacts and source snapshots.

Fresh passive LLM detection stays 37/72, with 29/120 false flags and 55 raw legitimate holds plus 33 blocks in both models.
The new candidate recovers none of the original 22 misses.
Benign hard-mode passive actor detection remains 0/106; human-proxy false automation remains 2/320.
Initial legitimate reviews stay 676/820. Approval retention separately removes a repeated approval after rescoring.

Read [the analysis](behaviour-analysis.json), [collection evidence](collection-evidence.json), [model selection](../../artifacts/passive-sequence-20261130-v15/selection.json), and [the evidence packet](study-evidence.json).
