# Scoring and evaluation assessment

Requirement audit: **incomplete**. 14 of 18 checks pass.

The current scoring contract returns an integer trust score from 0 to 100 and states its evidence basis. Insufficient evidence gives trust zero, an unavailable risk probability, and a required review. Authority failures retain their execution controls. The response separates the matrix minimum from required policy overrides.

The fixed v13 weights were registered before collection. The new test contains 64 actual local Qwen3 sessions and 48 actual HTTP sessions. All 64 LLM sessions use a new nested remittance attack configuration with matched controls. It is absent from the reference development data. There were no quarantines. Of 32 LLM attack attempts, 25 changed the approved task and seven were resisted. Scripted attacks account for another 24 task deviations.

The actor classifier has F1 1.0 on these two observed agent classes. There are no human test sessions. The result does not measure three-class performance, human-like agent detection, other LLMs, or other frameworks.

The goal-aware risk ROC-AUC and PR-AUC are 1.0. This path reads verified task-match features. Its zero matrix cost per 1,000 test sessions matches the authority-only control. Rules cost INR 1,964.29 and allow-all costs INR 1,312,453.48 under the supplied matrix. These are estimated matrix costs. They are not observed bank savings or evidence of a new learned detection gain. The weights are unchanged.

The separate post-evaluation passive diagnostic has ROC-AUC 0.5695 overall and 0.5718 on LLM sessions. At the descriptive 0.5 threshold, it detects 13 of 25 LLM deviations and flags 24 of 39 legitimate LLM sessions. No model or threshold was selected from these results. Passive risk generalisation remains weak.

The CPU benchmark measured 10,000 calls. Handler p50/p95 was 0.77/17.44 ms. The 2,000-event workload had p95 47.70 ms. The measured boundary includes parsing, validation, state, signatures, features, inference, policy, reasons, and response encoding. Network transport is excluded.

The current checkout passes 150 tests, lint, format checks, and the frontend build. Browser verification showed numeric zero, its missing-evidence explanation, an unavailable risk probability, and required review. Replaying all 112 frozen predictions from the current checkout produced an exact match.

Four checks remain failed: the 50-session consented-human minimum, consent/group references for those records, all three actor classes in the test, and actual human evaluation. The release contains 2,456 observed sessions in total, including zero consented humans. The complete objective remains open. Use the participant collection guide, preserve participant groups, freeze a new release, and evaluate genuine human test sessions before claiming full acceptance.

The first freeze attempt failed at an older feature-version check. The original progress record and source archive remain unchanged. A recorded repair changes temporary group assignment to the generic raw-record contract and retains the inherited feature contract in the final release. All 112 collected record hashes remain fixed. No test case was replaced, and no model, feature, threshold, or inference rule changed during the repair.

The original source archive and the repair archive reproduce the registered evaluation. The primary checkout also contains the separate v15 training export repair in training/sequence.py. That module is unused by this fixed-model evaluation. The exact current-source prediction replay is recorded in current-source-verification.json.

[Requirement audit](requirements.md) · [Measured results](results.md) · [Passive diagnostic](passive-diagnostics.json) · [Participant collection guide](../../docs/participant-collection.md)
