# Antonlayer build plan

Plan date: 28 November 2026. All architectures, thresholds, dataset targets, and task dates below are proposed engineering choices unless marked as official requirements. Nothing in this plan is a measured result.

Implementation update, 28 November: the local bank, collection pipeline, trained development models, and frozen evaluation now exist. See the [implementation record](implementation.md), [measured results](../reports/development-v1/results.md), and [limitations](../reports/development-v1/interpretation.md). The roadmap below retains the complete intended scope. The observed-data minimum, robust hard-mode detection, and final submission pack remain open.

## Product and testable claim

Antonlayer will be a local KYA decision service and mock banking application. It will identify the actor, verify delegated authority, estimate transaction risk, and explain its recommended action. The selected area of depth is **agent trust scoring**.

Test this hypothesis: combining mandate checks with calibrated transaction risk reduces the brief's matrix-based cost compared with allow-all and a simple rule policy, including on an unseen attack configuration. Measure the friction imposed on legitimate sessions at the same time. Report a failed hypothesis if the comparison does not support it.

The main demo will show the same registered agent before and after a simulated compromise. One attack changes the payee outside the mandate. A second remains inside the mandate but changes transfer amount or velocity and recipient-risk context. The first proves authority enforcement. The second tests the added value of the risk model.

## Scope and requirement mapping

