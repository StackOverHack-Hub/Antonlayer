# Frozen local-study dataset

Release: `local-study-20261129-v1`. Hash: `4770c3e02cfd853de4613b55e8b8c1967ececcd4378ed7d1fb95a94b89c89591`.

Sources: {'observed_llm': 109, 'observed_script': 144, 'simulated_trace': 1200}. Observed human sessions: 0.

All accepted records were collected or simulated for the fixed protocol in this study. Earlier release sessions were excluded. Failed task executions are retained in raw quarantine. Human-class simulations are not volunteer sessions. Train/calibration/selection/test groups and all file hashes were frozen before fitting.

| Partition | Sessions | Groups | Sources |
| --- | --- | --- | --- |
| train | 871 | 64 | {'observed_llm': 55, 'observed_script': 96, 'simulated_trace': 720} |
| validation_calibration | 145 | 11 | {'observed_script': 16, 'observed_llm': 9, 'simulated_trace': 120} |
| validation_selection | 143 | 11 | {'observed_llm': 7, 'observed_script': 16, 'simulated_trace': 120} |
| test | 294 | 25 | {'observed_llm': 38, 'observed_script': 16, 'simulated_trace': 240} |

The reserved invoice-note-v2 configuration appears only in test. It is unseen during this fit, but was used by older development studies. This is not a newly invented attack family. Calibration describes the mixed development population. This dataset does not represent real customer or fraud prevalence.
