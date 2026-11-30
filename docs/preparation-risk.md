# First-payment risk and actor reliability

The v8 study uses `event-prefix-preparation-v5`. It keeps all previous records in train. It freezes new scenario groups before training. Known note formats occur in all four roles. The model comparison uses the same new test records for both models.

The previous release calibrated on familiar notes only. Its LLM calibration compromise rate was 50%. The test rate was 8.75%. The new split includes both known formats in calibration and selection. The report discloses the outcome counts for each role and format. This measures new scenarios within known formats.

## Risk model

The learned risk path now has candidates for a first payment. An observed workflow must contain session start, mandate approval, page view, and a target proposal. The gate reads event structure. It does not read the actor label, client channel, collection name, or signed task. Other inputs keep the previous risk model.

The model can compare planning time with decision time within the current preparation. It also sees preparation counts, prior payment features, and event patterns. It never sees the authorized recipient or amount as a goal feature. Signed-task risk remains a separate path.

Candidates use logistic regression, random forests, or extra trees. Calibration uses validation calibration. Selection uses validation selection. A candidate must preserve LLM recall at the fixed 0.5 diagnostic threshold. Its false-flag rate must be within 0.03 of the previous model. The v8 guard required both legitimate hold and block rates to stay at or below the previous rates. It retained the previous risk model. Some better detectors moved old blocks into holds and failed that guard. The v9 confirmation run instead limits total holds plus blocks. It also limits blocks separately. The report still shows any increase in raw holds. Selection first maximizes recall, then minimizes matrix loss and profile log loss. The previous model remains a candidate.

The fixed 0.5 threshold is a diagnostic. The runtime uses the unchanged cost matrix. A threshold change does not count as a model gain.

## Actor reliability

Actor candidates compare event features and preparation features. They compare raw probabilities and held-out probability calibration. Selection uses proper probability loss with human-proxy and observed-agent recall guards.

The hard-mode generator is unchanged. It gives benign hard agents human-like traces. A passive model cannot reliably recover an implementation identity that the trace does not reveal. The report always shows raw actor F1 and benign automation recall.

The app now distinguishes an unresolved actor from a confident subtype estimate. It shows likely automation when aggregate agent probability is high but the subtype is uncertain. Verified delegation stays separate. An unresolved outcome is not a correct bot detection. A verified request does not prove the hidden producer or implementation.

The report shows false confident-human assertions, actor Brier score, log loss, and unresolved coverage. It also shows the unchanged-definition classification errors. Reduced false certainty can improve reliability while raw identification remains weak.

## Confirmation policy

Policy `approval-review-v0.4` converts a model hold into exact principal confirmation. It keeps the existing recipient-change and missing-history rules. It never auto-allows a payment. Invalid authority, task mismatch, replay, scope, state, and budget failures keep priority.

The comparison separates raw model actions, the new model with the old confirmation rule, the new model with the new rule, and full signed-task enforcement. A hold removed by confirmation is a policy effect. It is not better model detection.

## Evidence and limits

The study uses fixed local collection attempts. Numeric and invoice-reference versions of the same no-history scenario share split groups. Quarantined failures remain recorded. They are not replaced.

Training is reproduced with all test files absent. New evaluation IDs, sessions, groups, and fingerprints are checked against all previous releases. Tokens, channels, and IDs must not change behavioural predictions. Published baseline points must replay exactly.

There are no consented human sessions. Host load and local model speed can change timing. These results do not establish production accuracy. The documented latency target is p95 below 100 ms on a laptop CPU, excluding network time.

## Fresh test confirmation utility

The Lab API supports `split_strategy: "fresh_test_reference_roles"`. Set `reference_release` to an existing preparation release. Select only new raw collections. The freeze job copies train, validation calibration, and validation selection files without changing their bytes. It excludes the reference test. All new records become the test set. The manifest records the reference hash, reused roles, excluded test IDs, and fresh test IDs.

The utility rejects overlap in sample IDs, session IDs, group keys, or behavioural fingerprints. The audit also checks the new test against every earlier release. Existing releases cannot be overwritten.

