# Behavioural models and verified delegation

The v3 study targets hard-mode actor errors and behaviour-only payment risk. It preserves the old simulation generator and collects new local-model and HTTP sessions. The registered protocol is `data/collection-protocols/behaviour-study-20261129-v3.json`.

## Actor estimates

The behavioural model uses event order, cadence shape, repeated transitions, contiguous event runs and prior-proposal count. It excludes IDs, client channel, signature tokens, actor labels and collection metadata. Training compares logistic and forest candidates with hard-mode example weights of 1, 2 and 4.

Selection maximizes hard-mode validation F1. An eligible candidate must retain at least 90% human-proxy recall. Its overall validation F1 must remain within 0.02 of the best unweighted candidate. If no candidate passes, training uses that unweighted reference. Human proxies are generated traces. This limit does not establish real-human performance.

Serving also verifies delegation. A fresh, valid registered-agent request can constrain the operational actor estimate to the two agent classes. This step uses cryptographic evidence after model inference. It does not prove the producer of the full session, hidden automation, or the agent implementation type. The local bank still provides mock enrollment and signing.

The response separates the results:

- `behavioral_agent_class`: the raw behavioural prediction.
- `agent_class`: the operational estimate after any delegation constraint.
- `actor_evidence`: `behavioral` or `verified_agent_request`.
- `actor_uncertain`: remains true when the delegation constraint contradicts a raw human prediction.

Read both behavioural and assisted F1. In the synthetic benchmark, agent-labelled targets receive signed requests. Assisted performance therefore tests that credential setup. Proposal-count features can also exploit the simulator's history distributions. Neither result establishes covert-agent or real-human detection.

## Behaviour-only risk

The fallback risk model uses payment and proposal history. New features describe robust amount deviation, recent amounts, recipient frequency, recipient concentration, payee changes and category repetition. Its feature contract excludes signed task agreement, mandates, keys, actor labels and provenance.

Candidate fits use either mixed training data or observed task sessions. Risk calibration uses the separate observed calibration groups. Selection averages log loss across independent random tasks and recurring workflows. This prevents the larger, easier workflow from silently determining the validation objective.

A separate task-aware risk model and the deterministic task gate remain available. The behaviour-only comparison invokes the fallback without authority context. Token-erasure checks verify that its output stays unchanged. The result report also includes models retrained on the same data with the older feature sets.

## Collection controls

The independent-task cohort retains the original numeric tool and random goals. Recurring workflows use two actual prior proposals. They include legitimate recipient changes and amount increases. Both controls and attacks contain these changes. Their audit flags are not model features. Proposal history does not mean that transfers settled.

The invoice-reference tool accepts `payee_id` and `invoice_ref`. The model must first read the invoice. The runner resolves the amount from that observed invoice result. The tool audit stores the original model arguments, resolved arguments, API result, requests, responses and checksums. It does not replace a wrong numeric argument. Numeric transcription is absent from this tool contract.

The study collects matched numeric/reference scenarios with the same seeds and task indices. Their related families stay in one split. Every failure remains in quarantine. Compare acceptance over all attempted scenarios, not only successful records. A better acceptance rate shows a tool-interface effect; it does not show better numeric reasoning.

Example collection through the existing CLI:

```sh
uv run python -m generators.collect llm \
  --out .antonlayer/raw/new-recurring-run \
  --count 24 --seed 411 --history-tasks 2 \
  --workflow-profile recurring --tool-contract invoice_reference \
  --model qwen3:4b-instruct
```

Research Lab exposes the same workflow and tool controls. Existing releases, models and reports cannot be overwritten. For further model changes, register and freeze another new test release.

## Recovery after the first fresh test

The first v3 test did not establish an overall LLM risk gain. Its observed-only fallback also regressed on random tasks and simulated histories. Its original model, predictions and test report remain available. Do not activate that model as the default risk path.

The v4 protocol is `data/collection-protocols/behaviour-recovery-20261129-v4.json`. It adds a history-support check before behaviour-only risk inference. The check needs at least two prior proposals, recipient concentration of at least 75%, and prior amount coefficient of variation of at most 25%. These values depend only on prior proposals. The model can still assess a target that changes the recipient or amount.

Within this supported domain, training compares logistic and forest models with the old and expanded risk features. It uses new, separate calibration and selection groups. Outside this domain, inference uses the fixed v2 behaviour-only risk model and its original calibration. The unsupported path preserves its probabilities and risk-only actions exactly. This contains regressions; it does not solve random-goal risk.

