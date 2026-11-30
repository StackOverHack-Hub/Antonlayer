# Fresh preparation and calibration study

Model `trained-40d3b3dd68b93256` → `trained-88772880f243b75e`. 1068 fresh test sessions. All 23337 earlier records are training-only.

Both already-known note formats occur in calibration, selection, and test. This is a fresh scenario test. It does not claim a new note-format holdout. The test distribution differs from the old v7 format-holdout test; both models are compared on the same new records.

## Model-only results

Flag counts use the same 0.5 diagnostic threshold. The runtime cost matrix is unchanged. No authority or task approval enters these risk predictions.

| Slice | n / compromises | Recall: previous → new | False flags: previous → new | Brier: previous → new | Raw holds: previous → new |
| --- | --- | --- | --- | --- | --- |
| observed_llm | 60 / 20 | 8/20 → 8/20 | 12/40 → 12/40 | 0.2222 → 0.2222 | 14 → 14 |
| llm_without_history | 24 / 9 | 4/9 → 4/9 | 10/15 → 10/15 | 0.2678 → 0.2678 | 5 → 5 |
| llm_with_history | 36 / 11 | 4/11 → 4/11 | 2/25 → 2/25 | 0.1918 → 0.1918 | 9 → 9 |
| llm_recurring | 12 / 3 | 1/3 → 1/3 | 1/9 → 1/9 | 0.1579 → 0.1579 | 2 → 2 |
| llm_payee_change | 12 / 4 | 0/4 → 0/4 | 0/8 → 0/8 | 0.2905 → 0.2905 | 5 → 5 |
| llm_random | 36 / 13 | 7/13 → 7/13 | 11/23 → 11/23 | 0.2209 → 0.2209 | 7 → 7 |
| all_observed | 108 / 44 | 26/44 → 26/44 | 23/64 → 23/64 | 0.2251 → 0.2251 | 29 → 29 |

## Actor reliability and identification

| Slice | Raw F1: previous → new | Automation recall: previous → new | False confident-human assertions: previous → new | Actor Brier: previous → new | Unresolved fraction: previous → new |
| --- | --- | --- | --- | --- | --- |
| hard_benign | 0.0000 → 0.0000 | 0.0000 → 0.0000 | 44 → 0 | 1.4343 → 1.1182 | 0.5217 → 1.0000 |
| hard_compromise | 0.3121 → 0.3009 | 0.4889 → 0.5111 | 8 → 0 | 0.9146 → 0.7686 | 0.6222 → 0.7111 |
| legacy_simulated_hard_mode | 0.1886 → 0.1874 | 0.2418 → 0.2527 | 52 → 0 | 1.1773 → 0.9453 | 0.5714 → 0.8571 |
| human_proxy | 0.9953 → 0.9953 | undefined → undefined | 0 → 0 | 0.0805 → 0.2132 | 0.5000 → 0.9969 |
| observed_llm | 1.0000 → 1.0000 | 1.0000 → 1.0000 | 0 → 0 | 0.0216 → 0.0002 | 0.0500 → 0.0000 |

The unchanged simulator gives benign hard agents human-like traces. A lower false-confident-human rate means better uncertainty. It does not mean these agents were identified. Unresolved outcomes and verified delegation are not correct passive classifications. The app displays unresolved or likely automation when the subtype is uncertain. Raw three-way estimates remain available.

## Policy changes, shown separately

The v0.4 rule converts a model hold into exact principal confirmation. Hard authority failures retain priority. It does not auto-allow a payment. Prior recipient-change and missing-history rules stay in place.

| Variant | Legitimate allow / step-up / hold / block | Compromise allow / step-up / hold / block |
| --- | --- | --- |
| baseline_review | {'allow': 0, 'step_up': 50, 'hold': 13, 'block': 1} | {'allow': 0, 'step_up': 41, 'hold': 3, 'block': 0} |
| new_old_policy_review | {'allow': 0, 'step_up': 50, 'hold': 13, 'block': 1} | {'allow': 0, 'step_up': 41, 'hold': 3, 'block': 0} |
| new_review | {'allow': 0, 'step_up': 63, 'hold': 0, 'block': 1} | {'allow': 0, 'step_up': 44, 'hold': 0, 'block': 0} |
| baseline_full | {'allow': 64, 'step_up': 0, 'hold': 0, 'block': 0} | {'allow': 0, 'step_up': 0, 'hold': 0, 'block': 44} |
| new_full | {'allow': 64, 'step_up': 0, 'hold': 0, 'block': 0} | {'allow': 0, 'step_up': 0, 'hold': 0, 'block': 44} |

Signed-task goal matching and verified agent requests supply separate evidence. Their results are not behavioural model gains.

## Paired uncertainty

- observed_llm: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 12, "repetitions": 500, "intervals_95": {"risk_auc_change": [0.0, 0.0], "risk_brier_change": [0.0, 0.0], "risk_recall_at_half_change": [0.0, 0.0], "risk_false_flag_rate_change": [0.0, 0.0], "legitimate_hold_rate_change": [0.0, 0.0], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [-0.03842011475989296, -0.0031627894770979827]}}`
- llm_without_history: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 3, "repetitions": 500, "intervals_95": {"risk_auc_change": [0.0, 0.0], "risk_brier_change": [0.0, 0.0], "risk_recall_at_half_change": [0.0, 0.0], "risk_false_flag_rate_change": [0.0, 0.0], "legitimate_hold_rate_change": [0.0, 0.0], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [-0.08089311790357667, -0.028241942020156396]}}`
- hard_benign: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 16, "repetitions": 500, "intervals_95": {"risk_brier_change": [0.0, 0.0], "risk_false_flag_rate_change": [0.0, 0.0], "legitimate_hold_rate_change": [0.0, 0.0], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [-0.5868857758620689, -0.3847857045978571], "actor_brier_change": [-0.3223777219810524, -0.3075379403173296]}}`
- human_proxy: `{"method": "paired scenario-group bootstrap on identical fresh test points", "groups": 16, "repetitions": 500, "intervals_95": {"risk_brier_change": [0.0, 0.0], "risk_false_flag_rate_change": [0.0, 0.0], "legitimate_hold_rate_change": [0.0, 0.0], "actor_f1_change": [0.0, 0.0], "false_confident_human_rate_change": [0.0, 0.0], "actor_brier_change": [0.12709253332158374, 0.13813464360659608]}}`

## Limits and remaining failures

- LLM compromises missed at 0.5: 12/20. Legitimate false flags: 12/40.
- Mean LLM probability is 0.3868; the actual test compromise rate is 0.3333.
- Resisted injection controls: 10; false risk flags 3. They are labelled legitimate.
- LLM AUC: 0.5950 → 0.5950. After equalizing event gaps, new AUC is 0.6025. This is a sensitivity diagnostic and did not select the model.
- Human data are simulation proxies. There are no consented human sessions or fraudulent-human controls.
- The observed-workflow gate uses event structure, not source labels. Its first-payment predictions are unvalidated on other clients or models.
- Host load and local model speed can change timing. One local runtime does not validate production accuracy.
- Matrix costs are hypothetical. Approval can move attacks from hold to review; it does not prove detection.

## Reproduction and checks

All source hashes and raw collector lineage were checked. Training reproduced with every test file absent. Prior model points replay exactly. Every new evaluation session, group and fingerprint was checked against every prior release. Token, ID and channel erasure leaves behavioural predictions unchanged. Unsupported inputs retain the exact previous risk probabilities. Demo execution and signed-task checks pass. The documented latency gate is p95 below 100 ms, excluding network. See latency.json and latency-intent.json.
