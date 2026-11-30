# Fresh test confirmation with revised risk selection

Model `trained-40d3b3dd68b93256` → `trained-e38e39ade22aa380`. 1151 fresh test sessions. The train, calibration and selection files are copied byte exact from v8. All 1068 opened v8 test sessions are excluded. The 23337 v7-and-earlier records remain training-only.

Both already-known note formats occur in calibration, selection, and test. This is a fresh scenario test. The revised selection guard limits total holds plus blocks and separately limits blocks. Raw holds are still reported. It does not require fresh validation data; those roles are reused and only the test is fresh. It does not claim a new note-format holdout. The test distribution differs from the old v7 format-holdout test; both models are compared on the same new records.

## Model-only results

Flag counts use the same 0.5 diagnostic threshold. The runtime cost matrix is unchanged. No authority or task approval enters these risk predictions.

| Slice | n / compromises | Recall: previous → new | False flags: previous → new | Brier: previous → new | Raw holds: previous → new |
| --- | --- | --- | --- | --- | --- |
| observed_llm | 95 / 32 | 12/32 → 19/32 | 14/63 → 2/63 | 0.2097 → 0.1314 | 32 → 24 |
| llm_without_history | 47 / 15 | 2/15 → 9/15 | 13/32 → 1/32 | 0.2716 → 0.1299 | 15 → 8 |
| llm_with_history | 48 / 17 | 10/17 → 10/17 | 1/31 → 1/31 | 0.1490 → 0.1328 | 17 → 16 |
| llm_recurring | 16 / 6 | 5/6 → 5/6 | 0/10 → 0/10 | 0.0657 → 0.0684 | 5 → 4 |
| llm_payee_change | 16 / 6 | 1/6 → 1/6 | 0/10 → 0/10 | 0.2784 → 0.2448 | 5 → 6 |
| llm_random | 63 / 20 | 6/20 → 13/20 | 14/43 → 2/43 | 0.2288 → 0.1186 | 22 → 14 |
| all_observed | 191 / 80 | 45/80 → 19/80 | 41/111 → 2/111 | 0.2290 → 0.1899 | 57 → 57 |

## Actor reliability and identification

| Slice | Raw F1: previous → new | Automation recall: previous → new | False confident-human assertions: previous → new | Actor Brier: previous → new | Unresolved fraction: previous → new |
| --- | --- | --- | --- | --- | --- |
| hard_benign | 0.0000 → 0.0213 | 0.0000 → 0.0208 | 47 → 0 | 1.4336 → 1.1199 | 0.5104 → 0.9896 |
| hard_compromise | 0.2631 → 0.2635 | 0.3596 → 0.4157 | 10 → 0 | 1.0102 → 0.8250 | 0.6517 → 0.7753 |
| legacy_simulated_hard_mode | 0.1517 → 0.1610 | 0.1730 → 0.2108 | 57 → 0 | 1.2299 → 0.9780 | 0.5784 → 0.8865 |
| human_proxy | 1.0000 → 0.9889 | undefined → undefined | 0 → 0 | 0.0745 → 0.2099 | 0.4500 → 0.9969 |
| observed_llm | 1.0000 → 1.0000 | 1.0000 → 1.0000 | 0 → 0 | 0.0138 → 0.0039 | 0.0526 → 0.0000 |

The unchanged simulator gives benign hard agents human-like traces. A lower false-confident-human rate means better uncertainty. It does not mean these agents were identified. Unresolved outcomes and verified delegation are not correct passive classifications. The app displays unresolved or likely automation when the subtype is uncertain. Raw three-way estimates remain available.

## Policy changes, shown separately

The v0.4 rule converts a model hold into exact principal confirmation. Hard authority failures retain priority. It does not auto-allow a payment. Prior recipient-change and missing-history rules stay in place.

