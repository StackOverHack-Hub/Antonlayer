# Passive sequence models and approval retention

This study tests ordered payment telemetry against the active v13 model. It also fixes repeated approval after rescoring. Model results and approval results use separate controls.

## Passive inputs

The new feature contract adds the first and last six event gaps in a payment stage. It adds the last six event types, event transitions, changes from prior stages, read timing, and the direction of an amount change. Existing preparation features remain available.

The passive vector does not read invoice fields, control-channel claims, agent identifiers, credentials, audit goals, or collection labels. Training uses labels to fit the models. Labels do not enter inference inputs.

The risk experiment compares the existing summary features and the sequence features on the same development data. Candidates can replace the observed-workflow risk head or use a parent score floor. The active parent remains eligible. Traces outside that workflow retain the parent risk score. A frozen copy of the parent actor keeps risk routing independent of an actor refit.

Calibration and model selection use separate roles. Selection must preserve true-positive counts and must not add false flags, raw holds plus blocks, or blocks in the all-observed, LLM, and LLM-history slices. Actor selection must preserve human-proxy and observed-agent recall. A separate head uses verified task goals.

The fresh test stays closed until fitting and selection finish. The preceding release's opened test is excluded. The source snapshot, local model digest, cohort plan, split memberships, and model checksum provide the experiment record. Test outcomes do not change the trained model.

## Actor limits

The simulator gives benign hard-mode agents the same passive event distribution as human proxies. More features cannot recover information that the trace does not contain. The study tests actor candidates but preserves the parent when selection guards fail.

The report shows hard-mode detections together with human false automation flags. Signed delegation remains an independent credential result. An unresolved estimate does not count as a correct actor detection. All human figures are simulation proxies. There are no consented human participants in this study.

## Approval retention

The previous scoring route cleared a pending payment's approval every time it ran. A principal could approve the payment, request a new score, and then have to approve the same payment again.

The route now retains the approval only when all bindings remain current:

- The transaction digest matches the stored payment and both decisions.
- The original decision has not expired.
- The authority state, model, and policy versions match.
- Both decisions require step-up, and the current mandate is valid or not applicable.

Rescoring cannot extend the original approval expiry. A changed payment, expired approval, changed authority state, or changed model or policy requires a new confirmation. Execution still checks authority, balance, replay state, and idempotency.

The initial review policy remains v0.5. The fix removes a repeated approval in an already-approved workflow. It does not waive an initial missing-goal review. A paired live check uses identical v13 weights in both code versions. It records approval events and ledger results separately from model accuracy.

## Reproduce

Use a new run name to preserve existing evidence.

```sh
make reproduce DATASET=data/releases/passive-sequence-20261130-v15 RUN=passive-sequence-reproduction-v1
```

The registered plan is in [the protocol](../data/collection-protocols/passive-sequence-20261130-v15.json). The analysis implementation was recorded before test collection. All inference uses the installed local Qwen model. No paid or cloud inference is used.
