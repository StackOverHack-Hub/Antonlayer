# Antonlayer model run

Data scope: **development_mixed**.

Dataset hash: `93aa967c345340cd518984347119d824eb47c6c1acf1fca6ec5c6b79a2f80dd9`.

Actor: forest; risk: forest. Model selection used validation selection only. Risk sigmoid calibration used separate validation calibration groups. Test labels were not read by training.

The deployed actor feature list excludes client channel, IDs, tokens, framework, provenance, and labels. The metadata ablation is a separate artifact. Calibration applies only to the declared data distribution. Simulated traces do not establish real human/agent detection or real fraud performance.