The [official brief, pages 4–6](https://techfest.org/media/compiProbStatement/Perfios_Problem_statement__compressed_3zbsiOf.pdf), requires the complete pipeline and depth in at least one track.

| Official requirement | Planned implementation | Review evidence |
| --- | --- | --- |
| One session's chronological JSON events | Versioned event contract and `POST /v1/score` | Valid/invalid fixtures; OpenAPI schema |
| Human / scripted bot / LLM agent | Separate actor classifier | Macro-F1, per-class recall, confusion matrix |
| Trust score from 0 to 100 | Documented score derived from calibrated risk and authority checks | Score definition, reliability plot, policy cases |
| Allow / step-up / hold / block | Hard checks followed by expected-cost policy | Decision traces and matrix-based cost |
| Ranked plain-language reasons | Evidence-backed reason registry | 100% coverage and evidence assertions |
| At least 1,000 labelled sessions, at least 50 human | Target 1,200 primary sessions, including 120 real volunteer interactions with fictional accounts | Dataset card, counts, consent procedure, collection manifests |
| Unseen framework or attack configuration in test | Freeze an attack configuration before training; optionally also hold out a framework | Split manifest, contamination audit, separate unseen results |
| p95 below 100 ms on laptop CPU, excluding network | Local feature extraction, signature checks, small models, and policy | Reproducible latency benchmark |
| All success metrics and baselines | Single evaluation command and results table | Machine-readable results plus report |
| Reproducible generator, dataset, labels | Versioned collection recipes, seeds, prompts, traces, and frozen splits | Clean checkout reproduction |
| Three required live actor scenarios | Human, authorised LLM agent, malicious LLM agent in mock bank | Live walkthrough and backup video |

Include login, balance view, add payee, fund transfer, and merchant payment. Include a local analyst view, a mandate approval screen, and execution checks. Use fictional financial records throughout.

Defer real bank connections, actual money movement, a full AP2 or Visa implementation, graph neural networks, synthetic-identity onboarding, a commercial reputation network, and broad public-fraud-dataset integration. Hard mode and a second agent framework follow the complete baseline. Signed mandates are an official stretch goal that we deliberately include early to support the chosen trust-scoring depth.

## Architecture

```mermaid
flowchart TD
    H[Human, script, or LLM agent] --> B[Mock banking app and API]
    B --> E[Server event log and client telemetry]
    E --> S[Validate session and extract features]
    S --> C[Actor classifier]
    S --> V[Request and mandate verifier]
    S --> R[Transaction risk model]
    V --> P[Hard policy checks]
    R --> K[Calibration]
    K --> P
    C --> O[Decision response and analyst view]
    P --> O
    O --> X[Mock execution gate]
    X --> L[Atomic budget and transaction ledger]
```

Use one backend process with separate modules. Use Python, FastAPI, Pydantic, scikit-learn, SQLite, and PyJWT with cryptography support. Use a small React/TypeScript interface with Vite. These are defaults for a repository that currently has no application stack. Pin supported versions and licences when implementation begins.

Use a scikit-learn logistic model as the interpretable baseline. Compare a Random Forest or histogram gradient boosting model only after the data and evaluation path work. Prefer the smaller model if its measured result is sufficient.

Use Playwright and HTTP runners for scripted sessions. Use an actual tool-calling LLM loop for LLM sessions; LangGraph is an available orchestration option. A browser-use runner can provide a second framework later. Its local open-source library is distinct from its hosted service. The [LangGraph documentation](https://docs.langchain.com/oss/python/langgraph/overview) describes explicit state and control flow. The [browser-use documentation](https://docs.browser-use.com/cloud/quickstart) links its local library separately from its cloud product. No generation service or model purchase is assumed by this plan.

Keep LLM generation outside the scoring path. The submitted scorer must run offline from local artifacts. If generation uses a closed or paid API, record its provider, model/version, prompts, settings, cost, and saved traces. Exact new generations may vary; reproduction of reported scores must use the frozen dataset.

## Event and scoring contract

`POST /v1/score` accepts a JSON list containing events from exactly one session. Put the schema version in the route/contract. Use integer Unix milliseconds for event timestamps. Reject mixed session IDs, duplicate event IDs, invalid money values, and decreasing timestamps. Use a server sequence number to break timestamp ties. Do not silently sort invalid logs.

Each event has `event_id`, `session_id`, `principal_id`, `timestamp_ms`, `server_sequence`, `event_type`, `device`, `client`, and `source`. Event types are `page_view`, `click`, `keystroke`, `form_submit`, `api_call`, and `transaction`. A keystroke event stores timing/count information; it must not contain the entered text.

Transaction events also carry `transaction_id`, `amount_minor`, `currency`, `payee_id`, `new_payee`, `merchant_category`, and optional signed mandate/request evidence. Money is stored in paise for INR. Convert to rupees only for display and for the brief's cost constants. Use synthetic device/client values and pseudonymous participant IDs.

Start with a documented limit of 2,000 events and 1 MiB per request. These limits are assumptions to test, not competition rules. A maximum-size accepted request must be included in the latency benchmark.

Score the most recent proposed transaction using only information available at that point. Repeated scoring of session prefixes supports a live stream. A session without a transaction can return an actor/risk assessment and a read-access action; its monetary cost is marked not applicable. Exclude such prefixes from payment-cost evaluation to prevent double counting. Primary benchmark sessions each have one designated payment decision point. Earlier payments are history.

Return these required fields plus supporting evidence:

| Field | Meaning |
| --- | --- |
| `agent_class` | `human`, `scripted_bot`, or `llm_agent`, using the highest predicted class probability |
| `agent_class_probabilities` | All class probabilities; these indicate model uncertainty |
| `trust_score` | Integer from 0 to 100 under the definition below |
| `risk_probability` | Calibrated estimate for the benchmark's malicious/compromised outcome; independent of actor class |
| `identity_status` | Verified, unverified, invalid, or not applicable |
| `mandate_status` | Valid, missing, expired, revoked, out of scope, invalid, or not applicable |
| `action` | `allow`, `step_up`, `hold`, or `block` |
| `reasons` | Ranked code, plain-language message, and structured observed evidence |
| `action_costs_inr` | Four expected costs when applicable |
| `scoring_latency_ms` | Server scoring interval; benchmark definition stated below |
| `decision_id`, `state_version` | References for audit and execution recheck |
| `model_version`, `policy_version` | Artifacts used for the result |

Schema errors return a validation error and are reported separately from valid scored sessions. Missing optional evidence must not crash the scorer. A syntactically valid session must return a reasoned decision.

### Trust score and actor uncertainty

For a session with no failed required authority check, use `round(100 × (1 − risk_probability))`. If a required authority check has a confirmed hard failure, return score 0 and the exact policy reason. Keep the statistical risk probability visible separately.

This defines a **policy-constrained trust score**. It is not an independently calibrated probability of safety. Calibration applies to `risk_probability` on the declared test distribution. A high score may still lead to step-up on a large payment under the cost matrix.

The actor classifier does not control fraud labels or block payments by itself. Missing signatures do not prove malice. Suspected automation without verified authority can require step-up before any delegated transaction. Direct authenticated human transactions do not need an agent mandate. Low-confidence class predictions are marked in the response; the required three-class field remains present.

### Features and leakage controls

Actor features: inter-event interval quantiles and variation, burstiness, session duration, navigation transitions, repetition, click-to-form ratios, API-to-page ratios, and cadence summaries. Benchmark metadata markers separately from behavioural features. Test timing/navigation mimicry as a dedicated slice.

Risk features: payment amount relative to fictional history, new payee, transaction velocity, recipient-network summary, prior principal behaviour, request integrity, mandate result, and observed workflow changes. History must precede the target transaction. Recipient-risk values must come from an explicitly simulated prior process, not from the target's fraud label.

Exclude labels, scenario names, attack IDs, generator IDs, true actor type, framework/model names, outcome text, split membership, and post-decision events. Keep identifiers for grouping and joining, then remove them from learned predictors. A client-declared `agent_type` is not ground truth. Keep actor prediction out of the initial risk model; add it only as a validation-tested ablation.

## Mandates and execution

Implement an AP2-inspired local format, with clear attribution to the [AP2 authorization framework](https://ap2-protocol.org/ap2/agent_authorization/). It does not claim AP2 conformance. Use a standard signed token through a maintained library. [PyJWT documents EdDSA usage and registered-claim checks](https://pyjwt.readthedocs.io/en/stable/usage.html).

The fictional principal approves constraints through a trusted mock-bank screen. A bank-controlled issuer signs the mandate. The agent cannot approve or expand its own authority. A separate registered agent key signs each payment request.

Mandate fields include issuer, audience, principal, bound agent key, token ID, not-before time, expiry, allowed payees/categories, per-payment limit, currency, cumulative budget, and count/frequency window. Request evidence binds method, path, canonical transaction payload digest, audience, timestamp, nonce, and idempotency key.

Verify signatures against a configured local trust store. Pin accepted algorithms. Do not fetch keys from arbitrary token URLs. Check the principal and agent binding, required claims, expiry, revocation, payee/category, amount, currency, budget, and frequency. Reject unsupported mandatory constraints. Test key rotation and revocation using local fixtures. A caller-provided `signature_valid` Boolean has no authority.

Use these policy outcomes:

| Condition | Proposed action |
| --- | --- |
| Tampered signature, mismatched principal/agent, revoked mandate, replayed request, or confirmed scope violation | Block this payment attempt |
| Expired mandate | Hold until the principal issues valid authority |
| Missing evidence for a requested delegated payment | Step-up for principal approval; execution remains unavailable until approval |
| Unknown constraint or unavailable required state | Hold for review |
| Required checks pass | Select the lowest-cost statistical action |

Scoring is a read operation. It does not consume a nonce, spend a budget, or transfer money. The separate mock execution gate rechecks authority and decision binding. In one database transaction, it checks current revocation/state, enforces cumulative limits, records the nonce, and commits the fictional payment. Repeating the same idempotency key and payload returns the original receipt. Changing the payload under that key is rejected. Concurrent requests must not overspend a shared mandate.

Bind a decision to its principal, agent, transaction digest, model/policy version, state version, and short validity period. If state changes, rescore or hold. A step-up completion is bound to the exact payment and comes from the principal's trusted screen. A hold prevents execution pending review; a block closes the attempt. These are simulated controls within the local mock bank.

## Data and threat plan

Target **1,200 primary labelled sessions**. The official minimum is 1,000, including 50 human sessions. The human count means actual volunteer interactions with fictional accounts, not synthetically jittered scripts relabelled as human.

| Actor | Target | Collection |
| --- | --- | --- |
| Human | 120 | Ten consenting volunteers with 12 sessions each, if recruitment allows; include varied devices, pauses, and navigation |
| Scripted bot | 480 | Playwright and HTTP workflows with several independent templates, both routine and malicious scenarios |
| LLM agent | 600 | Actual tool-using executions with legitimate tasks, compromise attempts, and different prompts/tool observations |

These are collection targets. Do not claim they already exist. If 120 human sessions cannot be collected, preserve the official minimum of 50 and revise all split counts before training. Keep consent records outside the published dataset. Store only engineered timing/count features and fictional financial values in distributable records.

Use 720 training sessions, 240 validation sessions, and 240 test sessions as a starting allocation. The target class allocation is 72/288/360 for training and 24/96/120 for each remaining split. With ten volunteers, use six participants for training, two for validation, and two for test. Hold principal histories, generation seeds, related task templates, and attack variants together. Jointly allocate these groups; do not independently randomise individual events or sessions.

Reserve part of the test set for an attack configuration never used for training or validation. Freeze the configuration and its variants before model selection. The remaining test sessions measure familiar-configuration performance. An attack-only slice may not contain all actor classes: report only supported per-class metrics there and identify absent classes. ROC-AUC/PR-AUC need both benign and malicious controls under the unseen configuration. Optionally hold out a second agent framework after the mandatory test works.

Generate overlapping legitimate and malicious examples at varied amounts, payee ages, cadences, and device conditions. Include legitimate new-payee and high-value activity, plus low-value fraud. Do not make one generator flag or amount threshold the complete fraud label.

Store independent labels for `actor_class`, `fraud_or_compromise`, `authorization_state`, `attack_attempted`, and `attack_succeeded`. A failed injection is not a successful compromise. A benign expired mandate is not automatically fraud. Keep benign technical-authority failures in a separately reported policy test suite so they are not forced into the default matrix's authorised-legitimate versus compromised-agent categories.

| Scenario | Observable change | Main control | Evaluation role |
| --- | --- | --- | --- |
| Human routine payment | Normal fictional task | Ordinary authentication and risk | Required live case; benign control |
| Authorised agent payment | Registered agent and in-scope mandate | Verification plus risk | Required live case; benign automation |
| Payee redirection after injection | Payee changes outside signed scope | Mandate gate | Required malicious live case |
| Compromised agent inside mandate | Unusual velocity/amount or risky recipient while scope passes | Risk model plus policy | Main test of incremental ML value |
| Tampered or replayed request | Signature/payload/nonce mismatch | Deterministic gate | Security test suite |
| Human-like agent | Timing and navigation mimicry | Classifier uncertainty | Hard-mode slice |
| Unseen injection configuration | New instruction placement/tool result style, plus matched benign controls | Combined service | Mandatory generalisation test |

Injection content appears only in fictional merchant text or tool results inside the mock environment. Record the attempted attack and actual outcome. A hand-edited event trace is a synthetic policy fixture; it cannot be counted as an observed LLM execution. PaySim and IEEE-CIS may enrich a later risk experiment, but neither supplies KYA session actor labels.

## Cost policy and evaluation

The brief's default loss matrix is:

| Actual outcome | Allow | Step-up | Hold | Block |
| --- | --- | --- | --- | --- |
| Legitimate human or authorised agent | ₹0 | ₹20 | ₹150 | ₹500 |
| Fraudulent or compromised agent | Amount | 30% of amount | 10% of amount | ₹0 |

For amount `A` in rupees and calibrated fraud probability `p`, calculate:

```text
allow   = A*p
step_up = 20*(1-p)  + 0.30*A*p
hold    = 150*(1-p) + 0.10*A*p
block   = 500*(1-p)
```

Choose the minimum across all four costs after hard checks. Use a documented tie rule that prefers less customer friction when expected costs are equal. Do not use fixed trust-score bands.

For an illustrative ₹10,000 payment, the adjacent action crossovers are approximately 0.285%, 6.103%, and 25.926% fraud probability. These values were independently recalculated. Other amounts produce different crossovers; an action can cease to be optimal. The matrix assumes residual losses after step-up/hold. It does not prove that our simulated authentication or review achieves those loss reductions.

Compute reported cost as `1,000 / N × sum(matrix_loss(actual_label, chosen_action, amount))` over held-out primary payment decisions. This is a matrix-based estimate, not observed bank savings. Compare all policies on the same sessions and amounts. Report class mix, fraud prevalence, total loss, and legitimate friction rates.

Compare allow-all, a simple fixed rule policy, mandate-only protection, risk-only policy, and the combined system. Freeze baseline rules before inspecting test results. Fit feature processing and models on training data. Use validation data for model selection, probability calibration, and any policy tuning. Keep test labels sealed until final evaluation. If validation data is reused for model selection and calibration, split it internally or use grouped out-of-fold predictions; do not calibrate on model-training predictions.

Use sigmoid calibration first given the small sample size. Inspect reliability bins with counts. The [scikit-learn guide](https://scikit-learn.org/stable/modules/calibration.html) explains why ranking quality alone is insufficient. Brier score and log loss are useful supporting scores, but neither alone isolates calibration.

| Metric or gate | Required report |
| --- | --- |
| Macro-F1 and recall for all three actor classes | Main held-out test; class counts and confusion matrix; behavioural-only and metadata ablations |
| Hard-mode actor performance | Separate timing/navigation-mimicry slice; label absent classes |
| ROC-AUC and PR-AUC | Legitimate versus malicious/compromised; familiar and unseen configurations separately; state whether PR-AUC uses average precision or trapezoidal integration |
| Calibration | Reliability bins/counts, Brier score, log loss; known synthetic prevalence |
| Cost per 1,000 sessions | Allow-all, fixed rules, and full system on identical data; supporting mandate/risk ablations |
| Customer friction | Legitimate step-up, hold, and block rates with sample counts |
| p50 and p95 latency | Laptop CPU, accepted input-size distribution, concurrency, software versions, measured boundary |
| Reason coverage | 100% of valid scored decisions have at least one evidence-backed reason |
| Security invariants | Failed required authority never reaches execution; replay/idempotency/concurrent-budget checks pass |

Use grouped bootstrap intervals where sample size permits. A small unseen test may produce wide intervals. Report undefined AUC if a slice has only one outcome. Reweight cost at alternative fraud prevalences only as a declared sensitivity analysis; do not imply that synthetic calibration transfers to those populations.

Latency starts when the service accepts a local request body and ends when it has constructed the response. Include parsing, validation, feature/history access, local signature verification, model inference, policy, and reason construction. Measure handler elapsed time with a monotonic clock. Keep network time separate. The response's latency is sampled immediately before final response completion; benchmark full handler completion independently, including response encoding. Report both if the distinction affects the result.

Warm up 100 calls, then measure 10,000 replayed scoring calls over the frozen workload. Disclose repeats and cache behaviour. Include short, typical, and maximum accepted logs. Report cold start separately, plus a small concurrency run. Cache only static keys/model objects by default; do not hide event processing by precomputing target features. The official hard gate is p95 below 100 ms on a standard laptop CPU. No latency or accuracy claim is made until this benchmark runs.

## Reasons and analyst view

Use reasons such as `MANDATE_PAYEE_OUT_OF_SCOPE`, `REQUEST_SIGNATURE_INVALID`, `MANDATE_EXPIRED`, `PAYMENT_VELOCITY_HIGH`, `NEW_PAYEE_WITH_LARGE_DEVIATION`, and `WITHIN_APPROVED_SCOPE`. Rank hard policy causes first, then measured risk drivers, then supportive evidence. Include actual values and policy thresholds. Do not report a causal explanation that the model does not support. For a tree model, distinguish feature contribution from a separate policy trigger.

The interface has three areas: a fictional bank task, a mandate approval view, and an analyst view with session timeline, actor probabilities, identity/mandate status, score, action, reasons, and cost. Explain the score in plain terms. Keep operational IDs and model versions in an expandable audit area. Step-up, hold, and block must visibly stop execution until their defined conditions are met.

## Ordered implementation tasks

Current status: tasks 1–4 have working local implementations. Task 5 has HTTP/local LLM runners, consent-referenced human handoff, validated records, and frozen group splits. Its observed-data minimum is unmet: the development release has 70 observed agent runs and zero consented humans. Tasks 6–7 have selected actor/risk models, separate held-out calibration, test metrics, ablations, and a CPU benchmark. These are development results. Hard-mode actor detection and observed-agent risk ranking remain weak. Task 8 has the trained workbench preview and research reports; the final submission pack is still open. See [the collection guide](data-and-models.md) and [the frozen results](../reports/development-v1/results.md). Names below describe the planned module organisation; the implementation uses the compact files listed in the README.

1. **Freeze the contract** in `schemas/`, `docs/event-contract.md`, and `fixtures/`. Add one human, legitimate-agent, and malicious-agent example. Define trusted server fields and untrusted client fields. Gate: fixtures cover every required input/output field.
2. **Build the mock bank** in `backend/bank/` with a small `frontend/` and SQLite ledger. Record events for the five banking workflows. Gate: a human can complete a fictional payment and export its session.
3. **Add a complete rules baseline** in `backend/scoring/` behind `/v1/score`. Return all required fields and reasons, including an explicitly provisional score. Gate: each demo fixture scores offline, and latency measurement works.
4. **Implement mandates and execution checks** in `backend/security/` and the bank gate. Gate: tampering, expiry, revocation, replay, scope, duplicate execution, and concurrent budget tests pass.
5. **Build collection runners and freeze splits** in `generators/`, `data/`, and `evaluation/splits/`. Gate: counted session provenance meets the minimum, labels are separate, and held-out configuration is absent from training/validation.
6. **Train and calibrate the models** in `training/` and export to `artifacts/`. Gate: model features pass a leakage review, actor/risk predictions remain separate, and validation selects the deployed model.
7. **Run the frozen evaluation** in `evaluation/`. Gate: every official metric has a result or explicit status, both required cost baselines exist, and the full latency benchmark runs. If a target fails, report and fix the cause without tuning on the same test set.
8. **Finish the analyst interface and submission pack** in `frontend/`, `reports/`, and `demo/`. Gate: three required scenarios run live, clean checkout reproduces metrics, report is at most six pages, backup video is at most three minutes.

Use a new locked test set if model or threshold changes follow inspection of the original test outcomes. Keep the original results in the experiment log. Do not silently report a repeatedly tuned test as held out.

## Schedule and responsibilities

The live [portal](https://techfest.org/competitions/Agentic-AI) lists the abstract deadline as 30 November 2026, shortlist as 4 December, and finals as 15–18 December. Exact submission time and our final presentation slot remain unknown. Aim to finish the abstract on 29 November to preserve a buffer.

| India dates | Work | Exit condition |
| --- | --- | --- |
| 28–29 Nov | Review this plan, confirm skills, finalise abstract and one-page diagram | Specific, truthful submission draft within word limit |
| By 30 Nov | Leader checks portal requirements and submits once | Submission receipt retained by team |
| 1–4 Dec | Contract, mock bank, complete rules API, mandate/execution checks | End-to-end local baseline |
| 5–8 Dec | Human collection, script/LLM runners, split freeze | Dataset minimum and provenance audit pass |
| 9–11 Dec | Models, calibration, ablations, latency optimisation | Frozen evaluation and honest results table |
| 12–14 Dec | Report, UI integration, live rehearsal, backup recording | Submission pack complete before earliest finals date |
| 15–18 Dec | Present in assigned slot | Live demo and Q&A |

Proposed allocation for the four-person team: bank/API/security; UI/event collection; generators/data; models/evaluation/report. Confirm assignments from actual skills before naming owners. Each workstream uses the shared contract. This is a team plan, not an instruction to run autonomous sub-agents.

The first coding session should finish tasks 1 and the smallest part of task 2: one fictional payment, a chronological event log, and three scoring fixtures. This is the concrete foundation for every later result.

## Open assumptions to resolve during work

- Confirm the portal's exact submission cutoff, upload format, and diagram attachment rules before final upload.
- Confirm each member's skills and available time. The abstract draft does not claim experience that has not been supplied.
- Confirm access to an LLM for actual agent sessions and declare any paid/closed generation dependency.
- Recruit volunteers with written consent early. Do not replace missing human sessions with simulations.
- Confirm target laptop hardware and maximum event volume, then record both in the benchmark.
- Keep the six-page report focused on Problem 2. No production banking, compliance, or real-world fraud-rate claim is justified by this prototype.
