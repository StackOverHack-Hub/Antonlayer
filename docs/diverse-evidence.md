# Diverse evidence collection

The v17 study adds Qwen3 4B and Llama 3.2 3B local weights. It records each model digest. It uses a custom JSON tool loop and a LangGraph JSON tool loop. Both use the same Ollama backend and bank tools. This tests two orchestration paths, but does not cover all agent frameworks.

Development tasks include history reconciliation and invoice attachment attacks. Test tasks use a beneficiary registry attack that is absent from development. Each cohort includes control tasks. Invoice context is genuine, forged, or missing. Recurring and payee-change tasks include actual prior proposals by the same assigned actor. Failed prior tasks quarantine the full session. No transfer executes during collection.

A protocol fixes the model identities, cohorts, seeds, split procedure, source hashes, and analysis before primary collection. Pilots remain separate. Collection saves original model requests, responses, executed tools, and their hashes. Invalid native calls are retained as failures. The runner does not repair model output or manufacture successful proposals.

The frozen release retains previous development roles and excludes the preceding test. New groups enter development or test as declared. The existing actor and risk candidate grid uses train, calibration, and selection roles only. A fresh simulator test checks known hard-mode limits. Simulator records never count as human observations.

Run `uv run python -m scripts.run_diversity_study all` once. A completed protocol cannot be overwritten. Use the individual `collect`, `freeze`, `train`, and `evaluate` stages only to continue from completed stages. A partial cohort needs a recorded recovery. Never replace failed attempts.

The comparison reports passive model scores, verified-goal scores, and operational decisions separately. It compares both models on identical test records with unchanged policy. It includes model, runner, history, invoice, human, and hard-mode slices. A score change without a detection gain is not a recovered compromise. No candidate is promoted automatically.

The user selected synthetic human proxies for this run. The registered 960-trace simulator test remains unchanged. These records stay labelled as simulated. Genuine human collection is deferred, and human validation checks remain unmet. The scope amendment is saved with the protocol.

## Volunteer collection

Use the separate volunteer bank at `http://127.0.0.1:8007/#lab` while it is running. It uses fictional funds. It records page visits, click times, and key counts. It does not record typed text. Keep written consent and personal details outside the repository.

1. Obtain written consent before creating a participant task.
2. Open **Collect sessions** and find **Participant task desk**.
3. Enter collection `human-volunteers-v17`.
4. Enter an opaque participant reference, such as `volunteer-01`, and a consent reference, such as `consent-01`.
5. Start with task number `0`. Check the written-consent box. Select **Create task link**.
6. Give the displayed payee and amount to the participant. Select **Open task**.
7. Let the participant enter the values and select **Review payment**. Stop before confirming a transfer.
8. Return to the task desk. Verify actual manual completion. Select **Attest human & save** when the task shows **Ready**.
9. Repeat through task number `4`. Keep the same participant reference for that person.
10. Use a new participant and consent reference for each additional person.

The form advances the task number after creating a link. Check its value before creating the next task. A participant can stop before the operator saves the session.

Ten participants with five tasks each provide 50 sessions. Reserve `volunteer-09` and `volunteer-10` for test. The registered study fixes these references before collection. Keep every session from each participant in one partition. Do not use the reserved participants to select models or thresholds.

Check progress with `uv run python -m scripts.human_collection_status`. It reads saved records without changing them. Counts rely on operator attestations and do not prove identity or consent.

At freeze, the study copies saved human records without changing their event, audit, or consent references. It records the collection cutoff. Later sessions require another frozen release. If the required human data is absent, the report keeps acceptance incomplete.

## Exact task review

For agent payments, **Approve task and review** explicitly approves the selected payee and amount. The bank creates that approval and its proposal in one transaction. The UI then scores the proposal. A failure rolls back both changes. This action does not execute a transfer or expand a mandate. The LLM tool allowlist cannot call it.

This is a workflow change. It supplies principal evidence instead of lowering a risk threshold. Changed amounts, payees, authority state, expired approvals, and replayed approvals retain their existing controls. Passive model gains remain a separate measurement.
