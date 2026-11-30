# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

28888 total trainable traces; 2488 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `b72baf5554dc6861367f710090fb984ddc69225f61f969dcc28ebcf4eb9967e3`. Model: `trained-bfcce08848c524b3`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 1104 / 52 |
| Actor macro-F1 | 0.9213 |
| Risk ROC-AUC | 0.8864240547167377 |
| Risk PR-AUC (average precision) | 0.8501423250093918 |
| Risk Brier / log loss | 0.1202 / 0.3778 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 779721.34 | 0.0% |
| rules | 219648.67 | 0.1% |
| mandate_only | 543392.87 | 0.0% |
| risk_only | 62679.67 | 4.9% |
| combined | 175028.73 | 0.0% |
| behaviour_review | 177725.89 | 0.5% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 1104 | 0.9212773843651253 | 0.8864240547167377 |
| familiar | 1104 | 0.9212773843651253 | 0.8864240547167377 |
| unseen_configuration | 0 | unavailable | unavailable |
| hard_mode | 180 | 0.49776785714285715 | 0.8434399801587301 |
| simulated_trace | 960 | 0.9042965378857198 | 0.843566382782069 |
| observed_script | 48 | 1.0 | 1.0 |
| observed_llm | 96 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.49776785714285715. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-80211.80, -5783.14] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
