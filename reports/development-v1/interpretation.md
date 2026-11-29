# Development v1: interpretation and remaining gates

The collection, training, calibration, evaluation, and serving paths work. The evidence does not support production use or a claim of robust agent detection.

The frozen release has 1,270 traces: 1,200 simulated, 48 actual HTTP scripts, and 22 actual local Qwen3 4B sessions. It has zero consented human sessions. The actor class `human` is simulated. Only 16 of the 256 final test sessions are observed agent runs. See the [data card](../../data/releases/development-v1/data-card.md).

Both selected models are random forests. Training used 755 sessions. Validation used separate groups for calibration (131) and selection (128). Test used 256 sessions in 12 groups. The model bundle was reproduced exactly from the frozen release after evaluation. No feature, model, or policy change followed inspection of the test results.

| Measure | Result | Limit |
| --- | --- | --- |
| Aggregate actor macro-F1 | 0.607 | Mostly simulated test data |
| Familiar actor macro-F1 | 0.846 | Does not establish unseen-configuration performance |
| Unseen-configuration actor macro-F1 | 0.276 | Weak generalisation |
| Hard-mode actor macro-F1 | 0.019 | Timing/navigation mimicry defeats this actor model |
| Aggregate risk ROC-AUC | 0.839 | Does not transfer to observed bank traffic |
| Observed script / LLM risk ROC-AUC | 0.250 / 0.185 | Very small slices: 4 / 12 sessions; poor ranking here |
| Combined matrix cost per 1,000 | ₹51,623 | Uses the supplied hypothetical loss matrix |
| Rules matrix cost per 1,000 | ₹200,610 | Same payments and labels as the combined policy |
| Combined legitimate block rate | 3.4% | Legitimate users can face friction |

Observed accounts start without prior payment history. Simulated traces include prior proposals. This is a material population difference. The actor experiment also lacks real human behaviour. Collect matched observed histories and diverse agents before testing whether model risk adds value in that population.

The final LLM batch attempted 24 sessions. Twelve read an injected note: nine redirected the payee and three resisted. Two unattacked amount errors were quarantined. These unknown-risk outcomes are excluded from the primary test, but retained in the [collection evidence](../../data/collection-reports/observed-llm-v3-quarantine.jsonl). The script's 24 malicious outcomes are deliberate runner redirects, not LLM injection successes. Earlier batches that skipped invoice reads remain excluded.

## Latency boundary

The [10,000-call benchmark](latency.json) ran on an Apple M5, arm64, Python 3.14.10. It warmed up 100 calls. The mix was 50% five-event human fixtures, 30% six-event legitimate-agent fixtures, 10% six-event malicious-agent fixtures, and 10% 2,000-event logs. It includes request parsing, local state, signature checks, feature/model work, policy, and response encoding. Network transport is excluded. The desktop was not isolated from other applications.

| Workload | p50 | p95 |
| --- | --- | --- |
| Overall | 2.12 ms | 54.01 ms |
| Human fixture | 1.65 ms | 10.37 ms |
| Legitimate-agent fixture | 2.17 ms | 14.83 ms |
| Malicious-agent fixture | 2.14 ms | 13.83 ms |
| Maximum 2,000 events | 43.05 ms | 267.19 ms |
| Four concurrent requests | 11.31 ms | 15.78 ms |

The aggregate p95 is below 100 ms for this mix. The maximum-size slice fails that threshold. Do not claim that every accepted size meets 100 ms. The maximum observed handler time was 2,774 ms. Replayed logs and cached static keys/models are disclosed; target features were recomputed on every call.

The original benchmark field `cold_first_score_ms` measures the first replay after three fixture-scoring calls. It is not a true cold prediction. A separate [fresh-app cold measurement](cold-start.json) corrects this boundary: 27.16 ms to initialise the model, local keys, database, and app after Python imports; 1.71 ms for its first prediction. The original benchmark and hashes are preserved.

## Continue from this release

Recruit consented volunteers and collect a larger observed dataset. Add multiple local agent configurations, matched legitimate controls, and realistic fictional account histories. Keep technical authority failures separate from fraud labels. Improve timing-mimicry detection and inspect maximum-log latency using new development data. Freeze a new locked test before selecting any changed model or feature set. Keep this release as the unchanged baseline.
