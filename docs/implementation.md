# Implementation record

Date: 28 November 2026. The local mock bank now has collection runners, frozen data, selected development models, and evaluation artifacts.

The [Research Lab](research-lab.md) now exposes these operations in the application. It adds collection controls, participant tasks, sample and feature inspection, validation, release freezing, experiment jobs, comparisons, slice diagnostics, exports, and runtime model selection. Job state survives page reloads and API restarts. Cancellation and failures retain evidence. Optional prior tasks collect actual proposal history through the assigned script or local LLM actor.

Research Lab verification passed 65 tests, lint/format, the TypeScript/Vite build, and live HTTP payment execution checks. Browser checks launched actual HTTP and local Qwen collection, generated a separate 360-trace development batch, froze the selected collections, and completed training/evaluation with a 100-call software benchmark. The result inspector and runtime model selector were exercised. Further observed runs verified prior-task history and retained a mismatched LLM task in quarantine. No human research data was created by automated testing. The original frozen experiment and its hashes remain unchanged. See [the utility verification record](../reports/research-lab-verification.json).

## Implemented

- React/TypeScript payment workbench with fictional balance, payees, mandates, decisions, reasons, events, and JSON export.
- SQLite sessions, immutable payment proposals, saved decisions, approvals, receipts, and atomic execution.
- Strict Pydantic event/decision contracts, JSON schemas, body limits, and OpenAPI documentation.
- Ed25519 request/mandate verification with scope, amount, expiry, revocation, replay, budget, and frequency checks.
- Rules scoring by default, plus an explicit JSON model bundle for local trained inference. Neither serving path calls an LLM.
- Actual HTTP script collection, a local Ollama tool runner, consent-referenced human handoff, and a separately labelled development simulator.
- Checksummed raw records, quarantine evidence, duplicate-trace checks, and grouped train/validation/test membership.
- Logistic and forest candidate training. Separate validation groups fit the risk calibrator and select the actor/risk models. Test labels remain unopened during training.
- Frozen evaluation with source/configuration/hard-mode slices, five policy baselines, calibration plots, grouped bootstrap intervals, and a 10,000-call CPU benchmark.
- Human collection links that record actual interaction counts/times, preserve the assigned session, and stop at the payment proposal.

The three original demo recipes remain synthetic integration fixtures. The default server preserves the uncalibrated rules baseline. `make run-trained` opens the development model preview on port 8002. Its interface identifies the model scope and pending real-human validation. Signed authority still overrides model risk.

## Evidence

The [frozen release](../data/releases/development-v1/data-card.md) contains 1,200 simulated traces, 48 actual HTTP sessions, and 22 actual local Qwen3 4B sessions. It contains zero consented humans. The final LLM batch retained both unknown-risk task failures in quarantine. Early batches that skipped invoice reads were excluded before freezing.

The selected actor and risk models are forests. The train/calibration/selection/test counts are 755/131/128/256. An unchanged training run reproduced the exact JSON model bundle. Dataset hashes and all original experiment output hashes were verified.

The [test report](../reports/development-v1/results.md) records actor macro-F1 0.607 and risk ROC-AUC 0.839. These aggregate values mostly describe simulation. Hard-mode actor F1 is 0.019. Observed script/LLM risk AUC is 0.250/0.185 on only 4/12 test sessions. The models do not establish robust observed-agent detection. See [the interpretation](../reports/development-v1/interpretation.md).

The benchmark used an Apple M5 CPU. Aggregate handler p50/p95 was 2.12/54.01 ms. The maximum 2,000-event slice had p95 267.19 ms. Only the stated mixed workload met the 100 ms aggregate threshold. A separate fresh-app measurement corrects the original benchmark's warm first-replay label.

Verification passed: 58 backend/data/model/collector tests, Ruff checks/format, JSON schema export, and the TypeScript/Vite build. Tests cover deterministic authority and execution invariants, immutable data, duplicate detection, split isolation, inaccessible test labels during training, JSON inference parity, model checksums, calibration/selection roles, and model-change decision invalidation. Collector tests use temporary fixtures and are never counted as human research data.

The trained workbench was checked in the browser. It showed the development calibration scope and blocked a signed out-of-scope payment. No browser errors were reported. Earlier checks covered manual payments, mock step-up, idempotent execution, stale decisions, and desktop/mobile layouts.

No deployment, Git commit, paid inference, or external message was made.

## Remaining gates

Recruit volunteers with written consent. Expand observed agent collection, matched legitimate controls, and fictional account history. Use additional agent configurations and attacks. Improve hard-mode detection and maximum-log latency on new development data. Freeze a new locked test before selecting changed features or models.

Production authentication, independent agent signing/enrollment, key lifecycle controls, merchant-category mandate constraints, long-term behaviour features, analyst hold resolution, and the final submission pack remain open. Local approval controls are simulations. The development results cannot support bank fraud, compliance, or real-money claims.
