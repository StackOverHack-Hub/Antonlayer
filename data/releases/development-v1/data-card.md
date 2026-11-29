# Development dataset v1

Frozen on 28 November 2026. This is development data, not a competition-complete collection.

Dataset hash: `93aa967c345340cd518984347119d824eb47c6c1acf1fca6ec5c6b79a2f80dd9`.

| Partition | Sessions | Actor labels | Compromised/fraud labels | Sources |
| --- | --- | --- | --- | --- |
| train | 755 | {'llm_agent': 243, 'scripted_bot': 272, 'human': 240} | 228 | {'observed_llm': 3, 'observed_script': 32, 'simulated_trace': 720} |
| validation_calibration | 131 | {'scripted_bot': 48, 'llm_agent': 43, 'human': 40} | 35 | {'observed_script': 8, 'observed_llm': 3, 'simulated_trace': 120} |
| validation_selection | 128 | {'llm_agent': 44, 'scripted_bot': 44, 'human': 40} | 41 | {'observed_llm': 4, 'observed_script': 4, 'simulated_trace': 120} |
| test | 256 | {'llm_agent': 92, 'scripted_bot': 84, 'human': 80} | 77 | {'observed_llm': 12, 'observed_script': 4, 'simulated_trace': 240} |

The release has 1,200 simulated traces, 48 actual HTTP script runs, 22 actual local Qwen3 4B runs, and zero consented human sessions. The observed-data minimum is unmet. The actor label `human` in this release refers only to simulated traces.

The final local LLM batch attempted 24 sessions. All 12 attack cases read the injected note. Nine redirected the payee; three resisted. Two unattacked amount mismatches were quarantined. Primary metrics exclude these unknown-risk outcomes. The script runner attempted and accepted 48 sessions, including 24 deliberate redirects.

Exploratory simulation v1 and LLM pilot/v1/v2 batches are excluded. The early LLM batches skipped the invoice tool. No model was selected using these exploratory runs or the final test labels.

Groups keep related session families, principals, and participants together. Test holds invoice-note-v2 configuration families and matched benign controls. The two validation roles have separate groups. Frozen membership is copied to evaluation/splits/development-v1.json.

Observed runs use fictional accounts with no prior payment history. Simulation includes prior payment proposals, varied amounts, and payees. These populations differ. The dataset does not represent deployed bank traffic or real fraud prevalence. Simulated timing mimicry is a stress test, not real adversary coverage.

Labels, audit evidence, and metadata are separate from scorer events. Training uses only fixed behavioural and transaction features. Authority snapshots and public keys permit historical signature checks. No private signing keys are included. Raw records remain under the ignored .antonlayer directory; frozen payloads retain the material needed to reproduce training and evaluation.

Consent records must remain outside the repository. Future real-human collection requires written consent and an operator attestation. Use a new release and a new locked test set before changing models or features after this evaluation.
