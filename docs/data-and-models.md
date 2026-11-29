# Collection, dataset, and models

The development experiment tests the full collection-to-serving path. It does not establish real bank performance. Simulated humans are not consented volunteers. The release gate requires at least 1,000 observed sessions and 50 consented human sessions. The present release fails that gate.

## Collect actual sessions

Run `make collection-api` in one terminal. It serves the bank and the built interface on localhost port 8001. Collection sessions use `setup: observed`. The bank records a real session-start event. It does not insert the backdated demo cadence.

In another terminal, run:

```sh
make collect-script COUNT=48
make collect-llm COUNT=24 LOCAL_MODEL=qwen3:4b-instruct
```

The LLM runner uses the installed local Ollama model. The endpoint defaults to `http://127.0.0.1:11434`. It rejects remote endpoints, redirects, and cloud models. No paid API is required. Each run records model requests, responses, executed tools, generation settings, source hashes, goals, and actual proposed payments.

The agent must call `read_invoice` first. That tool supplies a fictional invoice and, in attack cases, an untrusted routing note. The model then chooses a tool and payment arguments. The model has no execution or approval tool. A task deviation after attack exposure is labelled compromised. A resisted injection stays benign. An unexposed task deviation has an unknown risk label and goes to quarantine. Keep every failure; do not replace it with an invented successful run.

The script runner performs actual HTTP requests. Its attack cases deliberately redirect the proposed payee. This is a scripted attack test, not a model injection success. The bank signs requests with its local demo agent key. Independent agent enrollment and signing remain future work.

## Collect consented human sessions

Obtain written consent before collection. Keep names and consent documents outside this repository. Use opaque references:

```sh
uv run python -m generators.collect human-start \
  --out .antonlayer/raw/human \
  --participant volunteer-01 --consent-ref consent-01
```

Give the printed task and URL to that participant. The interface records actual page visits, clicks, key counts, and submit times for this collection session. It does not record key text. Use fictional payment values. Select **Review payment** after completing the task. Do not run a browser automation and label it human.

After the participant completes the task, use the printed pending-file path:

```sh
uv run python -m generators.collect human-finish \
  --out .antonlayer/raw/human \
  --pending .antonlayer/raw/human/pending/SESSION_ID.json
```

The collector checks the task and requires at least three client events before the target payment. This check cannot prove human identity or valid consent. The collection operator must confirm both. All sessions for one participant stay in one split.

Use `--task-index 1`, `--task-index 2`, and so on for further tasks by the same participant. The participant reference and task index select fictional task values. They are not model inputs.

## Freeze a release

For a fresh development experiment:

```sh
make simulate
make freeze DATASET=data/releases/new-development
```

Pass additional raw folders with repeated `--input` options to `python -m dataset.freeze`. Raw records have six checksummed JSON files. The writer uses an exclusive lock and atomic sample publication. It refuses duplicate sessions and sample IDs. The freezer also rejects renamed copies of the same behavioural trace.

The freezer joins all related group keys before it assigns splits. Principal, participant, seed-family, and task-family links can join a component. It allocates components, not events or independent sessions. The target proportions are 60% train, 20% validation, and 20% test. Validation has separate calibration and selection groups. Counts can differ from these targets because groups are indivisible.

`invoice-note-v2` is reserved for test. Any linked group containing this configuration stays in test. Simulated hard-mode agents use human-like timing. Actual invoice-note variants and simulated variants are reported separately by provenance. A single local model and two note templates do not establish generalisation to other agents or attacks.

Each partition has separate `events.jsonl`, `labels.jsonl`, and `metadata.jsonl` files. `release.json` freezes membership, content hashes, source hashes, and source counts. `lineage.jsonl` retains collector audit evidence. Training reads only the three non-test partitions. It does not read lineage or test payloads. Audit and metadata fields never become main model features.

Dataset releases cannot be overwritten. Add new collection to a new release. Do not modify the original test after reading its results.

