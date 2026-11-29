# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

366 total trainable traces; 6 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `e8a84f5ef1de3634b54d65143c83576a6e6b26af4be4d07d4b8d724addcf50ac`. Model: `trained-fe374ab5c2ffea09`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 90 / 3 |
| Actor macro-F1 | 0.6342 |
| Risk ROC-AUC | 0.8066704352741662 |
| Risk PR-AUC (average precision) | 0.7875025315244191 |
| Risk Brier / log loss | 0.1341 / 0.4416 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 598014.78 | 0.0% |
| rules | 203186.77 | 0.0% |
| mandate_only | 549394.89 | 0.0% |
| risk_only | 51218.13 | 1.6% |
| combined | 39674.78 | 1.6% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 90 | 0.6342144782789628 | 0.8066704352741662 |
| familiar | 60 | 0.8045315904139434 | 0.8192918192918193 |
| unseen_configuration | 30 | 0.15384615384615385 | 0.7897727272727273 |
| hard_mode | 32 | 0.05263157894736842 | 0.7539682539682541 |
| simulated_trace | 90 | 0.6342144782789628 | 0.8066704352741662 |
| observed_script | 0 | unavailable | unavailable |
| observed_llm | 0 | unavailable | unavailable |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.05263157894736842. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-358683.20, -64797.97] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
