# Antonlayer model run

Data scope: **development_mixed**.

Dataset hash: `e8a84f5ef1de3634b54d65143c83576a6e6b26af4be4d07d4b8d724addcf50ac`.

Actor: forest; risk: forest. Model selection used validation selection only. Risk sigmoid calibration used separate validation calibration groups. Test labels were not read by training.

The deployed actor feature list excludes client channel, IDs, tokens, framework, provenance, and labels. The metadata ablation is a separate artifact. Calibration applies only to the declared data distribution. Simulated traces do not establish real human/agent detection or real fraud performance.
