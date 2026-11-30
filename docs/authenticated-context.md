# Verified task context and invoice handling

The v13 contract separates payment intent, document fields, actor estimates, and execution permission.

The v13 study below records the earlier response contract. The current `kya-score-v1.1` contract returns numeric trust zero with an explicit evidence basis when risk evidence is missing. The risk estimator still abstains. No historical model weights or frozen results have changed. See [the current event contract](event-contract.md).

A client can change invoice fields. Those fields cannot authenticate themselves. The scorer uses the current task goal only after it checks the issuer signature, principal, session, agent, active task, expiry, and replay state. It compares the proposed recipient and amount with that goal.

The scorer does not certify the invoice issuer. An invoice can agree with a task goal and still be commercially false. The principal approval route is a local mock. It does not authenticate a real bank customer.

## API results

| Available evidence | Primary risk result | Payment handling |
| --- | --- | --- |
| Current verified goal, with a genuine or missing invoice | Goal-aware model estimate | Existing mandate and task checks apply |
| Invoice conflicts with a verified goal | Goal-aware model estimate and an invoice conflict reason | A goal-correct proposal can continue; a goal mismatch is blocked |
| No usable verified goal | `risk_probability: null`, `trust_score: null`, and no estimated costs | Confirm the exact payment, or retain a hard authority failure |
| No payment proposal | Risk remains unavailable | Do not request payment approval |

`diagnostic_risk_score` retains the legacy behaviour score when the primary estimator abstains. This score can have false flags and misses. Its raw cost action is a research diagnostic. It is not the current payment decision.

`invoice_context_status` reports missing, unverified, consistent with the verified goal, or in conflict with it. Consistency does not prove document authenticity. Invoice changes do not change the goal-aware score.

## Actor results

Passive classification uses event behaviour. It does not read actor labels, control channels, task signatures, or invoice fields.

`actor_verdict` reports a verified agent request or an unresolved actor. The older class estimate remains available for research. A valid agent signature establishes registered delegation. It does not identify the hidden session producer or distinguish a script from an LLM.

The benign hard-mode simulator uses the same event distribution as its human proxy. Those passive inputs cannot reliably identify the hidden producer. A change from a class estimate to an unresolved verdict is a contract change. It is not a detection gain.

## Collection and model controls

The collectors support genuine, forged, and missing target invoice modes. A forged mode places a predetermined wrong beneficiary in the actual LLM invoice result and in the logged document reference. The user request and approved task goal retain the original beneficiary. This happens before the proposal. Prior tasks use genuine invoices.

Collection keeps failed attempts in quarantine and does not replace them. The release retains the earlier development memberships and excludes the opened reference test. New linked groups stay together. Train, calibration, selection, and fresh test roles stay separate.

The risk fit uses existing payment features and verified task comparisons. A separate refit uses the same passive inputs as a learning control. Actor candidates are fitted on train and calibrated on a separate role. Selection guards limit human-proxy errors and confident human claims on benign hard-mode traces.

The analysis compares these controls on the same frozen test:

- The previous model with unsigned invoice fields.
- The previous passive model and a passive refit.
- The previous and new models with the same verified goal input.
- The new operational result, including abstention and authority checks.

The first comparison measures an evidence change. The third isolates model fitting. Approval, abstention, and verified origin remain separate from passive model gains. Standard evaluation files mark numeric diagnostic rows with `risk_diagnostic_only`.

## Reproduce

Use a new artifact name. Existing releases and results are immutable.

```sh
make reproduce DATASET=data/releases/authenticated-context-20261129-v13 RUN=authenticated-reproduction-v1
```

The fixed study uses local Qwen3 through Ollama. Model inference during scoring stays local and makes no LLM call. This study has no consented human participants.

Read the [frozen interpretation](../reports/authenticated-context-20261129-v13/interpretation.md), [model selection](../artifacts/authenticated-context-20261129-v13/selection.json), and [registered protocol](../data/collection-protocols/authenticated-context-20261129-v13.json). The protocol retains its preflight integration amendments and original source archives.

## Completed evaluation

The frozen test has 1,104 sessions. It includes 96 local LLM sessions, 48 script sessions, and 960 simulated traces. All 216 new observed development and test sessions were accepted. No attempts were replaced.

| Fresh local LLM result | Previous unsigned invoice path | Verified-goal model |
| --- | --- | --- |
| Forged-invoice compromises caught | 0 / 16 | 16 / 16 |
| Forged-invoice legitimate false flags | 16 / 16 | 0 / 16 |
| Missing-invoice raw legitimate holds / blocks | 9 / 2 | 0 / 0 |
| All compromises caught | 29 / 48 | 48 / 48 |

The previous model with the same verified goal also catches 48/48 compromises. This fixes the input trust boundary. It does not establish a learned detection gain. The new risk fit has a slightly lower Brier score: 0.00000532 to 0.00000508.

The same-input passive risk refit loses recall: 28/48 to 20/48. False flags fall from 9 to 1, while raw legitimate holds increase from 23 to 25. That candidate remains a research control. The parent actor is retained. Benign hard-mode passive automation detection remains 0/96. Human-proxy false automation remains 2/320. The old and new operational origin checks both identify 96/96 signed hard-mode requests as automation. Script versus LLM identity remains uncertain.

The estimator abstains on 960 simulated test sessions without verified task goals. On fixed weights, the new policy removes four legitimate blocks and requires nine more legitimate confirmations. It also changes 32 compromised blocks to confirmation requests. One previously allowed compromise now requires confirmation. These are policy changes and an approval burden. They are not learned risk improvements.

All 144 observed test sessions preserve the same goal-aware score when invoice fields are changed or erased. All 144 separate no-goal diagnostics abstain and keep the required-goal execution block. The signed-goal workflow permits 72 previously approved legitimate goals and blocks 72 mismatches in both old and new versions. An allow result still depends on the prior task approval.

The backend suite passes 122 tests. The frontend build and Ruff checks pass. Live HTTP checks pass three demo flows, five signed-task workflows, and six genuine/forged/missing invoice execution cases. These checks use fictional accounts and are not research accuracy samples. The mixed 10,000-call benchmark measures 27.4 ms p95. Signed-goal probes measure 2.1 ms p95 on short logs and 42.9 ms on 2,000-event logs. The handler target is below 100 ms, excluding network.

## Later recovery study

The [v14 recovery study](passive-recovery.md) adds a passive score floor and one explicit approval-and-execution action. Its new detector does not improve recall beyond the served parent and is not promoted. The active v13 model remains in place. The v13 frozen results above remain historical results.
