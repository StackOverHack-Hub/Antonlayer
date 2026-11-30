# Preparation timing and actor models

The `event-prefix-joint-v4` contract adds measured payment preparation phases. The confirmation policy stays at `approval-review-v0.3`.

A phase contains the events before a payment proposal. It ends at that proposal. The model compares the current duration, final decision gap, event count, and input count with prior phases. It uses ratios, deviations, and prior variation. It does not read task goals, notes, actor labels, client channels, signatures, or collection IDs.

Temporal risk needs two measured prior phases and a measured current phase. Consecutive historical payment records do not meet this condition. Inputs outside this support keep the exact previous risk model. This prevents a new model trained on instrumented workflows from changing unrelated sessions.

The actor candidates use event features alone or event features with payment history and phase features. All reported model labels use raw argmax. The serving path can also use verified delegation evidence. The report shows this path separately.

## Training and selection

The Research Lab freeze form has a model input selector. Select payment preparation timing to freeze a joint feature release. Mark every previously inspected collection as training only. Use new scenario groups for calibration, selection, and test. The API field is `feature_contract: "event-prefix-joint-v4"`.

An experiment reads train, validation calibration, and validation selection. Training cannot open the test files. It fits the model on train. It fits sigmoid calibration on validation calibration. It selects candidates on validation selection. The test opens after the final bundle is written.

The actor candidates include the fixed previous model, random forests, and extra trees. Both new ensembles use 96 trees, depth 10, and a minimum leaf size of 10. Selection requires at least 99% human-proxy recall and 99% observed-agent automation recall. It maximizes hard-mode F1 within 0.03 overall F1 of the best eligible model.

Risk candidates use logistic regression, random forests, and extra trees. They compare payment features, phase features, and both. Training scopes include observed agents together and LLM agents alone. A temporal candidate must improve supported LLM validation AUC by at least 0.02. Its mean validation log loss across workflow profiles must be within 0.02 of the previous model. The previous model remains a candidate.

The diagnostic metadata model is a separate export. It does not supply features to the selected actor or risk model. The event-only actor and payment-only risk ablations use the same data as the selected models.

## Model gains and policy effects

`baseline_behaviour` and `new_behaviour` compare raw probabilities and actor labels on the same test. Their `risk_only` actions use the same loss matrix.

`baseline_review` and `new_review` apply the same confirmation policy to those probabilities. These rows measure an action effect. Confirmation does not improve risk AUC. A signed task provides goal and authority information. The `new_full` row shows that path separately.

Use the paired group-bootstrap intervals when assessing gains. A point estimate with an interval that crosses zero does not establish an improvement. Keep null AUC values for slices with only one risk outcome.

## Limits

The hard-mode simulator deliberately gives agents human-like behaviour. Script and LLM identities can have the same observable distribution. No passive classifier can recover hidden implementation identity reliably from identical traces. Payment features can detect fraud patterns. The report separates benign and compromised hard-mode cases to expose this confound.

Timing depends on prompt length, model speed, and host load. A longer injected note can change timing even when the agent resists it. The report includes resisted injection controls and an equalized timing diagnostic. Neither validates another model, host, or production workload.

Human labels in this study are simulation proxies. They do not validate real-human safety. The fictional bank loss matrix does not measure actual bank losses.

The v7 protocol, integration amendment, analysis specification, source archive, frozen release, model bundle, and comparison report preserve the study. Published v3 through v6 releases remain unchanged.

The v7 model study preserves the original implementation at the root of its source archive. A later speed optimization is under `post-evaluation-performance`. It reads history directly for confirmation. All four actions match the original function on all 23,337 records. The model weights and confirmation rules stay unchanged. The documented latency target is p95 below 100 ms. The report retains both measurement runs.
