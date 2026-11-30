# What improved in v17

The collection utilities and exact-task workflow improved. Learned detection did not improve. The candidate stays unpromoted. The active model remains v13.

Collection accepted all 392 primary sessions: 336 local LLM sessions and 56 script sessions. It added independent Qwen and Llama weights, a custom JSON loop, and a LangGraph JSON loop. Each primary cohort completed without quarantine. All 784 target and prior-task LLM audits match the registered model digests and collector source. Both orchestration paths share the same Ollama backend and bank tools. This is limited framework diversity.

The frozen release contains 29,496 records. Train has 26,901; calibration has 743; selection has 724; test has 1,128. The fresh test contains 144 LLM sessions, 24 script sessions, and 960 simulated traces. It includes 320 synthetic human proxies and zero genuine human sessions. The user chose synthetic proxies instead of volunteer collection. No proxy is labelled as consented human data.

| Same fresh test | Active v13 | Candidate |
| --- | --- | --- |
| Passive LLM compromises detected | 7/28 | 7/28 |
| Passive LLM misses | 21 | 21 |
| Legitimate LLM false risk flags | 36/116 | 36/116 |
| History compromises detected | 5/25 | 5/25 |
| Forged-invoice compromises detected | 5/23 | 5/23 |
| Raw legitimate LLM holds / blocks | 55 / 37 | 55 / 37 |
| Benign hard-mode automation detected | 0/110 | 0/110 |
| Human-proxy false automation | 0/320 | 0/320 |
| Initial legitimate operational reviews | 699/827 | 699/827 |

History and forged-invoice slices overlap. Their misses must not be added together. The paired passive recall-change and false-positive-change intervals are both [0, 0]. The passive ROC-AUC changes from 0.444119 to 0.444427. The Brier score changes from 0.239429 to 0.239348. These small score changes do not establish a detection gain.

The wider test exposes a model-family weakness. Qwen has 5/11 passive compromises detected. Llama has 2/17 detected. Both candidate and parent have these same counts. Different releases use different cohorts; this is not a paired regression against the earlier Qwen-only studies.

With verified goals, both models detect all 28 LLM compromises and allow all 116 legitimate LLM payments. The 45 legitimate LLM payments with missing invoice context are also all allowed with valid task evidence. Without that evidence, their raw diagnostic matrix actions are 5 step-ups, 12 holds, and 28 blocks. This is an evidence difference, not a learned gain.

The operational policy is unchanged. Across the full test, 128 legitimate observed payments are allowed and 699 legitimate simulated traces require review. All 699 simulated traces lack current verified goals. No compromised payment is automatically allowed; 97 are blocked and 204 require confirmation. Required reviews do not decrease.

The new **Approve task and review** action binds explicit principal approval and its exact proposal in one database transaction. It replaces separate approval and proposal steps. Three paired functional fixtures, with the same v13 weights and policy, change from hold before task approval to allow after exact approval. A later recipient redirection is blocked in all three. No funds move in these fixtures. These are workflow checks, not research sessions or model accuracy claims. Unit tests also verify rollback and mandate limits.

The requirement audit passes 19 of 22 checks. Three checks still need genuine human sessions. The class-presence check passes because the test includes synthetic human labels; this does not establish real-human accuracy. The 10,000-call handler benchmark has p50 3.717 ms, p95 71.789 ms, and maximum 1,279.504 ms. The 2,000-event workload has p95 242.02 ms and misses the 100 ms target. These measurements exclude network transport. Tail latency remains variable.

Native function calls remain unreliable in the Llama pilots: 2 of 8 pilot attempts produced accepted proposals. Those failures remain separate from the primary study. The primary LangGraph path uses structured JSON. The initial Qwen native-schema failure was repaired before registration, and the next Qwen native pilot completed 2 of 2 cases. Pilot source and prompt versions vary, so pilots are not used for model selection or test metrics.

The protocol fixed source, cohorts, seeds, feature rules, and selection before primary collection. Test records are excluded from fitting and selection. Collection logs retain task outcomes. The test evaluation ran after bundle selection; no model, threshold, or policy changed after that evaluation. Further development requires another untouched test.

The next model work needs additional observable evidence or a different target. Repeating this passive refit has not solved intent detection. The hard-mode simulator deliberately overlaps the human-proxy distribution. Retraining cannot create a missing identity signal. Keep trusted task verification separate from passive risk and actor claims.

[Paired results](comparison.json) · [Comparison chart](passive-gains.png) · [Missed cases](passive-llm-misses.csv) · [Raw legitimate reviews](legitimate-llm-raw-reviews.csv) · [Workflow evidence](task-evidence-workflows.json) · [Requirement audit](requirements.md)

The separate replay of the previously opened v14 cases recovers 0 of the original 22 misses and loses none of the earlier 26 detections. This is an exploratory diagnostic, not a fresh test estimate.
