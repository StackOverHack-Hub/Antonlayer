# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

28708 total trainable traces; 2308 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `b86ac1425d80e46bcdd2b25b545105b7d4dd65e2927e3b4bb40baba31580b47a`. Model: `trained-88772880f243b75e`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 1068 / 40 |
| Actor macro-F1 | 0.9068 |
| Risk ROC-AUC | 0.8813726697873039 |
| Risk PR-AUC (average precision) | 0.8459145279113673 |
| Risk Brier / log loss | 0.1175 / 0.3774 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 870954.41 | 0.0% |
| rules | 212931.91 | 0.0% |
| mandate_only | 661784.49 | 0.0% |
| risk_only | 58338.63 | 3.3% |
| combined | 182680.72 | 0.3% |
| behaviour_review | 236371.01 | 0.5% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 1068 | 0.9068041914274646 | 0.8813726697873039 |
| familiar | 1068 | 0.9068041914274646 | 0.8813726697873039 |
| unseen_configuration | 0 | unavailable | unavailable |
| hard_mode | 182 | 0.42374369102479703 | 0.8489130434782609 |
| simulated_trace | 960 | 0.891459911334838 | 0.8501250233446079 |
| observed_script | 48 | 1.0 | 1.0 |
| observed_llm | 60 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.42374369102479703. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The group-bootstrap interval does not establish lower cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-79200.02, 18546.18] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
