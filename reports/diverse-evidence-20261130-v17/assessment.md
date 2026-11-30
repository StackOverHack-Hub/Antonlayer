# Diverse local evidence assessment

The candidate is not promoted. The active model remains v13. The decision policy is unchanged.

The fresh frozen test has 1128 sessions. Its observed LLM slice has 144 sessions. Registered test attacks use beneficiary-registry-v5, absent from the development cohorts. Collection used independent Qwen and Llama local weights, a custom JSON loop, and a LangGraph JSON loop. Both loops share the same bank tools and local inference backend.

| Same fresh test | Active v13 | Candidate |
| --- | --- | --- |
| Passive LLM compromises detected | 7/28 | 7/28 |
| Passive LLM misses | 21 | 21 |
| Legitimate LLM false risk flags | 36/116 | 36/116 |
| Benign hard-mode automation detected | 0/110 | 0/110 |

Selected risk: `summary-forest-positive2-offset-1` with `floor` mode. Selected actor: `parent`. The paired LLM passive recall-change interval is [0.0, 0.0]. A score change without a detection gain is not reported as a recovered compromise.

Verified-goal and operational results are separate in comparison.json. All abstentions, legitimate actions, raw holds and blocks, actor errors, and model/runner/history/invoice slices are reported there. Goal evidence is not a passive model gain. The new explicit task-approval flow creates a matching proposal in one transaction. It does not loosen the policy or expand a mandate.

Human snapshot: {"minimum_met": false, "participants": 0, "sessions": 0}. No automated run substitutes for a human session. Missing participant data leaves acceptance incomplete. Hard-mode simulator traces retain their overlapping distributions and cannot establish human-like agent identification.

The comparison uses the same records and unchanged policy for both models. Selection reads development roles only. The test was opened after the bundle was selected. Collection failures and pilots remain outside primary evaluation and are retained in the protocol journal and raw audit.

[Paired results](comparison.json) · [Requirement audit](requirements.md) · [Collection progress](../../data/collection-protocols/diverse-evidence-20261130-v17-progress.json)
