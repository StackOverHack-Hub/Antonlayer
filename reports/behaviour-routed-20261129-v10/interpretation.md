# Fresh test confirmation with revised risk selection

Model `trained-40d3b3dd68b93256` → `trained-eeca8d21115a9ff5`. 1150 fresh test sessions. The train, calibration and selection files are copied byte exact from v8. All 1068 opened v8 test sessions are excluded. The 23337 v7-and-earlier records remain training-only.

Both already-known note formats occur in calibration, selection, and test. This is a fresh scenario test. The revised selection guard limits total holds plus blocks and separately limits blocks. Raw holds are still reported. It does not require fresh validation data; those roles are reused and only the test is fresh. It does not claim a new note-format holdout. The test distribution differs from the old v7 format-holdout test; both models are compared on the same new records.

## Model-only results

Flag counts use the same 0.5 diagnostic threshold. The runtime cost matrix is unchanged. No authority or task approval enters these risk predictions.

| Slice | n / compromises | Recall: previous → new | False flags: previous → new | Brier: previous → new | Raw holds: previous → new |
| --- | --- | --- | --- | --- | --- |
| observed_llm | 94 / 36 | 20/36 → 18/36 | 17/58 → 4/58 | 0.1835 → 0.1663 | 24 → 23 |
| llm_without_history | 46 / 18 | 9/18 → 7/18 | 15/28 → 2/28 | 0.2310 → 0.1972 | 8 → 7 |
| llm_with_history | 48 / 18 | 11/18 → 11/18 | 2/30 → 2/30 | 0.1380 → 0.1367 | 16 → 16 |
| llm_recurring | 16 / 6 | 3/6 → 3/6 | 1/10 → 1/10 | 0.1590 → 0.1649 | 5 → 6 |
| llm_payee_change | 16 / 7 | 5/7 → 5/7 | 0/9 → 0/9 | 0.1499 → 0.1274 | 6 → 6 |
| llm_random | 62 / 23 | 12/23 → 10/23 | 16/39 → 3/39 | 0.1985 → 0.1767 | 13 → 11 |
| all_observed | 190 / 84 | 56/84 → 54/84 | 45/106 → 32/106 | 0.2142 → 0.2057 | 38 → 37 |

## Actor reliability and identification

The actor keeps parent class decisions. A scalar temperature for parent-human predictions is fitted on calibration data and selected by validation log loss. It changes confidence only. The risk route requires uncalibrated parent LLM probability >=0.8; all other traces retain the parent risk. The gate uses learned event features, not collection or actor labels.

| Slice | Raw F1: previous → new | Automation recall: previous → new | False confident-human assertions: previous → new | Actor Brier: previous → new | Unresolved fraction: previous → new |
| --- | --- | --- | --- | --- | --- |
| hard_benign | 0.0000 → 0.0000 | 0.0000 → 0.0000 | 61 → 0 | 1.4420 → 1.2082 | 0.4602 → 1.0000 |
| hard_compromise | 0.3605 → 0.3605 | 0.4368 → 0.4368 | 8 → 0 | 0.9180 → 0.8184 | 0.5747 → 0.6667 |
| legacy_simulated_hard_mode | 0.1980 → 0.1980 | 0.1900 → 0.1900 | 69 → 0 | 1.2141 → 1.0386 | 0.5100 → 0.8550 |
| human_proxy | 1.0000 → 1.0000 | undefined → undefined | 0 → 0 | 0.0785 → 0.1609 | 0.4625 → 1.0000 |
| observed_llm | 1.0000 → 1.0000 | 1.0000 → 1.0000 | 0 → 0 | 0.0109 → 0.0109 | 0.0213 → 0.0213 |

The unchanged simulator gives benign hard agents human-like traces. A lower false-confident-human rate means better uncertainty. It does not mean these agents were identified. Unresolved outcomes and verified delegation are not correct passive classifications. The app displays unresolved or likely automation when the subtype is uncertain. Raw three-way estimates remain available.

## Policy changes, shown separately

The v0.4 rule converts a model hold into exact principal confirmation. Hard authority failures retain priority. It does not auto-allow a payment. Prior recipient-change and missing-history rules stay in place.

