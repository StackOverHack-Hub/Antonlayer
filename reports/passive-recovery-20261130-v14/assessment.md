# Deployment assessment

The candidate remains a research artifact. The active model stays at v13. The confirmation flow uses the new one-action route with the unchanged active model.

The fresh test has 1,104 sessions: 96 local LLM, 48 script, and 960 simulated. There are zero consented human sessions.

The older unguarded refit detects 19/48 LLM compromises. The served parent detects 26/48. The new guarded candidate also detects 26/48. The parent floor prevents the regression, but there is no learned detection gain beyond the served parent. False flags remain 10/48. Raw legitimate holds rise from 25 to 26. The candidate is not promoted.

Benign hard-mode passive detection stays at 1/105. Human-proxy false automation stays at 1/320. The unchanged generator gives these hard-mode agents the same passive event distribution as human proxies. Signed origin identifies the delegated requests, but it does not count as passive detection.

Required legitimate reviews remain 670 before and after. Compared with a fixed-weight v0.4 counterfactual, v0.5 still adds 16 review classifications on this test. The UI fix does not waive them. It removes the duplicate post-review action: an explicit approval and execution now happen in one checked database transaction. Live paired flows verify two principal actions become one, with the same refusals, ledger changes and idempotency.

The backend suite passes 132 tests. Twenty live workflow cases pass. The main benchmark has 10,000 calls and measures 18.6 ms p95. Training reproduces with no test or lineage files present. All 1,104 passive scores meet the parent floor; 960 unsupported traces retain the exact parent score. Invoice and producer-claim perturbations preserve passive predictions in all 1,104 stress cases.

Read [the frozen comparison](interpretation.md), [model selection](../../artifacts/passive-recovery-20261130-v14/selection.json), and [the evidence packet](study-evidence.json). The model weights and all earlier reports remain unchanged.
