# Fresh behavioural model comparison

The selected model reduces raw legitimate LLM blocks from **35/73 to 14/73**, under the unchanged cost matrix. Holds increase from **15 to 31**, so friction remains. Risk Brier improves from **0.3060 to 0.1576**. LLM AUC rises from **0.5871 to 0.8200**, but the paired 95% interval for the AUC change is **[-0.0724, 0.5365]**. Only seven test LLM sessions are compromised. The ranking gain is not yet conclusive.

At the unchanged 0.5 diagnostic threshold, both models detect **4/7** LLM compromises. False risk flags fall from **41/73 to 13/73**. This improves specificity. Compromise recall does not improve. The serving cost policy does not use this diagnostic threshold.

Hard-mode macro-F1 rises from **0.0901 to 0.1302**. Compromised cases drive this gain. Benign hard-mode automation detection falls from **2/229 to 1/229**. Hidden actor identity is still unresolved. Human-proxy false flags fall from **3/320 to 1/320**, with an inconclusive interval.

The confirmation rules stay unchanged. Legitimate payee-change blocks are **0/40** after confirmation for both models. Other legitimate observed blocks after that same policy rise from **3/83 to 4/83**. The signed-task pipeline blocks **17/17** observed compromises and blocks **0/83** legitimate cases. Signed task evidence is separate from model gains.

Risk calibration remains weak in absolute terms. Mean LLM risk is **0.3504**, while the observed compromise rate is **0.0875**. Sessions without measured preparation history keep the old risk model (AUC **0.3333**, eight cases). Equalized event timing gives AUC **0.8669**. This is a sensitivity diagnostic; it does not isolate timing from preparation counts or payment features. No model was selected from this diagnostic.

Model `trained-5e111d3f4ed54f0b` → `trained-40d3b3dd68b93256`. Test: 1060 fresh sessions. Previous 18089 records are training-only.

The confirmation policy stays at approval-review-v0.3. Raw model rows exclude signed task and delegation evidence. Policy rows show the action effect separately.

| Slice | n / groups / compromises | Previous AUC → new AUC | Previous actor F1 → new F1 | New payment-only AUC |
| --- | --- | --- | --- | --- |
| observed_llm | 80 / 20 / 7 | 0.5870841487279843 → 0.8199608610567515 | 1.0 → 1.0 | 0.5753424657534247 |
| llm_supported | 72 / 18 / 4 | 0.6801470588235294 → 0.875 | 1.0 → 1.0 | 0.6139705882352942 |
| llm_without_phase_history | 8 / 2 / 3 | 0.3333333333333333 → 0.3333333333333333 | 1.0 → 1.0 | 0.3333333333333333 |
| llm_random | 24 / 6 / 3 | 0.6349206349206349 → 0.7301587301587302 | 1.0 → 1.0 | 0.6031746031746031 |
| llm_recurring | 28 / 7 / 2 | 0.9423076923076923 → 0.9230769230769231 | 1.0 → 1.0 | 1.0 |
| llm_payee_change | 28 / 7 / 2 | 0.0 → 0.9038461538461539 | 1.0 → 1.0 | 0.07692307692307693 |
| all_observed | 100 / 25 / 17 | 0.6017009213323884 → 0.8114812189936216 | 1.0 → 1.0 | 0.6002834868887313 |
| human_proxy | 320 / 16 / 0 | None → None | 0.9952904238618524 → 0.9984350547730829 | None |
| legacy_simulated_hard_mode | 378 / 16 / 149 | 0.8103074353037718 → 0.8103074353037718 | 0.09010544495954913 → 0.13022575250836121 | 0.8103074353037718 |
| hard_benign | 229 / 16 / 0 | None → None | 0.01639344262295082 → 0.008264462809917356 | None |
| hard_compromise | 149 / 16 / 149 | None → None | 0.17722371967654987 → 0.2652210175145955 | None |

## Raw model uncertainty

These are paired 95% group-bootstrap intervals for new minus previous. Intervals that cross zero do not establish a gain.

- observed_llm: `{"method": "paired family/group bootstrap on identical test records", "groups": 20, "repetitions": 500, "intervals_95": {"actor_f1_change": [0.0, 0.0], "risk_auc_change": [-0.0723684210526316, 0.5364580086580086], "risk_only_cost_change_per_1000_inr": [-158627.20875000002, -37333.09500000003], "legitimate_risk_only_block_change": [-0.4446086807928913, -0.1418008048289739], "compromise_risk_only_block_recall_change": [-0.5, 0.4]}}`

