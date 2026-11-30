# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

28790 total trainable traces; 2390 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `115e5eb636ea1b32a826c4b123e5e8416583f3364250c366f4a05b63d10d2f5b`. Model: `trained-eeca8d21115a9ff5`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 1150 / 58 |
| Actor macro-F1 | 0.9253 |
| Risk ROC-AUC | 0.8998080089714109 |
| Risk PR-AUC (average precision) | 0.8661792948663694 |
| Risk Brier / log loss | 0.1076 / 0.3478 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 973311.60 | 0.0% |
| rules | 222534.02 | 0.0% |
| mandate_only | 638953.64 | 0.0% |
| risk_only | 55607.01 | 3.4% |
| combined | 150795.84 | 0.3% |
| behaviour_review | 235123.90 | 0.3% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 1150 | 0.9252924207955936 | 0.8998080089714109 |
| familiar | 1150 | 0.9252924207955936 | 0.8998080089714109 |
| unseen_configuration | 0 | unavailable | unavailable |
| hard_mode | 200 | 0.5353535353535354 | 0.8600345844776727 |
| simulated_trace | 960 | 0.903096373684609 | 0.8484567901234568 |
| observed_script | 96 | 1.0 | 1.0 |
| observed_llm | 94 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.5353535353535354. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-116665.20, -19336.13] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
