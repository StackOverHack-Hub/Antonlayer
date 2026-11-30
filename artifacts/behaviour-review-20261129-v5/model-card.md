# Antonlayer model run

Data scope: **development_mixed**.

Dataset hash: `2d9c0bcfb2056e9a361084228f8604ce9c2d0dadad3ecafd6b22729fc797cf8e`.

Actor: forest-hard4-human4; risk: logistic. Model selection used validation selection only. Risk sigmoid calibration used separate validation calibration groups. Test labels were not read by training.

The deployed actor feature list excludes client channel, IDs, tokens, framework, provenance, and labels. The metadata ablation is a separate artifact. Calibration applies only to the declared data distribution. Serving reports an authority-assisted actor estimate when a fresh registered-agent signature is verified. The signature binds delegation but does not prove the producer of the full session. The behavioural actor estimate remains visible. Agent subtype is still an estimate. The actor threshold is fitted on separate human-proxy calibration records and does not rescale probabilities. Selection prioritizes human recall and reports the hard-mode tradeoff. Without exact verified task approval, recipient changes and payments without history require transaction-bound confirmation. This changes the action policy, not the risk label or probability. Hard authority failures cannot be approved away. Behaviour-only risk uses event and proposal-history features without signed task evidence. Risk training scope: observed_task_intent. Verified task agreement is an authorization signal, not independent fraud evidence. Runtime risk routing: Task model with verified task; otherwise supported-history model only for >=2 prior proposals, recipient concentration >=0.75 and prior amount CV <=0.25; fixed v2 background elsewhere. Simulated traces do not establish real human/agent detection or real fraud performance.
