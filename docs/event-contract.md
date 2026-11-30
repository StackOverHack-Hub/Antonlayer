# Implemented event and API contract

Version: v1, local development models. Base URL: `http://127.0.0.1:8000`. Interactive reference: `/docs`. Machine-readable reference: `/openapi.json`.

## Input

`POST /v1/score` accepts a JSON **list of events**, not a wrapper object. [The JSON schema](../schemas/session-events.schema.json) is generated from the actual Pydantic model with `make schemas`.

Each event includes `event_id`, `session_id`, `principal_id`, integer Unix `timestamp_ms`, increasing integer `server_sequence`, `event_type`, `source`, `device`, and `client`. IDs contain letters, digits, underscore, dot, colon, or hyphen. Event types are `page_view`, `click`, `keystroke`, `form_submit`, `api_call`, and `transaction`.

`page` and `interaction_count` are optional. Keystroke telemetry has no text field. `device` contains a kind and a fictional browser label. `client.control_channel` can be `browser`, `http`, or `tool`. It is an unverified actor-class hint, not proof of identity.

Only a transaction event has a `transaction` object. That object includes a transaction ID, positive integer `amount_minor`, `currency: "INR"`, payee ID, new-payee flag, merchant category, delegation flag, nonce, and idempotency key. Agent ID, mandate token, and request token are optional input evidence. They become required before a delegated payment can execute.

Money is in paise. For example, `245000` means ₹2,450.00. The prototype accepts at most 100,000,000 paise per payment. This bound is a local implementation assumption.

The API rejects mixed sessions/principals, repeated event or transaction IDs, decreasing timestamps, non-increasing sequence values, unknown fields, invalid currencies, and invalid money values. Timestamp ties are allowed when sequence values increase. It does not silently sort a log. Requests are limited to 2,000 events and 1 MiB of body bytes. Validation failures return 422; an excessive body returns 413.

## Output

[The decision schema](../schemas/decision.schema.json) defines all returned fields. Required results are `agent_class`, `trust_score`, `action`, ranked `reasons`, and `scoring_latency_ms`.

The baseline also returns actor-class weights, an uncertainty flag, risk estimate, calibration status, identity status, mandate status, expected action costs, a decision ID, transaction digest, state version, expiry, and model/policy versions.

The actor rules use tool-channel hints, HTTP-channel hints, or rapid regular timing. Otherwise they favour the human class. All class outputs are marked uncertain. These weights are hand-set and are not model confidence calibrated on data. Signing status does not determine the actor class.

The risk rule starts at 0.0005. It adds 0.015 for a new payee, 0.08 for a payment above ₹20,000, and 0.08 after at least three earlier proposals within one minute. These constants are provisional rules, not measured fraud rates. Actor class does not change this risk estimate.

An optional `ANTONLAYER_MODEL_BUNDLE` replaces actor/risk rules with the selected JSON models. Main actor features exclude client channel and signature status. Risk inputs use transaction and prior-proposal history. Both use only the event prefix ending at the target payment. The risk model has a separate held-out sigmoid calibrator. Its response declares `data_scope` and `calibration_status`. The supplied model uses `development_mixed` and `heldout_sigmoid_development`; these values do not imply real bank calibration. Hard authority checks still override the statistical action. Changing model or policy versions invalidates earlier saved decisions.

Under `scoring_contract_version: kya-score-v1.1`, every valid scoring response has an integer `trust_score` from 0 to 100. With sufficient evidence, the score is `round(100 × (1 − risk_estimate))`. A confirmed hard authority failure returns zero with `trust_score_basis: authority_failure`. An abstention returns zero with `trust_score_basis: insufficient_evidence`. That zero means there is not enough positive payment evidence. It does not assert fraud. The risk probability and estimated costs remain null when the model abstains. A rounded score of 100 does not mean zero risk.

`cost_optimal_action` reports the matrix minimum when a risk estimate is available. `cost_policy_status` is `evaluated`, `insufficient_evidence`, or `no_transaction`. `policy_override_reasons` identifies each required authority or approval control. The response ranks reasons for the enforced action first. The action can differ from the matrix minimum when a required control applies. The [requirement checklist](scoring-and-evaluation-requirements.md) defines acceptance evidence.

Legacy saved decisions remain readable. A new scoring contract invalidates their use for execution and approval retention. Review the payment again before execution.

The statistical policy evaluates all four costs in the official matrix using the uncalibrated risk estimate. Hard authority checks override the minimum-cost choice. The risk, score, and action are exposed separately so this distinction is visible. A read-only log without a transaction has no payment costs or transaction digest.

Scoring uses only the prefix ending at the most recent transaction. Later non-transaction events cannot change that payment's features. Previous transaction events count as proposal history. This prototype does not yet model a customer's long-term transaction baseline.

## Routes

