# Antonlayer

Antonlayer is a local Know Your Agent (KYA) prototype for Problem Statement 2 of the Perfios × IIT Bombay Techfest 2026 hackathon.

It has a working mock payment flow, chronological event log, scoring API, and analyst workbench. It checks real local Ed25519 signatures and mandate limits before it permits a fictional payment.

The current `kya-score-v1.1` contract always returns a numeric trust score and its evidence basis. Insufficient evidence gives trust zero and a required review; the risk probability stays unavailable. The response exposes the matrix minimum and any policy override. The [version 2 requirement audit](reports/requirements-holdout-20261130-v16/requirements-v2.md) passes 18 of 22 checks on a fixed-model external holdout. It replays every prediction and checks frozen provenance, matrix losses, all reported slices, and the paired group bootstrap. Full acceptance remains incomplete because there are no consented human sessions. Read the [requirement checklist](docs/scoring-and-evaluation-requirements.md) and [participant collection guide](docs/participant-collection.md). The current code passes 156 tests and the frontend build.

**Status, 30 November 2026:** v15 is evaluated on a fresh frozen 1,200-session test: 192 local Qwen sessions, 48 script sessions, and 960 simulated traces. Collection adds 384 local LLM sessions and 96 script sessions across development and test, with no quarantines. The release has 29,344 records and zero consented human sessions.

**The candidate is not promoted. The active model remains v13.** Passive LLM detection is 37/72 for both models. False flags stay at 29/120. Raw legitimate LLM holds and blocks stay at 55 and 33. The candidate recovers none of the original 22 misses. Sequence features did not win selection. Benign hard-mode passive detection stays at 0/106; human-proxy false automation stays at 2/320 on this same test.

The concrete fix is approval retention. Rescoring no longer clears a current approval for the exact same payment. Paired workflows need one approval event instead of two, with the same v13 weights. The UI shows **Approval current**. Changed payment, authority, model, policy, scoring contract, or expiry still requires confirmation. Initial legitimate review classifications stay at 676/820. This is a workflow improvement, not a model gain or a waived review.

The current suite passes 149 tests. Twenty candidate workflow cases and six paired current-application checks pass. Handler p95 is 26.1 ms over 10,000 calls. Read the [deployment assessment](reports/passive-sequence-20261130-v15/assessment.md), [full comparison](reports/passive-sequence-20261130-v15/interpretation.md), and [sequence study guide](docs/passive-sequence.md). The updated local review build is available at [port 8004](http://127.0.0.1:8004/#lab). Earlier frozen artifacts remain unchanged.

## Run locally

Frozen JSONL datasets and prediction logs use [Git LFS](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-git-large-file-storage). Install Git LFS before cloning. For an existing clone, run `git lfs install` and `git lfs pull` before using a frozen release.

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
make run-trained RUN=authenticated-context-20261129-v13
```

To reproduce training, test metrics, and the 10,000-call benchmark from the frozen release, use a new run name:

```sh
make reproduce DATASET=data/releases/passive-sequence-20261130-v15 RUN=passive-sequence-reproduction-v1
```

This command uses local CPU inference. It makes no LLM or paid API calls. Existing dataset releases and experiment outputs cannot be overwritten.

## Research utilities in the app

Open [Research Lab](http://127.0.0.1:8002/#lab) on the trained preview, or select **Research lab** in the normal workbench. It provides:

- HTTP, local LLM, and simulation runners with live jobs, logs, failure retention, and cancellation.
- Prior-task controls and genuine, forged, or missing invoice scenarios.
- Explicit risk abstentions, invoice-goal conflict reasons, and separate verified-origin verdicts.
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

For the trained preview, run `uv run python -m scripts.smoke --base-url http://127.0.0.1:8002`. It checks refusal before confirmation, exact-payment approval, execution, balances and idempotent retries. Learned actor estimates are recorded separately from hand-written fixture identities; mismatches remain visible. Rules still have strict fixture-label checks. `uv run python -m scripts.check_trained_workflows` also checks signed-task recipient/amount changes and redirections without executing transfers. These authorization checks do not establish behavioural identity or fraud-detection accuracy.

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
| [Behavioural model study](docs/behaviour-models.md) | Hard-mode limits, behaviour-only risk, delegation evidence, and matched tool controls |
| [Collection and model guide](docs/data-and-models.md) | Collection protocol, consent handoff, split rules, reproduction, limitations |
| [Round 1 abstract draft](docs/round-1-abstract.md) | Proposed submission text and items to confirm before submission |

Next work is consent-based human collection and a larger, more diverse observed agent dataset. Freeze a new release before further model changes. The Round 1 abstract is due on **30 November 2026**, according to the inspected [competition portal](https://techfest.org/competitions/Agentic-AI). Its exact cutoff time was not shown.

Research source: [Perfios BFSI notebook](https://notebook.google.com/notebook/92388c89-0280-493b-91dc-b687a6b27df5).

[Preparation timing and model-only comparisons](docs/joint-behaviour-models.md) describes the new feature contract, validation guards, and separation of model gains from confirmation effects.

[First-payment risk and actor reliability](docs/preparation-risk.md) describes the v8 model guards, grouped splits, unresolved actor results, and separate hold-to-confirmation rule.
