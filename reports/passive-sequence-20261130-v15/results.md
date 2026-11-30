# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

29344 total trainable traces; 2944 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `6edc8b80a611ccc5ba312d7eda2bada1af1600eeeecb2b06b33ca6ba5c7200b8`. Model: `trained-88cfb6db936eaa90`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 1200 / 76 |
| Actor macro-F1 | 0.9260 |
| Risk ROC-AUC | 0.8980471758664956 |
| Risk PR-AUC (average precision) | 0.8649249024143609 |
| Risk Brier / log loss | 0.1082 / 0.3470 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 769710.32 | 0.0% |
| rules | 193138.90 | 0.2% |
| mandate_only | 477842.08 | 0.0% |
| risk_only | 52173.60 | 3.0% |
| combined | 154619.29 | 0.0% |
| behaviour_review | 178467.25 | 0.4% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 1200 | 0.9259780422685742 | 0.8980471758664956 |
| familiar | 1200 | 0.9259780422685742 | 0.8980471758664956 |
| unseen_configuration | 0 | unavailable | unavailable |
| hard_mode | 177 | 0.4741668819426505 | 0.8500531490831782 |
| simulated_trace | 960 | 0.9021031691123383 | 0.8345252729394117 |
| observed_script | 48 | 1.0 | 1.0 |
| observed_llm | 192 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.4741668819426505. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The group-bootstrap interval does not establish lower cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-83323.21, 21556.41] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
