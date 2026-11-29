# Antonlayer model run

Data scope: **development_mixed**.

Dataset hash: `4770c3e02cfd853de4613b55e8b8c1967ececcd4378ed7d1fb95a94b89c89591`.

Actor: forest; risk: forest. Model selection used validation selection only. Risk sigmoid calibration used separate validation calibration groups. Test labels were not read by training.

The deployed actor feature list excludes client channel, IDs, tokens, framework, provenance, and labels. The metadata ablation is a separate artifact. Calibration applies only to the declared data distribution. Simulated traces do not establish real human/agent detection or real fraud performance.
