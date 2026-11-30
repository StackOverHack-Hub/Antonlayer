# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

28791 total trainable traces; 2391 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `439b42fd999ed552fa41159d4b0829090805ba5524234f114a0a1bfdaf4ccb4b`. Model: `trained-df2557ceada27dd8`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 1151 / 58 |
| Actor macro-F1 | 0.9149 |
| Risk ROC-AUC | 0.8713639623137163 |
| Risk PR-AUC (average precision) | 0.8286741319293927 |
| Risk Brier / log loss | 0.1189 / 0.3764 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 891283.02 | 0.0% |
| rules | 193181.80 | 0.0% |
| mandate_only | 537253.75 | 0.0% |
| risk_only | 58170.62 | 4.0% |
| combined | 119533.01 | 0.5% |
| behaviour_review | 193282.58 | 0.5% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 1151 | 0.9148791698354478 | 0.8713639623137163 |
| familiar | 1151 | 0.9148791698354478 | 0.8713639623137163 |
| unseen_configuration | 0 | unavailable | unavailable |
| hard_mode | 212 | 0.4908392232210252 | 0.7783588093322606 |
| simulated_trace | 960 | 0.8896304764123943 | 0.8050559772755395 |
| observed_script | 96 | 1.0 | 1.0 |
| observed_llm | 95 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.4908392232210252. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-105079.91, -43912.31] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
