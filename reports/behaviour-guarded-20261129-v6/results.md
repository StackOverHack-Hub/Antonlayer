# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

18089 total trainable traces; 1289 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `55646a0f55411ada91f2e19b8df74660347ded43efbbbb2e424228b0776419d7`. Model: `trained-5e111d3f4ed54f0b`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 1012 / 29 |
| Actor macro-F1 | 0.8119 |
| Risk ROC-AUC | 0.8236503535715399 |
| Risk PR-AUC (average precision) | 0.7744772713260546 |
| Risk Brier / log loss | 0.1433 / 0.4470 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 943641.21 | 0.0% |
| rules | 312487.78 | 0.1% |
| mandate_only | 822961.12 | 0.0% |
| risk_only | 68592.69 | 4.4% |
| combined | 216243.95 | 0.4% |
| behaviour_review | 243287.43 | 0.4% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 1012 | 0.8118837589897638 | 0.8236503535715399 |
| familiar | 512 | 0.9165071588115987 | 0.8253744697773066 |
| unseen_configuration | 500 | 0.7035211083762517 | 0.8250024283632831 |
| hard_mode | 400 | 0.5117485505035093 | 0.8114035087719298 |
| simulated_trace | 960 | 0.7961631879943392 | 0.8043217405474272 |
| observed_script | 20 | 1.0 | 1.0 |
| observed_llm | 32 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.5117485505035093. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-158510.89, -40896.50] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
