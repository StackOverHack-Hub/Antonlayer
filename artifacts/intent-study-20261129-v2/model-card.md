# Antonlayer model run

Data scope: **development_mixed**.

Dataset hash: `ebf91c0548a46a17beb6a84104e175e9683d4e9356e72ddfa762ce6084ce32f7`.

Actor: forest; risk: logistic. Model selection used validation selection only. Risk sigmoid calibration used separate validation calibration groups. Test labels were not read by training.

The deployed actor feature list excludes client channel, IDs, tokens, framework, provenance, and labels. The metadata ablation is a separate artifact. Calibration applies only to the declared data distribution. Risk training scope: observed_task_intent. Verified task agreement is an authorization signal, not independent fraud evidence. Simulated traces do not establish real human/agent detection or real fraud performance.
