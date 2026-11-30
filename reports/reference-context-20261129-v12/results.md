# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

28863 total trainable traces; 2463 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `e66907aa89db112544bcf0e4bbbc2badcc657226ff06526c052efb4bf9ab31ec`. Model: `trained-2d943a9be868f5e7`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 1151 / 60 |
| Actor macro-F1 | 0.9228 |
| Risk ROC-AUC | 0.8917799179596932 |
| Risk PR-AUC (average precision) | 0.852776841264503 |
| Risk Brier / log loss | 0.1107 / 0.3555 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 941339.49 | 0.0% |
| rules | 219677.27 | 0.1% |
| mandate_only | 632142.68 | 0.0% |
| risk_only | 55706.69 | 4.1% |
| combined | 146997.70 | 0.7% |
| behaviour_review | 223416.60 | 0.7% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 1151 | 0.9228149706040173 | 0.8917799179596932 |
| familiar | 1151 | 0.9228149706040173 | 0.8917799179596932 |
| unseen_configuration | 0 | unavailable | unavailable |
| hard_mode | 199 | 0.5270529935275081 | 0.9117156556180945 |
| simulated_trace | 960 | 0.9000950854593165 | 0.8360301787268078 |
| observed_script | 96 | 1.0 | 1.0 |
| observed_llm | 95 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.5270529935275081. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-122896.46, -16576.01] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
