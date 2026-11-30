# Deployment assessment

The candidate is not promoted. The active model remains v13, `trained-bfcce08848c524b3`. The approval-retention fix works with that model.

Collection added 384 actual local Qwen sessions and 96 script sessions. All 480 attempts were accepted. The fresh frozen test has 1,200 records: 192 LLM, 48 script, and 960 simulated traces. There are zero consented human sessions. The release has 26,789 train, 687 calibration, 668 selection, and 1,200 test records. The preceding test is excluded from fitting.

| Same fresh test | Active v13 | Candidate |
| --- | --- | --- |
| Passive LLM compromises detected | 37/72 | 37/72 |
| Legitimate LLM false risk flags | 29/120 | 29/120 |
| Raw legitimate LLM holds / blocks | 55 / 33 | 55 / 33 |
| Benign hard-mode automation detected | 0/106 | 0/106 |
| Human-proxy false automation | 2/320 | 2/320 |
| Required legitimate initial reviews | 676/820 | 676/820 |

The candidate recovers none of the original 22 misses. The fresh set has 35 passive LLM misses, including 31 history cases and 17 forged-invoice cases. The paired recall-change interval is [0, 0]. The sequence features did not win selection. A summary-feature refit with a parent floor won on development data but adds no test detections. The intercept-only control selects offset zero. The small Brier change, 0.204010 to 0.203935, does not establish a detection gain.

The initial review policy stays at v0.5. All 676 legitimate initial reviews are simulated traces without current verified goals. The fixed-weight v0.4 counterfactual reduces reviews to 659, but allows two compromised payments and blocks three legitimate ones. That policy is not adopted. With verified goals, both models detect all 72 LLM compromises with zero false flags. This uses goal evidence and does not count as a passive gain.

The concrete improvement is approval retention. In paired live workflows with the same v13 weights, approval followed by rescoring previously needed two approval events in total. It now needs one. The approval binds the exact payment, authority state, model, policy, scoring contract, and original expiry. Changed bindings require a new approval. Rescoring cannot extend expiry. The browser shows **Approval current**, then reaches a receipt through **Confirm transfer** with one approval event. The malicious fixture remains blocked. Initial review classifications do not decrease.

The simulator gives benign hard-mode agents the same passive event distribution as human proxies. Signed delegation identifies a registered request, but it does not prove the hidden producer or the script versus LLM subtype. Those results stay separate from passive detections.

The full current suite passes 149 tests. Twenty candidate workflow cases and six paired checks against the current application pass. The frontend build and Ruff checks pass. The 10,000-call benchmark measures 26.1 ms handler p95. The supported 2,000-event passive probe first measures 121.7 ms p95 and measures 94.4 ms in an isolated rerun. These local measurements exclude network time and show variable tail latency.

Training reproduces exactly from the archived study source with no test or lineage files. The numeric-export repair was recorded before evaluation and changed no model parameters. Later shared-workspace changes were preserved. A separate check confirms that the current code retains all 1,200 frozen risk scores, actor decisions, and payment actions. All 1,011 recorded invoice reads match the registered note templates. All 960 unsupported risk scores remain equal to the parent. Invoice and producer-claim changes preserve passive predictions in all 1,200 cases.

Read the [full comparison](interpretation.md), [missed LLM cases](missed-llm-cases.csv), [legitimate review cases](legitimate-review-cases.csv), [model selection](../../artifacts/passive-sequence-20261130-v15/selection.json), and [evidence packet](study-evidence.json).
