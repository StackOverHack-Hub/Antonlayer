# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

1453 total trainable traces; 253 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `4770c3e02cfd853de4613b55e8b8c1967ececcd4378ed7d1fb95a94b89c89591`. Model: `trained-e39530bfe4cc5971`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 294 / 25 |
| Actor macro-F1 | 0.6506 |
| Risk ROC-AUC | 0.8339033539276257 |
| Risk PR-AUC (average precision) | 0.754557921659782 |
| Risk Brier / log loss | 0.1419 / 0.4357 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 1057382.24 | 0.0% |
| rules | 354489.01 | 0.0% |
| mandate_only | 983800.61 | 0.0% |
| risk_only | 86707.17 | 10.7% |
| combined | 77115.81 | 10.7% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 294 | 0.6505954809504381 | 0.8339033539276257 |
| familiar | 140 | 0.824040756079591 | 0.8160233918128654 |
| unseen_configuration | 154 | 0.393986737102394 | 0.8648648648648649 |
| hard_mode | 104 | 0.05625436757512229 | 0.8657196969696971 |
| simulated_trace | 240 | 0.5530924641491756 | 0.863781512605042 |
| observed_script | 16 | 1.0 | 0.828125 |
| observed_llm | 38 | 1.0 | 0.5714285714285714 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.05625436757512229. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-378471.20, -184641.49] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