| Method and route | Behaviour |
| --- | --- |
| `GET /v1/health` | Reports mock-bank status, active model version, and calibration/data scope |
| `POST /v1/score` | Scores an event list without changing the bank ledger, approval, budget, or nonce state |
| `POST /v1/sessions` | Starts a fictional account in mode `human`, `agent`, or `script`; `setup: demo` inserts synthetic setup events, while `setup: observed` records only an actual session-start event |
| `GET /v1/sessions/{id}/collection-snapshot` | Returns events, historical authority context, and public verification keys for a collection record; never exports private keys |
| `GET /v1/sessions/{id}` | Returns balance, payees, grants, proposals, decisions, receipts, and events |
| `GET /v1/sessions/{id}/events` | Returns the chronological event list |
| `POST /v1/sessions/{id}/events` | Accepts count-only client telemetry and assigns server identity/time/sequence |
| `POST /v1/sessions/{id}/payees` | Adds a fictional payee with a name and category |
| `POST /v1/sessions/{id}/mandates` | Simulates principal approval and issues a signed local mandate |
| `POST /v1/sessions/{id}/mandates/{grant}/revoke` | Revokes the grant and changes the authority state version |
| `POST /v1/sessions/{id}/payments` | Creates an immutable payment proposal and its transaction event |
| `POST /v1/sessions/{id}/payments/{tx}/score` | Stores a decision bound to that proposal |
| `POST /v1/sessions/{id}/payments/{tx}/approve-step-up` | Simulates approval for that exact decision/payment; does not repair missing or invalid delegated authority |
| `POST /v1/sessions/{id}/payments/{tx}/execute` | Rechecks the decision and authority, then changes the fictional ledger atomically |
| `POST /v1/demo/{scenario}` | Replays `human`, `legitimate-agent`, or `malicious-agent` fixture recipes and scores the proposal |

Session creation and payee/mandate/proposal creation return 201. Domain conflicts, stale decisions, and execution failures return 409. Unknown records return 404. The UI uses the stored-proposal scoring route for execution. An advisory decision from an externally supplied log cannot create or alter a bank proposal.

## Authority and execution

The local issuer and registered demo agent have separate generated Ed25519 keys. The verifier pins `EdDSA`, local issuer/agent IDs, audience, token type, and key ID. A principal mandate binds a principal, agent, payee list, INR amount limit, cumulative budget, count per 600-second window, start time, and expiry. The request binds a method, execution path, transaction digest, mandate digest, principal, nonce, and validity period.

Unknown mandatory constraints in a signed mandate cause hold. Invalid signatures, binding failures, replay, revoked mandates, and scope/budget/frequency failures block the payment attempt. Expired authority causes hold. Missing required evidence causes step-up, with execution unavailable until a valid mandate and a new proposal exist.

The bank accepts only its stored proposal. It requires the matching saved decision and idempotency key. Decisions expire after two minutes and bind to an authority state version. Execution rechecks current signatures, expiry, revocation, scope, budget, frequency, nonce, and balance inside a SQLite write transaction. A completed payment retried with its original key returns the same receipt. It cannot debit twice. Concurrent executions cannot overspend a shared grant.

This is a **local approval and enrollment simulation**, not a production identity/consent system. The controls have no user authentication. The demo agent signer lives in the bank process for reproducible fixtures. Future isolated runners must hold their own keys, and a real deployment would need authenticated principals, role separation, key lifecycle controls, and trusted telemetry ingestion. The current code does not claim these properties.

## Trust boundaries and timing

`POST /v1/score` treats a submitted event list as advisory data. A `source: "server"` value in that list is not independently attested. Client control hints and timing can be spoofed. The mock-bank ingestion endpoint assigns record IDs, principal/session binding, timestamps, and sequence values; its client telemetry source remains marked `client`.

Scoring reads local authority/ledger state for the submitted session. It never fetches keys from token URLs, calls an LLM, or makes an outbound network request. It consumes no budget or nonce. Saved decisions and payment execution use separate endpoints.

`scoring_latency_ms` starts after the local service has accepted the request bytes and ends when the decision is constructed. It includes validation/dispatch wait, local state reads, signature checks, features, inference or rules, and reason construction. The `Server-Timing: app;dur=...` header also includes response construction/encoding through response headers. Body transport time is excluded. See [the measured 10,000-call benchmark](../reports/development-v1/latency.json) for aggregate, maximum-size, cold, and concurrency measurements.

## Reproduce the three cases

With the server running:

```sh
make smoke
uv run python -m scripts.smoke --score-only --export .antonlayer/fixtures
```

The first command verifies execution and idempotent retry. The second exports fresh event lists and decisions without executing. Send an exported `.events.json` file directly to `/v1/score`. Tokens expire, and an executed nonce cannot be reused; regenerate the fixture when necessary.

All three recipes are synthetic. The fixture called `human` is not a consent-collected human session. The agent fixtures do not invoke an LLM or prove that prompt injection occurred. They simulate its resulting payment change. They are suitable for integration tests and a baseline demonstration, not for the required detection-performance dataset.

## Exact task approval (v0.2)

New observed agent sessions require an exact task approval as well as a mandate. The local principal simulator calls `POST /v1/sessions/{session_id}/task-intents` with `payee_id` and `amount_minor`. The issuer signs the principal, session, agent, payee, amount, currency, expiry and approval ID. Approval expires after one hour. A new approval supersedes the old approval. The agent tool list cannot call this route.

The bank attaches the current `intent_token` to each proposal. The agent request signature binds this token through the payment digest. Execution checks both signatures. It also checks the current approval ID and consumed approval IDs. One completed transfer consumes the approval. A retry of the same completed payment returns the stored receipt. A new proposal cannot use a consumed approval.

A verified task mismatch blocks the payment even when a broad mandate permits the payee. Missing or expired task approval holds the payment. A step-up cannot bypass these failures. A replacement approval requires a new payment review. The workbench has an **Approve exact task** button for the selected amount and payee.

Demo recipe sessions keep the original mandate flow for comparison. New observed agent sessions require task approval. Human sessions use direct transaction approval. Trusted bank session state sets the delegation requirement. The actor classifier provides an estimate; it cannot change session authority.

The approval endpoint is a local consent simulator. It has no production identity service. Session mode is also selected through the mock API. Production use requires authenticated principal context for both session mode and consent, with separation from agent access. Task agreement does not prove that the approved payment is free from fraud.