The v9 run reuses v8 development roles. It does not claim fresh validation data. Model selection may use those development roles. The v9 test remains separate from fitting, calibration, and selection. The audit reproduces the selected bundle with all test files absent.

## Guarded LLM route

The v9 test exposed two regressions. A risk model fitted on LLM sessions missed scripted compromises when applied to all observed sessions. A new actor fit also increased human-proxy classification errors. The v9 report keeps those results.

The v10 recipe applies the new risk path only when the raw parent model assigns LLM probability of at least 0.8. The preparation scaffold must also be present. Other inputs keep the exact parent risk score. The gate uses learned event features. It does not use source labels, channels, or authority tokens. Validation selection must preserve observed-agent and scripted-compromise recall as well as LLM recall.

The v10 actor keeps the parent weights and class decisions. It fits a scalar temperature on calibration records whose parent prediction is human. The transform preserves the order of class probabilities. Other actor probabilities stay unchanged. Validation selection chooses the calibrated or raw version by probability loss. This is actor recalibration. It is not evidence that a human-like agent was identified.

The audit checks every raw actor class against the parent on the new test. It also checks exact risk equality outside the learned LLM gate. Both opened v8 and v9 tests stay out of training, calibration, and model selection. All new test groups are checked against all earlier releases.

## Conservative ensemble experiment

The v10 fresh test reduced LLM false flags from 17/58 to 4/58. It also reduced compromise recall from 20/36 to 18/36. That candidate did not replace the active model.

The v11 recipe keeps every previous risk flag. Inside the learned LLM class route, it uses the maximum of the parent risk and the new branch. Outside that route, it keeps the parent risk. The class route uses the parent actor argmax. The actor recalibration still preserves all class decisions.

The maximum of calibrated branches is not a calibrated posterior. The app labels it as a conservative score. The audit reports the new branch alone as well as the ensemble. It also reports raw holds and blocks. A lower hold count caused by more blocks is not a friction gain.

Validation selection allows at most one extra LLM false flag among 29 controls. It permits no extra legitimate LLM holds plus blocks or blocks. It preserves observed, scripted, and LLM recall. The selected validation ensemble detects 8/11 compromises versus 5/11. It has 7/29 false flags versus 6/29. Holds remain 10 and blocks remain 8. A new test must check whether this trade-off carries over.

## Final v11 test

The final test has 1,151 new sessions, including 95 accepted local LLM sessions. One tool failure stays quarantined. The reference development roles remain fixed. All opened v8, v9, and v10 test sessions stay excluded.

The parent detects 19/36 LLM compromises with 17/59 false flags. The new branch alone detects 23/36 with 2/59 false flags. The conservative ensemble detects 25/36 with 17/59 false flags. Its six extra detections all occur on first payments. History detection stays at 10/18. The paired group interval for the ensemble recall gain is +2.4 to +36.9 percentage points. Its AUC increases from 0.705 to 0.808.

Raw legitimate LLM holds increase from 26 to 27. Raw blocks stay at 19. The score model does not fix those holds. On all observed sessions, policy v0.4 changes post-rule legitimate holds from 18 to 0 by requiring exact approval. Three blocks remain without trusted task context. Full signed-task enforcement permits 107/107 legitimate goals and blocks 84/84 mismatches. Those authority results are separate from model gains.

Benign hard-mode detection stays at 0/113. False confident-human assertions fall from 62 to 0. All these benign agents become unresolved. Human-proxy classification errors stay at 1/320. Their actor Brier score worsens from 0.078 to 0.160 as confidence falls. This trade-off must remain visible. There are no consented human sessions.

Evaluation needed a non-numeric schema repair for the new calibration-status string. The first attempt wrote no predictions. The registered amendment keeps the trained bundle, dataset, scoring math, and policy unchanged. The source archive and job journal retain the failed attempt. A later test-call repair supplies the required bank context; it does not change runtime scoring. See the post-evaluation check record and the original verification report.
