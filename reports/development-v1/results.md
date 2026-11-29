# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

1270 total trainable traces; 70 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `93aa967c345340cd518984347119d824eb47c6c1acf1fca6ec5c6b79a2f80dd9`. Model: `trained-287a0d6633d18242`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 256 / 12 |
| Actor macro-F1 | 0.6069 |
| Risk ROC-AUC | 0.8391859537110934 |
| Risk PR-AUC (average precision) | 0.7997590452445644 |
| Risk Brier / log loss | 0.1191 / 0.3882 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 698625.20 | 0.0% |
| rules | 200609.75 | 0.0% |
| mandate_only | 628038.16 | 0.0% |
| risk_only | 62672.55 | 3.4% |
| combined | 51623.42 | 3.4% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 256 | 0.6069223796574591 | 0.8391859537110934 |
| familiar | 128 | 0.8463888154609803 | 0.8815531258760864 |
| unseen_configuration | 128 | 0.27566807313642755 | 0.7977053140096618 |
| hard_mode | 99 | 0.019230769230769232 | 0.8539786710418376 |
| simulated_trace | 240 | 0.5712835576708559 | 0.8529679232804233 |
| observed_script | 4 | 1.0 | 0.25 |
| observed_llm | 12 | 1.0 | 0.18518518518518517 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-224364.77, -89181.01] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
