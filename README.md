# Antonlayer

Antonlayer is a local Know Your Agent (KYA) prototype for Problem Statement 2 of the Perfios × IIT Bombay Techfest 2026 hackathon.

It has a working mock payment flow, chronological event log, scoring API, and analyst workbench. It checks real local Ed25519 signatures and mandate limits before it permits a fictional payment.

**Status, 28 November 2026:** collection runners, an immutable dataset pipeline, trained actor/risk models, and frozen evaluation are implemented. The included development release mixes simulated traces with actual HTTP and local Qwen sessions. It contains **zero consented human sessions** and does not meet the competition data gate. See [the measured results](reports/development-v1/results.md), [their limits](reports/development-v1/interpretation.md), and [the collection/model guide](docs/data-and-models.md).

## Run locally

Use Python 3.14, Node.js 24, and [uv](https://docs.astral.sh/uv/). From the repository root:

```sh
make setup
make run
```

Open [the workbench](http://127.0.0.1:8000) or [the API reference](http://127.0.0.1:8000/docs). The server binds to localhost. SQLite state and generated private demo keys stay in the ignored `.antonlayer/` directory. Keep that directory to retain sessions across restarts.

For frontend development, run `make api` and `make dev` in separate terminals. The Vite interface is at [port 5173](http://127.0.0.1:5173) and proxies `/v1` to the API on port 8000.

## Try the flow

1. Start a manual session. Select a payee and enter an amount.
2. Select **Review payment**. Inspect the actor estimate, mandate result, action, and reasons.
3. Select **Confirm transfer** when the decision allows it. The fictional balance changes once and a receipt is saved.
4. Try **Authorized agent**. Its signed request is inside the approved fixture mandate.
5. Try **Compromised agent**. Its valid agent signature requests an unapproved payee. The payment gate blocks execution.
6. Export the session JSON. Events include server-assigned times and sequence numbers. Keystroke telemetry accepts counts, never entered text.

A new payee can trigger step-up. The local approval control binds that approval to the reviewed payment. Missing delegation still requires a mandate and a new proposal. Hold and block decisions do not execute. Editing a reviewed payment or changing authority requires a new review.

All login, principal approval, and agent enrollment controls are local simulations. This build has no production authentication or real bank integration. The default server uses uncalibrated rules. The optional trained server uses risk calibration fitted on development validation data. Do not expose the demo server to a network or count its fixtures as observed human/LLM sessions.

Run the trained model preview at [port 8002](http://127.0.0.1:8002):

```sh
make run-trained
```

To reproduce training, test metrics, and the 10,000-call benchmark from the frozen release, use a new run name:

```sh
make reproduce RUN=reproduction-v1
```

This command uses local CPU inference. It makes no LLM or paid API calls. Existing dataset releases and experiment outputs cannot be overwritten.

## Research utilities in the app

Open [Research Lab](http://127.0.0.1:8002/#lab) on the trained preview, or select **Research lab** in the normal workbench. It provides:

- HTTP, local LLM, and simulation runners with live jobs, logs, failure retention, and cancellation.
- Prior-task controls for collecting actual session proposal history.
- Consented participant task links, progress, and manual human attestation.
- Collection inspection, sample checksums, extracted features, tool audits, validation, and split freezing.
- Training, calibration, evaluation, and CPU benchmarking from frozen releases.
- Result comparisons, source and hard-mode slices, confusion/reliability plots, policy costs, prediction filters, and ZIP/CSV exports.
- A model selector for the payment workbench.

See [the Research Lab guide](docs/research-lab.md) for the full operating flow. The data minimum and model limits remain visible in the interface.

## Verify

```sh
make test
make check
make smoke
```

`make smoke` requires the running API. It exercises all three HTTP scenarios, attempts execution, checks balances, and verifies idempotent retries. The automated backend tests also cover bad logs, signature tampering, authority failure, decision expiry, revocation, replay, step-up, cumulative budget, and frequency limits.

Export fresh event-list fixtures for the standalone scoring endpoint:

```sh
uv run python -m scripts.smoke --score-only --export .antonlayer/fixtures
curl -sS http://127.0.0.1:8000/v1/score \
  -H 'Content-Type: application/json' \
  --data-binary @.antonlayer/fixtures/legitimate-agent.events.json
```

Regenerate fixtures after their signatures expire, after authority changes, or after execution consumes their nonces. Recipe files in `fixtures/` remain stable; generated session IDs, keys, tokens, and times vary. The scorer makes no outbound network or LLM calls.

## Project map

| Path | Role |
| --- | --- |
| `backend/models.py` | Pydantic event and decision contracts |
| `backend/scoring.py` | Separate actor/risk inference, expected-cost policy, reasons |
| `backend/predictor.py` | Checksum-verified JSON model loading and CPU inference |
| `backend/lab.py` | Research API, persistent job control, inspection, exports, and model selection |
| `scripts/lab_worker.py` | Fixed collection, freeze, training, evaluation, and benchmark jobs |
| `frontend/src/ResearchLab.tsx` | Collection desk, dataset tools, experiment inspector, and live job monitor |
| `backend/security.py` | Local issuer/agent keys and signed authority checks |
| `backend/bank.py` | SQLite sessions, events, proposals, approvals, atomic execution |
| `backend/main.py` | FastAPI routes, body limit, timing, built frontend |
| `frontend/` | React/TypeScript/Vite workbench; locally bundled fonts |
| `fixtures/` | Three synthetic scenario recipes; no model target labels in event fields |
| `schemas/` | Exported input/output JSON schemas; regenerate with `make schemas` |
| `tests/` | Backend contract, execution, and security tests |
| `generators/` | Actual HTTP/local Ollama runners, human handoff, explicit simulations |
| `dataset/` | Immutable records, prefix-only features, grouped split freeze |
| `data/releases/development-v1/` | Frozen events, separate labels, public verification keys, audit lineage |
| `training/` | Training, separate held-out calibration, validation-only selection |
| `artifacts/development-v1/` | Selected JSON models, selection evidence, model card |
| `evaluation/` | Policy baselines, slices, grouped bootstrap, CPU handler benchmark |
| `reports/development-v1/` | Final test metrics, predictions, plots, latency, experiment hashes |

## Research and next work

| Document | Purpose |
| --- | --- |
| [Research review](docs/research-review.md) | Review of all 13 brief pages, the research dossier, source checks, and gaps |
| [Build plan](docs/build-plan.md) | Architecture, contracts, dataset, evaluation, ordered tasks, and schedule |
| [Event/API contract](docs/event-contract.md) | Implemented endpoints, score meaning, trust boundaries, and sample use |
| [Implementation record](docs/implementation.md) | Completed scope, validation evidence, and remaining work |
| [Collection and model guide](docs/data-and-models.md) | Collection protocol, consent handoff, split rules, reproduction, limitations |
| [Round 1 abstract draft](docs/round-1-abstract.md) | Proposed submission text and items to confirm before submission |

Next work is consent-based human collection and a larger, more diverse observed agent dataset. Freeze a new release before further model changes. The Round 1 abstract is due on **30 November 2026**, according to the inspected [competition portal](https://techfest.org/competitions/Agentic-AI). Its exact cutoff time was not shown.

Research source: [Perfios BFSI notebook](https://notebook.google.com/notebook/92388c89-0280-493b-91dc-b687a6b27df5).
