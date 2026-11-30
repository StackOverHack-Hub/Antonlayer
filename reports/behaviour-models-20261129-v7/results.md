# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

23337 total trainable traces; 1737 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `b30f1c51c875b9b08cec3430bf71b82739989f94c0d974b486f07918c804c331`. Model: `trained-40d3b3dd68b93256`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 1060 / 41 |
| Actor macro-F1 | 0.8050 |
| Risk ROC-AUC | 0.8327927491674243 |
| Risk PR-AUC (average precision) | 0.7729135242700481 |
| Risk Brier / log loss | 0.1258 / 0.3999 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 734074.39 | 0.0% |
| rules | 277426.20 | 0.1% |
| mandate_only | 643979.85 | 0.0% |
| risk_only | 67785.37 | 4.2% |
| combined | 164889.70 | 0.9% |
| behaviour_review | 185532.82 | 0.9% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 1060 | 0.8049591422406762 | 0.8327927491674243 |
| familiar | 512 | 0.9336339118338411 | 0.8209270805096232 |
| unseen_configuration | 548 | 0.6745370663255145 | 0.8414861205145564 |
| hard_mode | 378 | 0.4355983772819473 | 0.8103074353037718 |
| simulated_trace | 960 | 0.7770229407750899 | 0.8008016588296761 |
| observed_script | 20 | 1.0 | 1.0 |
| observed_llm | 80 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.4355983772819473. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-159987.37, -61268.19] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
