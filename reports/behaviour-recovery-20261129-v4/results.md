# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

7911 total trainable traces; 711 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `eea892ce07a957f3a618ef424ae05e378085f03d18a7a5fae1707de095860668`. Model: `trained-f9ce7afd498af89c`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 552 / 23 |
| Actor macro-F1 | 0.8225 |
| Risk ROC-AUC | 0.9020770577381046 |
| Risk PR-AUC (average precision) | 0.8555972753615162 |
| Risk Brier / log loss | 0.1087 / 0.3523 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 785439.87 | 0.0% |
| rules | 283246.30 | 0.0% |
| mandate_only | 650198.86 | 0.0% |
| risk_only | 53763.70 | 4.4% |
| combined | 48865.27 | 4.1% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 552 | 0.8225370295155768 | 0.9020770577381046 |
| familiar | 262 | 0.9372334168690734 | 0.8971497252747254 |
| unseen_configuration | 290 | 0.7181522485327813 | 0.9081543565566614 |
| hard_mode | 198 | 0.4905263157894737 | 0.8820754716981132 |
| simulated_trace | 480 | 0.7838997134413094 | 0.8716724537037037 |
| observed_script | 12 | 1.0 | 1.0 |
| observed_llm | 60 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.4905263157894737. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-321717.37, -142677.15] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
