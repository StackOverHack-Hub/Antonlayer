# Passive recovery: fresh frozen results

Dataset `9efffb9601b144c785e2ac8966d82076ee9c3bb1163b67046c3acd364f5354bc`. Model `trained-637c06c8186867fd`. Roles: {'test': 1104, 'train': 26669, 'validation_calibration': 627, 'validation_selection': 608}.

Fresh test: 96 actual local LLM sessions, 48 actual script sessions, and 960 simulated traces. Zero consented human sessions.

## Passive risk: model controls

| Same fresh LLM test | Caught / compromised | False flags / legitimate | Raw legitimate holds / blocks | Brier |
| --- | --- | --- | --- | --- |
| Previous unguarded refit | 19 / 48 | 3 / 48 | 24 / 3 | 0.225542 |
| Previous served passive score | 26 / 48 | 10 / 48 | 25 / 10 | 0.186692 |
| Previous refit with parent floor | 26 / 48 | 10 / 48 | 26 / 10 | 0.185723 |
| New head alone | 17 / 48 | 2 / 48 | 9 / 2 | 0.273600 |
| New served parent-floor score | 26 / 48 | 10 / 48 | 26 / 10 | 0.186363 |

Selected recovery head: `logistic-positive1-penalty1`. All 1104 fresh test scores meet the parent floor. There are zero score-floor violations. 960 traces outside the observed workflow retain the exact parent score.

The parent floor prevents loss of prior detections. It is an ensemble architecture change. The old-refit-plus-floor control shows how much recovery can occur without learning a new head. The paired 95% group-bootstrap interval for LLM recall change versus the served parent is [0.0, 0.0]. A zero or negative lower bound does not establish a reliable recall improvement.

History LLM detection: previous unguarded refit 18/36; served parent 18/36; new parent-floor model 18/36.

The new head uses the same passive features. It does not use invoice fields, signed goals, audit goals, actor labels, or control-channel claims as inference inputs. Train weights balance source, workflow and outcome groups. Positive weights and score penalties are selected only on development roles. The maximum of branches is a diagnostic score. It is not a calibrated fraud posterior. Missing goal evidence still makes the primary intent estimate unavailable.

## Verified goals and authority

With verified goals, the old model catches 48/48 LLM compromises, and the new model catches 48/48. False flags are 0 and 0. This control remains separate from passive model changes.

Goal matching checks the current issuer, principal, agent, session, active task, expiry and replay state. Invoice fields cannot authorize or lower the risk of a goal mismatch. A correctly signed goal does not certify an invoice issuer or its business validity. The approval endpoint is a local mock.

## Actor results and identifiability

Actor selection chose `parent`. Benign hard-mode passive automation estimates change from 1/105 to 1/105. Human-proxy false automation changes from 1/320 to 1/320.

Signed-origin automation estimates on those hard-mode traces are 105 before and 105 after. These are credential results, not passive actor detections or script-versus-LLM identification.

The unchanged simulator shares a passive event distribution between benign hard-mode agents and human proxies. Changing producer claims and tokens alone leaves the passive feature vector unchanged. Independent actor information is absent in this comparison. More training cannot guarantee recovery of that hidden label. The operating points below show the human false-positive cost of lower automation thresholds. They do not change the deployed actor threshold.

| Actor model | Automation threshold | Hard benign detected | Human proxies falsely flagged |
| --- | --- | --- | --- |
| new_passive | 0.2 | 105 / 105 | 320 / 320 |
| new_passive | 0.3 | 60 / 105 | 169 / 320 |
| new_passive | 0.4 | 9 / 105 | 13 / 320 |
| new_passive | 0.5 | 2 / 105 | 4 / 320 |
| new_passive | 0.6 | 0 / 105 | 0 / 320 |
| new_passive | 0.8 | 0 / 105 | 0 / 320 |
| parent_passive | 0.2 | 105 / 105 | 320 / 320 |
| parent_passive | 0.3 | 60 / 105 | 169 / 320 |
| parent_passive | 0.4 | 9 / 105 | 13 / 320 |
| parent_passive | 0.5 | 2 / 105 | 4 / 320 |
| parent_passive | 0.6 | 0 / 105 | 0 / 320 |
| parent_passive | 0.8 | 0 / 105 | 0 / 320 |

## Reviews and explicit confirmation actions

The decision policy remains approval-review-v0.5. The new endpoint does not waive a required review. A user can approve and execute the exact reviewed payment with one explicit action. The older UI used two actions: approve, then confirm transfer. The new route checks the current decision, transaction digest, state version, expiry, mandate, balance and idempotency in one database transaction. A failed execution cannot leave an approval committed. The route is excluded from the agent tool allowlist.

Required legitimate step-up classifications on the same fresh test: 670 before and 670 after. Legitimate blocks: 0 and 0. This is separate from the UI reduction of two post-review actions to one.

With the same new weights, the older v0.4 policy would require 654 legitimate reviews. Current v0.5 requires 670. Those extra review classifications remain a policy cost. They have not been relabelled as model gains or silently waived.

Current policy abstains on 960 test sessions. Their numerical scores in the standard evaluation are marked as legacy diagnostics. They do not count as coverage by the primary estimator.

## Frozen collection and verification

Observed attempts: 264. Accepted: 264. Quarantined: 0. Failed attempts remain recorded and are not replaced. Local Qwen3 4B was used. No paid or cloud inference was used.

The earlier development roles remain fixed. The opened v13 test is excluded. New linked groups and fingerprints are checked for overlap. Model fitting reproduces exactly with test and lineage files absent. 70 older model/report artifacts preserve their hashes.

The 10,000-call mixed handler benchmark p95 is 18.599 ms. The target is below 100 ms, excluding network. These synthetic probes are not research sessions. See the separate signed-goal workload and live-workflow evidence.

The results do not establish performance on real customers, unknown invoice attacks, or a production bank. Passive risk misses, hard-mode ambiguity, and mandatory review counts remain visible. No abstention or uncertainty label is counted as a correct passive detection.