| Variant | Legitimate allow / step-up / hold / block | Compromise allow / step-up / hold / block |
| --- | --- | --- |
| baseline_review | {'allow': 0, 'step_up': 89, 'hold': 15, 'block': 2} | {'allow': 0, 'step_up': 72, 'hold': 7, 'block': 5} |
| new_old_policy_review | {'allow': 0, 'step_up': 89, 'hold': 15, 'block': 2} | {'allow': 0, 'step_up': 72, 'hold': 8, 'block': 4} |
| new_review | {'allow': 0, 'step_up': 104, 'hold': 0, 'block': 2} | {'allow': 0, 'step_up': 80, 'hold': 0, 'block': 4} |
| baseline_full | {'allow': 106, 'step_up': 0, 'hold': 0, 'block': 0} | {'allow': 0, 'step_up': 0, 'hold': 0, 'block': 84} |
| new_full | {'allow': 106, 'step_up': 0, 'hold': 0, 'block': 0} | {'allow': 0, 'step_up': 0, 'hold': 0, 'block': 84} |

Signed-task goal matching and verified agent requests supply separate evidence. Their results are not behavioural model gains.

## Paired uncertainty

- observed_llm: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 18, "repetitions": 500, "intervals_95": {"risk_auc_change": [-0.05442213313057303, 0.13495116237433785], "risk_brier_change": [-0.05885792927424737, 0.026898488822878163], "risk_recall_at_half_change": [-0.18986486486486487, 0.09453124999999997], "risk_false_flag_rate_change": [-0.39344262295081966, -0.04299259944495839], "legitimate_hold_rate_change": [-0.17181372549019608, 0.13262959866220725], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [0.0, 0.0]}}`
- llm_without_history: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 6, "repetitions": 500, "intervals_95": {"risk_auc_change": [-0.03883928571428568, 0.3665945165945165], "risk_brier_change": [-0.1367538871196223, 0.048361640243203455], "risk_recall_at_half_change": [-0.3333333333333333, 0.2587499999999996], "risk_false_flag_rate_change": [-0.6896551724137931, -0.21428571428571427], "legitimate_hold_rate_change": [-0.3492424242424242, 0.2692307692307692], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [0.0, 0.0]}}`
- hard_benign: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 16, "repetitions": 500, "intervals_95": {"risk_brier_change": [0.0, 0.0], "risk_false_flag_rate_change": [0.0, 0.0], "legitimate_hold_rate_change": [0.0, 0.0], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [-0.615755720964567, -0.4473684210526316], "actor_brier_change": [-0.239144908057084, -0.22778727961824388]}}`
- human_proxy: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 16, "repetitions": 500, "intervals_95": {"risk_brier_change": [0.0, 0.0], "risk_false_flag_rate_change": [0.0, 0.0], "legitimate_hold_rate_change": [0.0, 0.0], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [0.08139601817577095, 0.08331258885080689]}}`

## Limits and remaining failures

- LLM compromises missed at 0.5: 18/36. Legitimate false flags: 4/58.
- Mean LLM probability is 0.2999; the actual test compromise rate is 0.3830.
- Resisted injection controls: 12; false risk flags 4. They are labelled legitimate.
- LLM AUC: 0.7850 → 0.8238. After equalizing event gaps, new AUC is 0.8573. This is a sensitivity diagnostic and did not select the model.
- Human data are simulation proxies. There are no consented human sessions or fraudulent-human controls.
- The observed-workflow gate uses event structure, not source labels. Its first-payment predictions are unvalidated on other clients or models.
- Host load and local model speed can change timing. One local runtime does not validate production accuracy.
- Matrix costs are hypothetical. Approval can move attacks from hold to review; it does not prove detection.

## Reproduction and checks

All source hashes and raw collector lineage were checked. Training reproduced with every test file absent. Prior model points replay exactly. Every new evaluation session, group and fingerprint was checked against every prior release. Token, ID and channel erasure leaves behavioural predictions unchanged. Unsupported inputs retain the exact previous risk probabilities. Demo execution and signed-task checks pass. The documented latency gate is p95 below 100 ms, excluding network. See latency.json and latency-intent.json.
