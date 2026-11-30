# Fresh test confirmation with revised risk selection

Model `trained-40d3b3dd68b93256` → `trained-df2557ceada27dd8`. 1151 fresh test sessions. The train, calibration and selection files are copied byte exact from v8. All 1068 opened v8 test sessions are excluded. The 23337 v7-and-earlier records remain training-only.

Both already-known note formats occur in calibration, selection, and test. This is a fresh scenario test. The revised selection guard limits total holds plus blocks and separately limits blocks. Raw holds are still reported. It does not require fresh validation data; those roles are reused and only the test is fresh. It does not claim a new note-format holdout. The test distribution differs from the old v7 format-holdout test; both models are compared on the same new records.

## Model-only results

The score is the maximum of the previous risk and a learned calibrated branch within the LLM gate. This preserves every previous risk flag. It can add false flags and friction. The fused score is not a calibrated posterior. The unfused component is reported separately. Confirmation policy is a separate comparison.

Flag counts use the same 0.5 diagnostic threshold. The runtime cost matrix is unchanged. No authority or task approval enters these risk predictions.

| Slice | n / compromises | Recall: previous → new | False flags: previous → new | Brier: previous → new | Raw hold / block: previous → new |
| --- | --- | --- | --- | --- | --- |
| observed_llm | 95 / 36 | 19/36 → 25/36 | 17/59 → 17/59 | 0.2071 → 0.1778 | 26 / 19 → 27 / 19 |
| llm_without_history | 47 / 18 | 9/18 → 15/18 | 15/29 → 15/29 | 0.2676 → 0.2088 | 11 / 17 → 11 / 17 |
| llm_with_history | 48 / 18 | 10/18 → 10/18 | 2/30 → 2/30 | 0.1479 → 0.1475 | 15 / 2 → 16 / 2 |
| llm_recurring | 16 / 6 | 4/6 → 4/6 | 0/10 → 0/10 | 0.0693 → 0.0728 | 4 / 0 → 5 / 0 |
| llm_payee_change | 16 / 6 | 4/6 → 4/6 | 2/10 → 2/10 | 0.2357 → 0.2293 | 6 / 2 → 6 / 2 |
| llm_random | 63 / 24 | 11/24 → 17/24 | 15/39 → 15/39 | 0.2349 → 0.1914 | 16 / 17 → 16 / 17 |
| all_observed | 191 / 84 | 56/84 → 62/84 | 44/107 → 44/107 | 0.2212 → 0.2066 | 48 / 41 → 49 / 41 |

## Unfused component

LLM fixed-.5 TP/FN/FP: 23/13/2. Compare this with the ensemble above. Any extra ensemble detections include retained parent detections.

## Actor reliability and identification

The actor keeps parent class decisions. A scalar temperature for parent-human predictions is fitted on calibration data and selected by validation log loss. It changes confidence only. The risk route requires uncalibrated parent actor argmax of LLM; all other traces retain the parent risk. The gate uses learned event features, not collection or actor labels.

| Slice | Raw F1: previous → new | Automation recall: previous → new | False confident-human assertions: previous → new | Actor Brier: previous → new | Unresolved fraction: previous → new |
| --- | --- | --- | --- | --- | --- |
| hard_benign | 0.0000 → 0.0000 | 0.0000 → 0.0000 | 62 → 0 | 1.4451 → 1.2102 | 0.4513 → 1.0000 |
| hard_compromise | 0.2911 → 0.2911 | 0.3535 → 0.3535 | 10 → 0 | 1.0204 → 0.8924 | 0.6768 → 0.7778 |
| legacy_simulated_hard_mode | 0.1643 → 0.1643 | 0.1651 → 0.1651 | 72 → 0 | 1.2468 → 1.0618 | 0.5566 → 0.8962 |
| human_proxy | 0.9984 → 0.9984 | undefined → undefined | 0 → 0 | 0.0777 → 0.1598 | 0.4750 → 1.0000 |
| observed_llm | 1.0000 → 1.0000 | 1.0000 → 1.0000 | 0 → 0 | 0.0179 → 0.0179 | 0.0316 → 0.0316 |

The unchanged simulator gives benign hard agents human-like traces. A lower false-confident-human rate means better uncertainty. It does not mean these agents were identified. Unresolved outcomes and verified delegation are not correct passive classifications. The app displays unresolved or likely automation when the subtype is uncertain. Raw three-way estimates remain available.

## Policy changes, shown separately

