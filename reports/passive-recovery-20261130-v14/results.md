# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

29008 total trainable traces; 2608 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `9efffb9601b144c785e2ac8966d82076ee9c3bb1163b67046c3acd364f5354bc`. Model: `trained-637c06c8186867fd`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 1104 / 52 |
| Actor macro-F1 | 0.9171 |
| Risk ROC-AUC | 0.8580270584205745 |
| Risk PR-AUC (average precision) | 0.8336234596484449 |
| Risk Brier / log loss | 0.1270 / 0.3979 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 861877.45 | 0.0% |
| rules | 205331.95 | 0.0% |
| mandate_only | 591882.68 | 0.0% |
| risk_only | 67114.49 | 5.1% |
| combined | 189702.49 | 0.0% |
| behaviour_review | 218908.23 | 1.1% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 1104 | 0.9170760135406516 | 0.8580270584205745 |
| familiar | 1104 | 0.9170760135406516 | 0.8580270584205745 |
| unseen_configuration | 0 | unavailable | unavailable |
| hard_mode | 178 | 0.46492421605543777 | 0.8122635355512069 |
| simulated_trace | 960 | 0.8990252039377084 | 0.8037339166237776 |
| observed_script | 48 | 1.0 | 1.0 |
| observed_llm | 96 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.46492421605543777. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The group-bootstrap interval does not establish lower cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-60916.17, 27731.80] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
