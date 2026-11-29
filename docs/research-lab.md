# Research Lab utilities

Open the app and select **Research lab** in the left navigation. The running trained preview is at `http://127.0.0.1:8002/#lab`. A fresh `make run` serves the same tools on port 8000.

## Collect sessions

Choose HTTP script, local LLM agent, or development simulation. Give each batch a new name. Set the seed and attempted session count. The LLM selector lists installed local Ollama models. Cloud inference is disabled.

For observed collectors, **Prior tasks before target** runs up to five earlier tasks through the same actor and session. The script makes actual API calls. The LLM makes actual tool choices for each task. Earlier payment proposals create session history without executing transfers. Each prior task must match its goal. A mismatch quarantines the whole session. The full prior-task audit is retained. This is proposal history, not a completed-payment ledger or a long-term customer history.

The job monitor shows the current stage, processed session counts, actual output, failures, and final outcome. A failed or cancelled job preserves its partial evidence. Use new names for retries. A single heavy job runs at a time across local app instances. Human task handoff can continue while a collector runs.

## Hand off human tasks

Use an opaque participant ID and a reference to written consent stored outside the repository. Tick the consent attestation only after obtaining consent. Create the task and give its link and fictional payment values to the participant.

The participant selects **Review payment** and stops. The collector sees recorded interaction counts and task readiness. **Attest human & save** confirms that the participant personally completed it. The app verifies the exact assigned payment and at least three client events. This software cannot prove human identity or valid consent. Automated UI tests must never be saved into a human research collection.

Tasks belong to the bank instance that created them. Jobs and experiment outputs are shared across local instances, but participant sessions remain in their bank database.

## Inspect and freeze data

The dataset inventory shows source counts, actor labels, quarantined attempts, read errors, and writer activity. Inventory counts are not a checksum verification. Select **Validate selected** to check the raw records.

**Inspect** opens sample labels and attack configuration. **Trace & features** verifies that sample's checksums and shows its event prefix, extracted features, historical authority snapshot, public keys, and tool audit. Private signing keys are not exported.

Select the intended batches and give the release a new name. **Freeze release** joins related groups and reserves `invoice-note-v2` for test. Labels remain separate. Duplicate sessions or renamed copies are rejected. Mixing old and revised simulations with the same session IDs fails instead of inflating counts.

The release table shows train, validation-calibration, validation-selection, and test counts. Simulation does not increase the observed-data gate. The current gate requires 1,000 observed sessions and 50 consented humans.

## Run an experiment

Select a frozen release, enter a new run name, and choose the measured handler-call count. Select **Train & evaluate**. Fixed candidates train only on train. Separate validation groups calibrate risk and select the models. The final test opens after selection.

The job exports model weights, selection evidence, predictions, source/configuration slices, confusion and calibration plots, grouped intervals, five cost policies, and latency. Use 10,000 calls for the full benchmark. The 100-call option is a software check, not the full latency gate.

Use a new locked test release when changing features or model choices after reading results. Reproducing unchanged code on an existing release is allowed. The utilities do not turn repeated test inspection into an untouched holdout.

## Inspect results

The experiment ledger puts runs beside their dataset hashes. Different datasets are not a controlled comparison. The inspector supports familiar, unseen, hard-mode, and source slices. An empty slice shows no score. An AUC with one outcome is undefined.

Inspect actor confusion, class recall, risk reliability, bin counts, matrix costs, and legitimate friction. Latency is shown separately for each input size; a good aggregate does not hide a slow maximum-size slice. Diagnostic disagreement filters use a 0.5 risk threshold only for inspection. They do not change the payment policy.

Download the experiment ZIP or predictions CSV. The ZIP contains allowlisted model and report files. Existing reports and frozen releases are preserved.

The **Active scorer** control switches between rules and a verified model bundle for this server process. The workbench requires a new payment review after a model change. A restart returns to the model configured at server startup.

## Implementation and validation

The interface extends the existing green ledger design with a numbered research workflow, restrained tables, and a live execution log. It uses the existing DM Sans and IBM Plex Mono fonts. Its design assessment is impact 4, fit 5, feasibility 5, performance 4, consistency risk 3: DFII 15.

`backend/lab.py` provides the local API and job controller. `scripts/lab_worker.py` dispatches fixed Python operations without a shell. Job state and logs persist in `.antonlayer/lab/jobs/`. A process lock prevents overlapping heavy jobs. Workers continue if the page closes or the API restarts. Cancellation signals only the recorded research worker. Raw writers and frozen outputs retain their existing integrity checks.

The API limits research operations to local application origins and uses constrained names and artifact allowlists. It has no production authentication. Keep it bound to localhost.

## Task approval comparisons

Observed script and LLM collection now approve each exact task before the actor reads its invoice. Each actual prior task receives a separate approval. The model tool allowlist cannot approve tasks. Failed attempts stay in quarantine.

For a study with `study-analysis.json`, the result inspector shows previous and revised risk AUC and legitimate block rates on the same fresh test. It includes a comparison chart and the interpretation report. The experiment ZIP includes the comparison predictions, study analysis, chart and evidence hashes. Use the report ablations to separate learned risk from hard task controls.