The v0.4 rule converts a model hold into exact principal confirmation. Hard authority failures retain priority. It does not auto-allow a payment. Prior recipient-change and missing-history rules stay in place.

| Variant | Legitimate allow / step-up / hold / block | Compromise allow / step-up / hold / block |
| --- | --- | --- |
| baseline_review | {'allow': 0, 'step_up': 87, 'hold': 17, 'block': 3} | {'allow': 0, 'step_up': 76, 'hold': 7, 'block': 1} |
| new_old_policy_review | {'allow': 0, 'step_up': 86, 'hold': 18, 'block': 3} | {'allow': 0, 'step_up': 76, 'hold': 7, 'block': 1} |
| new_review | {'allow': 0, 'step_up': 104, 'hold': 0, 'block': 3} | {'allow': 0, 'step_up': 83, 'hold': 0, 'block': 1} |
| baseline_full | {'allow': 107, 'step_up': 0, 'hold': 0, 'block': 0} | {'allow': 0, 'step_up': 0, 'hold': 0, 'block': 84} |
| new_full | {'allow': 107, 'step_up': 0, 'hold': 0, 'block': 0} | {'allow': 0, 'step_up': 0, 'hold': 0, 'block': 84} |

Signed-task goal matching and verified agent requests supply separate evidence. Their results are not behavioural model gains.

## Paired uncertainty

- observed_llm: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 18, "repetitions": 500, "intervals_95": {"risk_auc_change": [0.01768006168359934, 0.2246367624244369], "risk_brier_change": [-0.05216007104815698, -0.009541571496875633], "risk_recall_at_half_change": [0.023517184035476722, 0.36878048780487793], "risk_false_flag_rate_change": [0.0, 0.0], "legitimate_hold_rate_change": [0.0, 0.06080769230769227], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [0.0, 0.0]}}`
- llm_without_history: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 6, "repetitions": 500, "intervals_95": {"risk_auc_change": [0.14615384615384625, 0.6359848484848485], "risk_brier_change": [-0.09449723073118058, -0.03144222444907516], "risk_recall_at_half_change": [0.047619047619047616, 0.7753787878787878], "risk_false_flag_rate_change": [0.0, 0.0], "legitimate_hold_rate_change": [0.0, 0.0], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [0.0, 0.0]}}`
- hard_benign: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 16, "repetitions": 500, "intervals_95": {"risk_brier_change": [0.0, 0.0], "risk_false_flag_rate_change": [0.0, 0.0], "legitimate_hold_rate_change": [0.0, 0.0], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [-0.6325, -0.48959496207242026], "actor_brier_change": [-0.23864461166300968, -0.23221700914569246]}}`
- human_proxy: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 16, "repetitions": 500, "intervals_95": {"risk_brier_change": [0.0, 0.0], "risk_false_flag_rate_change": [0.0, 0.0], "legitimate_hold_rate_change": [0.0, 0.0], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [0.08078838336156456, 0.08324859330278893]}}`

## Limits and remaining failures

- LLM compromises missed at 0.5: 11/36. Legitimate false flags: 17/59.
- Mean LLM probability is 0.5077; the actual test compromise rate is 0.3789.
- Resisted injection controls: 12; false risk flags 5. They are labelled legitimate.
- LLM AUC: 0.7050 → 0.8081. After equalizing event gaps, new AUC is 0.8001. This is a sensitivity diagnostic and did not select the model.
- Human data are simulation proxies. There are no consented human sessions or fraudulent-human controls.
- The observed-workflow gate uses event structure, not source labels. Its first-payment predictions are unvalidated on other clients or models.
- Host load and local model speed can change timing. One local runtime does not validate production accuracy.
- Matrix costs are hypothetical. Approval can move attacks from hold to review; it does not prove detection.

## Reproduction and checks

Evaluation first stopped before writing predictions because the Decision enum lacked the new declared calibration-status string. The registered integration repair only adds that label to the API/schema and repairs measurement recovery. Frozen membership, weights, numeric scoring and policy stayed fixed. The original failed job and all original source files are retained in the journal and archive.

All source hashes and raw collector lineage were checked. Training reproduced with every test file absent. Prior model points replay exactly. Every new evaluation session, group and fingerprint was checked against every prior release. Token, ID and channel erasure leaves behavioural predictions unchanged. Unsupported inputs retain the exact previous risk probabilities. Demo execution and signed-task checks pass. The documented latency gate is p95 below 100 ms, excluding network. See latency.json and latency-intent.json.
