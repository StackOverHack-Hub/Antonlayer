# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

28791 total trainable traces; 2391 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `ad74a4d33a06b0a2bd78270b03b9abfaebfdb70095e78238f2b3bdb1b87f727c`. Model: `trained-e38e39ade22aa380`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 1151 / 58 |
| Actor macro-F1 | 0.9192 |
| Risk ROC-AUC | 0.8843911076825974 |
| Risk PR-AUC (average precision) | 0.8504761538390695 |
| Risk Brier / log loss | 0.1147 / 0.3657 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 886844.27 | 0.0% |
| rules | 205393.93 | 0.1% |
| mandate_only | 600319.91 | 0.0% |
| risk_only | 59306.58 | 3.9% |
| combined | 151598.75 | 0.5% |
| behaviour_review | 224524.57 | 0.5% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 1151 | 0.9192302105843542 | 0.8843911076825974 |
| familiar | 1151 | 0.9192302105843542 | 0.8843911076825974 |
| unseen_configuration | 0 | unavailable | unavailable |
| hard_mode | 185 | 0.48869208594609054 | 0.797869850187266 |
| simulated_trace | 960 | 0.8963041707262028 | 0.8271977316442959 |
| observed_script | 96 | 1.0 | 1.0 |
| observed_llm | 95 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.48869208594609054. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-100239.47, -9535.78] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
