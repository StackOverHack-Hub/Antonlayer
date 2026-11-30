# Frozen development evaluation

Data scope: **development_mixed**. Competition data gate: **False**.

5198 total trainable traces; 398 observed runs; 0 consented human sessions.

Simulated actor archetypes are not observed human/LLM sessions. These results do not establish bank performance or satisfy missing collection requirements.

Dataset hash: `d07386326301fe20e686f1076522533446da6a6e6612171dc9f406fe45a57485`. Model: `trained-f0d9accc6eb528e2`.

| Frozen test metric | Value |
| --- | --- |
| Sessions / groups | 1044 / 38 |
| Actor macro-F1 | 0.7984 |
| Risk ROC-AUC | 0.563415026429267 |
| Risk PR-AUC (average precision) | 0.4505860399950394 |
| Risk Brier / log loss | 0.2870 / 0.7595 |
| Reason coverage | 100.0% |

| Policy | Matrix cost / 1,000 sessions (INR) | Legitimate block rate |
| --- | --- | --- |
| allow_all | 758992.08 | 0.0% |
| rules | 257963.05 | 0.0% |
| mandate_only | 625485.69 | 0.0% |
| risk_only | 119969.91 | 12.2% |
| combined | 115557.43 | 12.2% |

## Test slices

| Slice | Sessions | Actor macro-F1 | Risk ROC-AUC |
| --- | --- | --- | --- |
| all | 1044 | 0.798364688922541 | 0.563415026429267 |
| familiar | 515 | 0.9172298050760516 | 0.5582481102712317 |
| unseen_configuration | 529 | 0.6287458030309616 | 0.5657655732450049 |
| hard_mode | 404 | 0.4182027649769585 | 0.49216469120399253 |
| simulated_trace | 960 | 0.7748029475707462 | 0.4768548420701726 |
| observed_script | 24 | 1.0 | 1.0 |
| observed_llm | 60 | 1.0 | 1.0 |
| consented_human | 0 | unavailable | unavailable |

## Interpretation

Read the source and hard-mode slices before using the aggregate score. Most test records are simulated. The small observed-agent slices cannot establish real-world risk ranking. No real-human test exists in this release.

Hard-mode actor macro-F1: 0.4182027649769585. Low performance here indicates sensitivity to timing/navigation mimicry. A strong familiar-configuration score does not resolve this limitation.

The combined policy has lower matrix cost than rules in this development test.

95% paired group-bootstrap cost difference versus rules: [-220980.40, -82664.95] INR per 1,000 sessions.

The metadata actor ablation is reported separately because client channels can expose generator shortcuts. The deployed model excludes these fields. AUC is undefined in a slice with only one risk outcome. Calibration is fitted only on the frozen validation-calibration groups. Test labels were opened after model selection.

Expected costs use the supplied loss matrix, including its assumed step-up/hold residual losses. They are not observed fraud savings. Repeated inspection of this test set must not be followed by tuning and reuse as an untouched test. A changed experiment requires a new declared holdout.

![Evaluation plots](evaluation.png)
