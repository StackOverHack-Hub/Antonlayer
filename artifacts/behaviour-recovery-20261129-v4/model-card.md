# Antonlayer model run

Data scope: **development_mixed**.

Dataset hash: `eea892ce07a957f3a618ef424ae05e378085f03d18a7a5fae1707de095860668`.

Actor: forest-hard2; risk: logistic. Model selection used validation selection only. Risk sigmoid calibration used separate validation calibration groups. Test labels were not read by training.

The deployed actor feature list excludes client channel, IDs, tokens, framework, provenance, and labels. The metadata ablation is a separate artifact. Calibration applies only to the declared data distribution. Serving reports an authority-assisted actor estimate when a fresh registered-agent signature is verified. The signature binds delegation but does not prove the producer of the full session. The behavioural actor estimate remains visible. Agent subtype is still an estimate. Behaviour-only risk uses event and proposal-history features without signed task evidence. Risk training scope: observed_task_intent. Verified task agreement is an authorization signal, not independent fraud evidence. Runtime risk routing: Task model with verified task; otherwise supported-history model only for >=2 prior proposals, recipient concentration >=0.75 and prior amount CV <=0.25; fixed v2 background elsewhere. Simulated traces do not establish real human/agent detection or real fraud performance.
