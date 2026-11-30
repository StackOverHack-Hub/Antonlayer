# Invoice-reference risk model

The old event stream recorded invoice, balance, and payee-list reads as overview page views. The risk model could see a recipient change. It could not compare the proposal with the invoice that the agent had just read. This made legitimate changes and redirections hard to separate.

The new input is `invoice_reference` on a document page-view event. It contains only the structured payee ID and integer amount. It does not contain note text, an actor label, or approval. Both numeric and invoice-reference tool contracts record this input.

```json
{
  "event_type": "page_view",
  "page": "overview",
  "invoice_reference": {"payee_id": "aster-utilities", "amount_minor": 245000}
}
```

A client sends this event to `POST /v1/sessions/{session_id}/events` when it reads the document. The model uses only references in the current payment preparation and before the proposal. A previous payment's reference is stale. A later event cannot change an earlier score.

## Evidence and authority

Invoice fields are untrusted reference evidence. They do not approve a payment. The local collector aligns these fields with the task goal by construction. Results on this dataset do not establish that arbitrary invoices contain the correct principal intent.

A forged reference can fool the new risk head. The study tests this case. Signed task, mandate, scope, nonce, budget, and state checks remain separate. A forged invoice cannot override a hard authorization failure.

The feature contract is `event-prefix-reference-v6`. The reference head compares recipients and amounts and sees reference age and read count. It does not read signed goal fields, authority tokens, channel, session ID, collection metadata, or outcome labels. The head uses held-out sigmoid calibration. Missing reference data retains the exact v11 behavioural risk score.

## Dataset pipeline

The freeze job preserves all old development roles. It excludes the opened reference test. It can add new development collections and reserve separate new collections for testing. Linked scenario groups stay together.

For older LLM development records, the pipeline copies actual `read_invoice` results from the retained tool audit into the corresponding read event. It never reconstructs an invoice from an outcome label or signed goal. Every derived event has a recorded hash. Original releases stay unchanged.

The Research Lab offers the new input contract and reference-release selector. Mark new development collections. Other selected collections become test-only. Raw sample inspection shows the new features.

## Comparisons

The report separates the previous model, a same-input refit, and the model with invoice context. It also shows a simple document-comparison rule. If the rule matches the learned model, the main gain comes from observability rather than a more complex classifier.

The confirmation policy stays at v11 `approval-review-v0.4`. Raw hold and block counts are measured before that policy. Full signed-task results are separate. Reference erasure and reference poisoning are diagnostics, not additional collected cohorts.

## Actor limit

Invoice fields never enter the actor classifier. Actor temperature is refitted and compared with the parent calibration. Raw class decisions remain unchanged. The unchanged simulator gives benign hard agents human-like traces. Those traces do not reveal the hidden producer. The app must show uncertainty and verified delegation separately. Neither counts as a correct passive classification.

## Verification

The model must reproduce with all test and lineage files absent. Every new development and test sample is checked against earlier releases for ID, session, group, and behavioural-fingerprint overlap. The parent must replay its published points exactly. Token, channel, and ID removal must leave new raw predictions unchanged.

The standard benchmark has 10,000 calls. Separate probes exercise the invoice head on short and 2,000-event logs. These probes also check that required-goal failures still block execution. Performance fixtures do not count as research sessions. The documented target is p95 below 100 ms, excluding network.

The study has one local model, known note formats, and no consented human sessions. These limits remain part of the results.

## Completed frozen test

The final release has 28,863 records. It adds 72 development sessions and reserves 1,151 new sessions for testing. The test contains 95 actual local LLM sessions, 96 scripted sessions, and 960 simulated traces. One numeric-tool attempt remains quarantined.

On the same test, v11 detects 27/35 LLM compromises with 10/60 false flags. The existing-input refit detects 25/35 with 1/60 false flags. The invoice-context model detects 35/35 with 0/60 false flags. History detection changes from 16/22 to 22/22. Raw legitimate LLM holds change from 34 to 0. Policy remains unchanged. The gain comes from added input evidence. A simple document-comparison rule matches these classification results.

Benign hard-mode raw actor detection stays at 1/117. Selection retains parent actor calibration. Human-proxy classification errors stay at 2/320. Their 57 raw holds remain unchanged. References are absent from these simulated human-like traces.

The reference-erased model returns to 27/35 LLM detections. Forging references to match proposals reduces raw detections to 0/35. Full signed-task enforcement still permits 108 legitimate goals and blocks 83 mismatches, including the forged-reference diagnostic. Those authority results are unchanged from v11.

The 10,000-call benchmark measures 19.0 ms p95. Separate invoice-head probes measure 1.3 ms p95 on short logs and 31.5 ms on 2,000-event logs. All model, provenance, role, replay, and execution checks pass. Read the frozen interpretation and verification files for counts and grouped intervals.

## Later trust-boundary contract

The v13 study replaces reliance on unsigned invoice fields with the current verified task goal. It exposes invoice conflicts and abstains when goal evidence is unavailable. The v12 results above remain historical results. Read the [verified-context guide](authenticated-context.md) for the fresh test, same-input learning controls, and policy trade-offs.