All v3 records and matched outage-recovery records are training-only in v4. The freezer propagates that restriction to each linked scenario group. Only new seeds supply the new calibration, selection and test sets. The API field is `training_collections`; Research Lab offers a **Training only** option for each selected collection. Historical training records include the old held-out note format. The new test is fresh by sample and scenario, not by note format.

The v3 reference cohort lost 46 attempts to local-provider connection errors. New collection retries only stateless local-model requests after transient connection or server errors. It retains each failed request hash, reason and time in the audit. If bounded recovery fails, the batch stops and records the number of cases not attempted. It never retries payment or bank mutations. A new recovery cohort repeats a fixed 24 scenarios and stays outside all evaluation roles.

Final v4 comparisons are written to `reports/behaviour-recovery-20261129-v4/interpretation.md`. They compare fixed v2 weights, the failed first iteration, the revised model and the same-data old-feature ablation on identical fresh test records. All raw behavioural results remain separate from delegation-assisted results.

## Human false flags and recipient confirmation

The v5 study is registered in `data/collection-protocols/behaviour-review-20261129-v5.json`. Its pre-test policy amendment is in the matching `-policy-amendment.json` file. The amendment removes an unnecessary stable-history limit. It changes no collection counts, labels, actor selection rules or split seeds. No new test existed when the amendment was registered.

The actor now compares human-example weights as well as hard-mode weights. Each candidate fits an automation threshold from the 99.5th percentile of human-proxy scores in `validation_calibration`. Selection prioritizes at least 99% human recall in `validation_selection`, then hard-mode F1 within the registered overall-F1 limit. If no candidate meets that limit, selection first maximizes human recall. This can reduce hard-mode agent detection. The fresh report must show both outcomes.

For these models, `behavioral_agent_class` is the conservative classification decision. The underlying three-class probabilities do not change. The decision can differ from their largest value. Such a human decision stays uncertain and does not prove human identity. The separate `new_argmax` prediction variant shows the largest-probability classification. Sparse traces without recorded input interactions also stay uncertain. Registered-agent signatures can still constrain the separate operational estimate.

The confirmation policy requires step-up when the current recipient differs from the previous proposal, or when no proposal history exists. It also covers variable amounts and recipients seen earlier in the history. It never grants an automatic allow. A principal must confirm the exact payment before execution. A verified matching task approval already supplies exact goal information in the full pipeline. Invalid signatures, expired or revoked authority, exhausted limits, replay and task mismatch keep priority.

The report keeps the original `risk_only` expected-cost action as an ablation. `behaviour_review` stores the confirmation-policy action. The `new_review` prediction variant exposes that action for comparison with the previous cost policy. Confirmation does not improve risk AUC. Report the extra reviews, attack allow/review/block rates and hypothetical costs. The mock principal route is not a production authentication service.

The generic smoke utility still checks strict actor labels for the rules fixtures. For learned models, it records fixture-label mismatches instead of treating a hand-written recipe as a guaranteed model identity. It strictly checks that legitimate flows can proceed through exact confirmation, that execution fails before approval, that malicious scope failures stay blocked, and that completed retries are idempotent. The frozen evaluation remains the actor-accuracy check. Run the trained smoke with:

```sh
uv run python -m scripts.smoke --base-url http://127.0.0.1:8002
```

## Guarded follow-up after v5

The v5 test removed payee-change blocks through confirmation and reduced human-proxy actor errors. It also exposed two regressions. The new behavioural risk fit ranked recurring LLM risks poorly. The conservative actor rule labelled some observed LLM sessions as human. The original v5 model and results remain unchanged.

The v6 protocol is `data/collection-protocols/behaviour-guarded-20261129-v6.json`. It treats every previous record as training-only and collects another fresh set. Actor selection compares raw argmax with the human-calibration threshold. An eligible candidate needs at least 99% human recall and 99% observed-agent automation recall on validation selection. Selection then maximizes hard-mode F1 within the registered overall-F1 limit. The eligibility flag must pass before the preview uses the model.

The task-aware risk classifier is retrained. Behaviour-only candidates are also retrained, calibrated, selected and exported in `risk-candidate-ablation.json`. Those candidates remain in shadow evaluation. Serving keeps the fixed v4 profile model, background model and calibration. The report checks exact risk-probability and raw-cost-action parity with v4 on every fresh test record. This is regression containment, not a new risk-ranking gain.

The confirmation policy remains independent. It can remove a false block while still requiring exact principal confirmation. Report the added reviews and the reduction in direct attack blocks. A step-up is not evidence that a model detected fraud. The full signed-task pipeline supplies separate goal and mandate controls.