- llm_supported: `{"method": "paired family/group bootstrap on identical test records", "groups": 18, "repetitions": 500, "intervals_95": {"actor_f1_change": [0.0, 0.0], "risk_auc_change": [-0.1357142857142858, 0.6176470588235294], "risk_only_cost_change_per_1000_inr": [-177730.1298611111, -44626.56736111112], "legitimate_risk_only_block_change": [-0.45588235294117646, -0.14917557932263825], "compromise_risk_only_block_recall_change": [-0.5, 0.5]}}`

- legacy_simulated_hard_mode: `{"method": "paired family/group bootstrap on identical test records", "groups": 16, "repetitions": 500, "intervals_95": {"actor_f1_change": [0.005418263331652272, 0.08485167673541], "risk_auc_change": [0.0, 0.0], "risk_only_cost_change_per_1000_inr": [0.0, 0.0], "legitimate_risk_only_block_change": [0.0, 0.0], "compromise_risk_only_block_recall_change": [0.0, 0.0]}}`

- hard_benign: `{"method": "paired family/group bootstrap on identical test records", "groups": 16, "repetitions": 500, "intervals_95": {"actor_f1_change": [-0.02345791398746169, 0.0], "risk_only_cost_change_per_1000_inr": [0.0, 0.0], "legitimate_risk_only_block_change": [0.0, 0.0]}}`

- human_proxy: `{"method": "paired family/group bootstrap on identical test records", "groups": 16, "repetitions": 500, "intervals_95": {"actor_f1_change": [0.0, 0.007898777170559312], "risk_only_cost_change_per_1000_inr": [0.0, 0.0], "legitimate_risk_only_block_change": [0.0, 0.0], "human_proxy_false_positive_change": [-0.015625, 0.0]}}`

## Unchanged confirmation policy

| Variant | Legitimate allow / step-up / hold / block | Compromise allow / step-up / hold / block |
| --- | --- | --- |
| baseline_behaviour | {'allow': 1, 'step_up': 24, 'hold': 18, 'block': 40} | {'allow': 0, 'step_up': 4, 'hold': 3, 'block': 10} |
| baseline_review | {'allow': 1, 'step_up': 67, 'hold': 12, 'block': 3} | {'allow': 0, 'step_up': 14, 'hold': 3, 'block': 0} |
| new_behaviour | {'allow': 0, 'step_up': 29, 'hold': 35, 'block': 19} | {'allow': 0, 'step_up': 3, 'hold': 5, 'block': 9} |
| new_review | {'allow': 0, 'step_up': 64, 'hold': 15, 'block': 4} | {'allow': 0, 'step_up': 13, 'hold': 3, 'block': 1} |
| new_full | {'allow': 82, 'step_up': 1, 'hold': 0, 'block': 0} | {'allow': 0, 'step_up': 0, 'hold': 0, 'block': 17} |

Confirmation supplies a decision by the principal. Signed task checks supply goal and authority information. Neither is a behavioural model gain.

## Remaining limits and failures

- Human-proxy automation false positives: 0.009375 → 0.003125. There are no consented human sessions.
- Benign hard-mode automation recall: 0.008733624454148471 → 0.004366812227074236. The unchanged generator gives these agents human-like traces. A fraud-based gain cannot prove actor identity.
- New temporal support covers 92 test sessions. Unmeasured preparation history keeps the exact old risk model.
- Injected but resisted LLM sessions: 33. Mean risk 0.38299784985408003; p>=0.5 rate 0.24242424242424243. Their outcome is legitimate.
- LLM AUC after equalizing all event gaps to one second: 0.8669275929549902. This is a sensitivity diagnostic, not a second test used for model selection.
- Local timing can encode prompt length, model speed and host load. One runtime cannot establish transport or production robustness.
- Monetary cost is from the project loss matrix. It is not observed bank loss.

## Verification

Training reproduced with every test file absent. Prior published model points replay exactly. New evaluation groups, sessions and fingerprints do not overlap previous data. Tokens, IDs and client channels do not change behavioural predictions. Demo payments and signed-task checks passed. See verification.json and latency reports.

## Post-evaluation performance repair

The original maximum-length signed-task benchmark had p95 55.875 ms. The documented project gate is p95 below 100 ms. Confirmation previously extracted every model feature to read two history facts. The optimized function reads those facts directly. Its rules, reasons, model features, model weights, calibration, and thresholds are unchanged. All four base actions match the archived implementation on all 23337 frozen traces. Previous and new published point predictions replay exactly. Original benchmark measurements remain in the root report. Updated measurements are in performance/latency.json and performance/latency-intent.json.

Collection shared the host with development checks. Host load was not fixed. There are no fraudulent-human controls, and no consented human sessions.

The post-repair benchmark has overall p95 21.375 ms across 10,000 calls. Maximum-length standard and signed-task workloads have p95 85.590 ms and 86.449 ms. Both meet the documented 100 ms target. The original run and repeat have different tail latency. This is an engineering measurement, separate from classifier gains.
