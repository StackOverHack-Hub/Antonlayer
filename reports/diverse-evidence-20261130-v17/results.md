# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

29496 total trainable traces; 3096 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `f0d6afca120de27c03cc1de77bd889f515d8a6698e77c5fe78d0613e243d49d5`. Model: `trained-0e42e55f25aef9a8`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 1128 / 74 |
| Actor macro-F1 | 0.8433 |
| Risk ROC-AUC | 0.8800290848320995 |
| Risk PR-AUC (average precision) | 0.8039693054127467 |
| Risk Brier / log loss | 0.1156 / 0.3688 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 622660.58 | 0.0% |
| rules | 202494.22 | 0.1% |
| mandate_only | 467194.18 | 0.0% |
| risk_only | 56029.49 | 3.7% |
| combined | 152551.87 | 0.0% |
| behaviour_review | 161091.04 | 0.2% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 1128 | 0.8432923642154108 | 0.8800290848320995 |
| familiar | 984 | 0.8212138222323341 | 0.846143542346074 |
| unseen_configuration | 144 | 1.0 | 1.0 |
| hard_mode | 189 | 0.15407319952774498 | 0.8225546605293441 |
| simulated_trace | 960 | 0.8172871017657474 | 0.8363069299875575 |
| observed_script | 24 | 1.0 | 1.0 |
| observed_llm | 144 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Actor metrics use the behavioural three-class prediction. Verified-origin constraints are reported separately. Risk ranking includes explicitly marked diagnostic scores. Public risk-estimate coverage and calibration are reported separately in metrics.json; an abstention is not a fraud probability.

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.15407319952774498. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-93128.06, -15595.94] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