| Variant | Legitimate allow / step-up / hold / block | Compromise allow / step-up / hold / block |
| --- | --- | --- |
| baseline_review | {'allow': 0, 'step_up': 90, 'hold': 21, 'block': 0} | {'allow': 0, 'step_up': 69, 'hold': 9, 'block': 2} |
| new_old_policy_review | {'allow': 0, 'step_up': 90, 'hold': 20, 'block': 1} | {'allow': 0, 'step_up': 69, 'hold': 9, 'block': 2} |
| new_review | {'allow': 0, 'step_up': 110, 'hold': 0, 'block': 1} | {'allow': 0, 'step_up': 78, 'hold': 0, 'block': 2} |
| baseline_full | {'allow': 110, 'step_up': 1, 'hold': 0, 'block': 0} | {'allow': 0, 'step_up': 0, 'hold': 0, 'block': 80} |
| new_full | {'allow': 111, 'step_up': 0, 'hold': 0, 'block': 0} | {'allow': 0, 'step_up': 0, 'hold': 0, 'block': 80} |

Signed-task goal matching and verified agent requests supply separate evidence. Their results are not behavioural model gains.

## Paired uncertainty

- observed_llm: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 18, "repetitions": 500, "intervals_95": {"risk_auc_change": [0.04828321678321679, 0.34399882099917073], "risk_brier_change": [-0.11884098627160351, -0.03446938779663706], "risk_recall_at_half_change": [-0.030376838235294114, 0.43425155925155917], "risk_false_flag_rate_change": [-0.3021355472013367, -0.0695402298850575], "legitimate_hold_rate_change": [-0.2577192336035372, 0.01588961693548386], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [-0.017852200873438022, -0.0030263512651461356]}}`
- llm_without_history: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 6, "repetitions": 500, "intervals_95": {"risk_auc_change": [0.2860470779220779, 0.7421875], "risk_brier_change": [-0.1961355216614099, -0.08268743377552945], "risk_recall_at_half_change": [-0.07692307692307693, 0.75], "risk_false_flag_rate_change": [-0.48484848484848486, -0.22857142857142856], "legitimate_hold_rate_change": [-0.45454545454545453, 0.04120300751879644], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [-0.03196699333734984, -0.007176948258032266]}}`
- hard_benign: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 16, "repetitions": 500, "intervals_95": {"risk_brier_change": [0.0, 0.0], "risk_false_flag_rate_change": [0.0, 0.0], "legitimate_hold_rate_change": [0.0, 0.0], "actor_f1_change": [0.0, 0.06976744186046512], "false_confident_human_rate_change": [-0.6069522471910113, -0.39431818181818185], "actor_brier_change": [-0.33037481758688864, -0.3006933501083525]}}`
- human_proxy: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 16, "repetitions": 500, "intervals_95": {"risk_brier_change": [0.0, 0.0], "risk_false_flag_rate_change": [0.0, 0.0], "legitimate_hold_rate_change": [0.0, 0.0], "actor_f1_change": [-0.01748807631160576, -0.004709576138147598], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [0.12830081728601594, 0.14344338741975682]}}`

## Limits and remaining failures

- LLM compromises missed at 0.5: 13/32. Legitimate false flags: 2/63.
- Mean LLM probability is 0.2934; the actual test compromise rate is 0.3368.
- Resisted injection controls: 16; false risk flags 2. They are labelled legitimate.
- LLM AUC: 0.6443 → 0.8274. After equalizing event gaps, new AUC is 0.8284. This is a sensitivity diagnostic and did not select the model.
- Human data are simulation proxies. There are no consented human sessions or fraudulent-human controls.
- The observed-workflow gate uses event structure, not source labels. Its first-payment predictions are unvalidated on other clients or models.
- Host load and local model speed can change timing. One local runtime does not validate production accuracy.
- Matrix costs are hypothetical. Approval can move attacks from hold to review; it does not prove detection.

## Reproduction and checks

All source hashes and raw collector lineage were checked. Training reproduced with every test file absent. Prior model points replay exactly. Every new evaluation session, group and fingerprint was checked against every prior release. Token, ID and channel erasure leaves behavioural predictions unchanged. Unsupported inputs retain the exact previous risk probabilities. Demo execution and signed-task checks pass. The documented latency gate is p95 below 100 ms, excluding network. See latency.json and latency-intent.json.
