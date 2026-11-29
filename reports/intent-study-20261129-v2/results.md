# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

1576 total trainable traces; 376 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `ebf91c0548a46a17beb6a84104e175e9683d4e9356e72ddfa762ce6084ce32f7`. Model: `trained-75d63e2fdd1f19e2`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 334 / 36 |
| Actor macro-F1 | 0.7008 |
| Risk ROC-AUC | 0.9332951157991286 |
| Risk PR-AUC (average precision) | 0.90721700961866 |
| Risk Brier / log loss | 0.0804 / 0.2757 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 786861.14 | 0.0% |
| rules | 148783.51 | 0.4% |
| mandate_only | 500530.72 | 0.0% |
| risk_only | 43299.60 | 2.0% |
| combined | 39493.95 | 2.0% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 334 | 0.7008002186933076 | 0.9332951157991286 |
| familiar | 153 | 0.8784842081772979 | 0.9345644319550382 |
| unseen_configuration | 181 | 0.4125244417001132 | 0.9315690304898938 |
| hard_mode | 95 | 0.0 | 0.8740583804143127 |
| simulated_trace | 240 | 0.5781041141179656 | 0.8653240740740741 |
| observed_script | 20 | 1.0 | 1.0 |
| observed_llm | 74 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.0. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-178722.38, -44865.30] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
