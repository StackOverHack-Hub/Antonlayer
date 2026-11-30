# Scoring and evaluation requirements

This checklist covers Problem Statement 2. The supplied Blueprint is a generated study guide. The official brief mapping is in [the research review](research-review.md). A completed check requires current evidence. A development result does not establish real bank performance.

| Requirement | Acceptance evidence |
| --- | --- |
| Ordered session JSON | API rejects mixed sessions, duplicate events, and reversed time or sequence. |
| Three actor classes | Report behavioural macro-F1, per-class recall, class counts, and a confusion matrix. Report verified-origin results separately. |
| Numeric trust score | Every valid score response contains an integer from 0 to 100 and its evidence basis. |
| Four policy actions | Allow, step-up, hold, and block have tested execution effects. |
| Plain-language reasons | Every decision has reasons. Reasons for the enforced action come first. |
| Cost matrix | Report all four expected costs when a risk estimate is available. Show the minimum-cost action and each policy override. |
| Fraud ranking | Report ROC-AUC and PR-AUC, outcome counts, and separate diagnostic-score and public-estimate coverage. |
| Policy evaluation | Compare the same payments and amounts with allow-all and rules. Report cost per 1,000 sessions and legitimate-user friction. |
| Required data | At least 1,000 observed labelled sessions, including at least 50 consented manual human sessions. Simulation does not count towards these totals. |
| Generalisation | Test an agent framework or attack configuration absent from train, calibration, and selection. Preserve related groups. Include matched legitimate controls. |
| Latency | Measure p50 and p95 on a laptop CPU. Include parsing, validation, state, signatures, features, inference, policy, and response encoding. Exclude network time. Require p95 below 100 ms. Report maximum accepted input and concurrency separately. |
| Reproduction | Preserve source, model and dataset hashes, split roles, collection audit, and the test-opening order. |

## Numeric score and uncertainty

The score is a policy trust index. It is not a probability that a payment is safe. With sufficient evidence, use `round(100 * (1 - risk_estimate))`. A hard authority failure gives zero. Insufficient evidence also gives zero, with `trust_score_basis: insufficient_evidence` and a required review. That zero does not assert fraud.

When the risk model abstains, `risk_probability` and expected costs stay null. The diagnostic model score remains separate. Do not insert a fictional probability to make the cost table complete. `cost_policy_status` explains whether the matrix was evaluated, evidence was insufficient, or there was no payment. A required authority check can override the matrix minimum.

Old saved decisions require a new score before execution under the revised contract. A contract change cannot retain old approval or extend its expiry.

## Human collection

Use Research Lab's participant task flow. Obtain written consent first. Keep the consent document outside this repository. Record opaque participant and consent references. Each person must operate the interface manually with fictional account data. Keep all sessions from one participant in one partition.

At least 50 sessions are required; 50 distinct people are not required by the recorded brief. For example, ten volunteers can each complete five tasks. This is a collection plan, not collected data. The gate stays failed until real records exist. The collector cannot independently prove identity or consent; the operator must attest to both.

Do not tune after opening the locked test. If a metric or data gate fails, keep the failure visible and register a new experiment before changing a model.

## Verify the recorded evidence

The version 2 audit reads the frozen labels, amounts, provenance, and groups. It compares those values with every prediction record. It calculates policy losses from the supplied matrix. It also replays the current scorer, recalculates every reported slice, and repeats the paired group bootstrap.

A report cannot establish human collection by changing a prediction's provenance. A score within the numeric range still fails if it differs from the scorer replay. A cost table must match the actual labels, amounts, and actions.

Run the audit with a new output name. Existing evidence cannot be overwritten:

```sh
uv run python -m evaluation.requirements \
  --dataset data/releases/requirements-holdout-20261130-v16 \
  --model artifacts/authenticated-context-20261129-v13/model.bundle.json \
  --report-dir reports/requirements-holdout-20261130-v16 \
  --out reports/requirements-holdout-20261130-v16/requirements-new-check.json
```

Exit code 1 means at least one requirement remains incomplete. Inspect the JSON or Markdown output for the failed checks. The current [version 2 audit](../reports/requirements-holdout-20261130-v16/requirements-v2.md) has four failed checks. All four require genuine human collection and evaluation. It does not certify identity or consent; the operator must verify both before collection.
