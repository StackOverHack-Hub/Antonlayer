# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

13051 total trainable traces; 1051 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `2d9c0bcfb2056e9a361084228f8604ce9c2d0dadad3ecafd6b22729fc797cf8e`. Model: `trained-941951803b35fcaf`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 1034 / 35 |
| Actor macro-F1 | 0.8114 |
| Risk ROC-AUC | 0.8603836625026171 |
| Risk PR-AUC (average precision) | 0.8146531565290216 |
| Risk Brier / log loss | 0.1265 / 0.4011 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 828821.48 | 0.0% |
| rules | 229527.21 | 0.1% |
| mandate_only | 719100.09 | 0.0% |
| risk_only | 61150.72 | 3.4% |
| combined | 158165.94 | 0.1% |
| behaviour_review | 187209.70 | 0.1% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 1034 | 0.8113920597658031 | 0.8603836625026171 |
| familiar | 511 | 0.9289774824658545 | 0.8680679628656508 |
| unseen_configuration | 523 | 0.6964882943143813 | 0.8525982388361004 |
| hard_mode | 392 | 0.43888421340353756 | 0.8313574778530486 |
| simulated_trace | 960 | 0.7850240995478855 | 0.8397747465899137 |
| observed_script | 20 | 1.0 | 1.0 |
| observed_llm | 54 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.43888421340353756. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-122714.60, -5632.89] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
