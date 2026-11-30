# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

27896 total trainable traces; 2456 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `18251ccb76663639937ffeb14b5eae809324796b26fc5d22929ad77cc624e8e2`. Model: `trained-bfcce08848c524b3`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 112 / 28 |
| Actor macro-F1 | 1.0000 |
| Risk ROC-AUC | 1.0 |
| Risk PR-AUC (average precision) | 1.0 |
| Risk Brier / log loss | 0.0000 / 0.0022 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 1312453.48 | 0.0% |
| rules | 1964.29 | 0.0% |
| mandate_only | 0.00 | 0.0% |
| risk_only | 0.00 | 0.0% |
| combined | 0.00 | 0.0% |
| behaviour_review | 404986.04 | 0.0% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 112 | 1.0 | 1.0 |
| familiar | 48 | 1.0 | 1.0 |
| unseen_configuration | 64 | 1.0 | 1.0 |
| hard_mode | 0 | unavailable | unavailable |
| simulated_trace | 0 | unavailable | unavailable |
| observed_script | 48 | 1.0 | 1.0 |
| observed_llm | 64 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Actor metrics use the behavioural three-class prediction. Verified-origin constraints are reported separately. Risk ranking includes explicitly marked diagnostic scores. Public risk-estimate coverage and calibration are reported separately in metrics.json; an abstention is not a fraud probability.

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: unavailable. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-3035.71, -892.86] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