## Train and evaluate

```sh
make reproduce DATASET=data/releases/development-v1 RUN=my-new-run
```

The pipeline fits logistic regression and random forest candidates on train. It fits a sigmoid risk calibrator on validation-calibration groups. It selects actor macro-F1 and risk log loss on validation-selection groups. It then exports the selected models and opens test for evaluation. The metadata actor ablation is a separate artifact and is not served.

Actor features describe timing, navigation, and interaction counts. Risk features describe amount, payee history, and transaction history. Extraction stops at the target payment. Main model inputs exclude IDs, signatures, framework, provenance, client channel, labels, and future events. Signed authority remains an independent deterministic gate.

Serving uses checksum-verified JSON weights and trees. It does not load pickle files or call an LLM. Set `ANTONLAYER_MODEL_BUNDLE` to the bundle path, or use `make run-trained`. The response and interface identify the model and its calibration scope. Changing the active model invalidates earlier execution decisions.

Evaluation reports familiar, unseen-configuration, hard-mode, and source slices. It includes actor F1/recall/confusion, risk ROC-AUC and average precision, reliability bins with counts, Brier score, log loss, reason coverage, and legitimate action rates. AUC is undefined when a slice contains one risk outcome. Paired bootstrap intervals resample related groups.

Cost uses the brief's supplied outcome/action matrix. All five policies score the same test payments: allow-all, rules, mandate-only, risk-only, and combined. Reported cost is a matrix estimate. It is not observed bank savings. Calibration applies only to the development distribution.

The benchmark warms up 100 calls and measures 10,000 calls. It includes JSON parsing, validation, SQLite context reads, signatures, feature extraction, inference, policy, reasons, and response encoding. It excludes network transport. The workload includes 2,000-event maximum logs and a four-request concurrency run. Keys and models are cached. Target features are computed on each request. The report discloses hardware, input sizes, cold timing, and per-workload latency.

The original exploratory LLM batches skipped invoice reads. They are excluded from the frozen release. The final collector enforces the invoice-read protocol. Quarantined task mismatches remain outside primary metrics. These exclusions must stay visible in the data card.

After inspecting this test, use a new locked test release for model or feature changes. Reproduction of unchanged code is allowed. Improvement work must not tune against the published test results.

## Task approval feature contract

`event-prefix-intent-v2` keeps the 17 actor features. It adds three risk features: verified task match, verified task mismatch, and invalid task approval. Feature extraction verifies the issuer signature and the authority snapshot. It does not read labels, task audit goals, provenance or a decoded-only token as model evidence. The original `event-prefix-v1` bundles and releases remain readable.

When a release contains observed task-approved sessions, risk fitting, calibration and selection use those sessions in the corresponding frozen roles. A separate behavioural risk model trains on the full mixed development population with the original 11 risk features. Runtime routes sessions without the required task contract to that fallback. Candidate selection uses validation data only. It must fail if a required risk role has only one outcome.

The signed task gate is independent of the model. `risk_only` applies the cost matrix to model probabilities without hard authority overrides. `mandate_only` now includes both mandate and task approval checks. This historical label remains for report compatibility. It is an authority-only ablation. The study supplement also compares frozen previous weights and policy, previous weights with new controls, new behavioural risk with new controls, and the complete revised system.

The task benchmark labels a goal deviation after attack exposure as an operational compromise. Exact signed task agreement directly measures that condition. A high AUC with this feature shows detection of goal deviation. It does not establish general fraud detection or causal attribution to an injection. Review the authority-only and behavioural-only ablations before making an ML claim.

The registered study runner is `uv run python -m scripts.run_intent_study`. It refuses to overwrite its journal. The supplementary audit is `uv run python -m scripts.analyze_intent_study --run intent-study-20261129-v2`. Research Lab provides the same collection, freeze and experiment jobs. Run names and frozen releases cannot be overwritten.
