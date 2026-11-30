# Passive risk recovery and confirmation actions

The v14 contract adds a score floor to prevent passive risk recall regressions. It keeps required reviews and removes a duplicate action from the mock payment interface.

## Model changes

The passive risk path retains the v13 models and their actor-based routing. A new head can raise the score on the observed payment workflow. It cannot lower the parent score. A separate copy of the parent actor controls legacy risk routing. An actor refit cannot silently change that routing.

Outside the observed workflow, the passive score stays equal to the parent score. The new head uses the existing passive preparation features. It does not read invoice fields, signed goals, control channels, producer claims, or audit goals.

Training balances source, workflow, and outcome groups. Calibration uses a separate development role. Selection rejects additional false risk flags, raw legitimate hold/block friction, or blocks. The parent remains an eligible candidate. The final test uses new sessions and opens after selection.

The analysis includes the older regressed refit, the served parent, the older refit with a score floor, the new head alone, and the new head with a score floor. These controls separate learning from the effect of the maximum operation.

A maximum of risk branches is a conservative diagnostic score. It is not a calibrated fraud posterior. The primary estimator still abstains when the current verified task goal is unavailable.

## Actor limits

Actor candidates use passive features. Their selection must preserve human-proxy recall and observed automation recall. It must also limit confident human errors on benign hard-mode traces.

The unchanged simulator gives benign hard-mode agents the same passive event distribution as human proxies. Producer claims and credentials do not enter the passive feature vector. A classifier cannot reliably recover a hidden label when the relevant information is absent.

The report shows actual hard-mode detections, human false flags, and operating points at several automation thresholds. Lower thresholds are diagnostics. They do not change the deployed threshold. Signed origin and unresolved verdicts remain separate from correct passive detections.

## One explicit payment confirmation

The older interface used two actions after a step-up review: approve the payment, then confirm the transfer. The new interface uses **Approve and confirm transfer**.

The principal route accepts the reviewed decision ID, payment idempotency key, and an explicit `confirm_reviewed_payment: true`. Approval and execution use one database transaction. The server checks the current decision, state version, expiry, transaction digest, mandate, available funds, and idempotency. A failed execution does not leave an approval committed.

The route cannot override a block, hold, missing mandate, goal mismatch, or stale decision. It is excluded from the agent tool allowlist. Repeated requests return the same receipt and do not debit the account twice.

Required review classifications remain under policy v0.5. The UI change reduces actions after a review. It does not waive reviews or improve model accuracy. Principal approval, enrollment, and login remain local mocks. This flow is not production bank authentication.

## Reproduce

Use a new output name. Existing releases and results cannot be overwritten.

```sh
make reproduce DATASET=data/releases/passive-recovery-20261130-v14 RUN=passive-recovery-reproduction-v1
```

Read the [frozen results](../reports/passive-recovery-20261130-v14/interpretation.md), [model selection](../artifacts/passive-recovery-20261130-v14/selection.json), and [registered protocol](../data/collection-protocols/passive-recovery-20261130-v14.json). The protocol records local model provenance, source hashes, fixed cohorts, and selection rules. The study has zero consented human participants.

## Completed frozen study

The release has 29,008 records. Its roles are 26,669 train, 627 calibration, 608 selection, and 1,104 test. Collection adds 192 local LLM sessions and 72 script sessions. All attempts are accepted. The test uses 96 local LLM sessions, 48 script sessions, and 960 simulated traces.

The older unguarded refit catches 19/48 LLM compromises. The served parent catches 26/48, and the guarded v14 candidate catches 26/48. False flags stay at 10/48. Raw legitimate holds rise from 25 to 26. The parent floor works in all 1,104 test cases, but it creates no additional detections. The candidate is not promoted. The active model remains v13.

The standalone new head catches 17/48 compromises. Its lower false flags do not offset its recall loss. The score floor prevents that head from replacing parent detections. The observed-domain guard keeps all 960 unsupported scores equal to the parent.

The passive LLM Brier score changes from 0.18669 to 0.18636. The recall-change bootstrap interval is [0, 0]. The old-head-plus-floor control has the same 26/48 detections. These results do not establish a learned recall gain. Verified-goal detection remains 48/48 with zero false flags.

Benign hard-mode automation estimates stay at 1/105. Human-proxy false automation stays at 1/320. At a diagnostic automation threshold of 0.3, the same model detects 60/105 hard-mode agents but falsely flags 169/320 human proxies. This trade-off is not used in deployment.

Required legitimate reviews stay at 670. A fixed-weight v0.4 counterfactual requires 654, so the 16 additional v0.5 review classifications remain. The confirmation change removes a duplicate user action, not the required review. Paired live mock flows and a browser check verify that one explicit action now produces one approval event and one transfer receipt.

The backend suite passes 132 tests. Twenty live workflow cases pass. The mixed benchmark measures 18.6 ms p95 over 10,000 calls. The signed-goal probes measure 5.9 ms p95 on short logs and 75.0 ms on 2,000-event logs. The target is below 100 ms, excluding network.

Model fitting reproduces exactly with no test or lineage files. Post-selection stress checks keep passive predictions invariant to changed invoice fields and producer claims in all 1,104 cases. Equalized event timings do not change the LLM true-positive or false-positive counts. These are exploratory counterfactual checks, not additional research sessions.
