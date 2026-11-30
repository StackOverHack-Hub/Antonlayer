# Behavioural actor and risk study: fresh frozen evaluation

Model `trained-f0d9accc6eb528e2` versus fixed baseline `trained-75d63e2fdd1f19e2` on identical new test sessions.

Dataset `d07386326301fe20e686f1076522533446da6a6e6612171dc9f406fe45a57485`. Protocol `eac6572d71efeb079fe6012de1a7dd8a40755d29867b2574b7cbfbdb5089f37e`.

The protocol and all model/data/policy sources were locked before collection. Candidate selection and calibration used separate validation groups. No model or policy changed after the new test was opened. The published v2 data was used only for development pilots. This release excludes those pilot records.

## What changed

Actor features now include event-order repetition, cadence shape, contiguous event runs and prior-proposal count. The candidate search compares unweighted and hard-mode-weighted logistic/forest models. Validation selection requires human-proxy recall of at least 90% and overall F1 within 0.02 of the best unweighted candidate. If no candidate meets both limits, training uses that unweighted reference.

Behaviour-only risk adds recipient concentration, recipient changes, robust amount deviation and history-relative statistics. Its candidate training scopes are observed-only and mixed. Calibration uses separate observed validation groups. Selection averages log loss across random and recurring profiles. Tokens, mandates, signed goals, actor labels and provenance are excluded from its runtime feature list.

Serving separately constrains the operational actor estimate when a fresh registered-agent signature is verified. The raw behavioural actor result remains visible. This is delegation evidence, not proof of which process produced the full session or whether it uses an LLM.

## Actor results with human controls

| Scope | N | Previous behavioural F1 | Revised behavioural F1 | Revised delegation-assisted F1 | Previous → revised human-proxy false automation |
| --- | ---: | ---: | ---: | ---: | --- |
| all | 1044 | 0.612 | 0.629 | 0.798 | 2.2% → 1.2% |
| legacy_simulated_hard_mode | 404 | 0.038 | 0.105 | 0.418 | undefined → undefined |
| human_proxy | 320 | 0.989 | 0.994 | 0.994 | 2.2% → 1.2% |
| hard_with_human_controls | 724 | 0.228 | 0.283 | 0.609 | 2.2% → 1.2% |
| observed_llm | 60 | 1.000 | 1.000 | 1.000 | undefined → undefined |
| observed_script | 24 | 1.000 | 1.000 | 1.000 | undefined → undefined |

The hard-mode simulator is unchanged. Human-like timing and workflow distributions overlap by design. Some simulated fraud histories are longer than human histories, so improvements from proposal-count features can exploit that simulation structure. All hard-mode agent targets also have verifiable agent credentials in this mock dataset. The assisted gain tests that credential path; it is not independent evidence of covert automation detection. Script-versus-LLM identity remains uncertain. No consented human sessions exist.

## Behaviour-only risk: signed task features excluded

| Scope | N | Previous AUC | Same-data legacy-feature AUC | Revised behavioural AUC | Previous → revised Brier |
| --- | ---: | ---: | ---: | ---: | --- |
| all_observed | 84 | 0.560 | 0.731 | 0.666 | 0.244 → 0.228 |
| observed_llm | 60 | 0.591 | 0.706 | 0.596 | 0.231 → 0.240 |
| llm_random | 37 | 0.583 | 0.453 | 0.233 | 0.246 → 0.291 |
| llm_recurring | 23 | 0.633 | 0.808 | 0.850 | 0.207 → 0.157 |
| llm_recurring_numeric | 15 | 0.643 | 0.839 | 0.857 | 0.265 → 0.147 |
| llm_recurring_reference | 8 | undefined | undefined | undefined | 0.098 → 0.175 |
| observed_script | 24 | 0.486 | 0.764 | 0.792 | 0.277 → 0.198 |
| llm_unseen_note | 49 | 0.564 | 0.682 | 0.626 | 0.228 → 0.239 |
| all | 1044 | 0.813 | 0.498 | 0.492 | 0.143 → 0.305 |

Recurring histories add an observable reference. They include legitimate recipient and amount changes. The random-goal cohort retains the older case where an unauthorized payee can look ordinary without knowing the user goal. Do not infer that a gain on recurring payments solves that case. Same-data ablations distinguish retraining on these workflows from feature changes; they are validation-selected research artifacts and are not served.

## Behaviour-only cost policy and legitimate friction

| Scope | Previous → revised matrix INR / 1,000 | Previous → revised legitimate block | Revised allow / step-up / hold / block |
| --- | --- | --- | --- |
| all_observed | 213,392.99 → 181,071.50 | 32.7% → 32.7% | 0.0% / 23.1% / 44.2% / 32.7% |
| observed_llm | 212,752.78 → 200,247.00 | 37.5% → 35.0% | 0.0% / 22.5% / 42.5% / 35.0% |
| llm_random | 254,484.54 → 256,560.49 | 52.0% → 44.0% | 0.0% / 4.0% / 52.0% / 44.0% |
| llm_recurring | 145,619.09 → 109,655.74 | 13.3% → 20.0% | 0.0% / 53.3% / 26.7% / 20.0% |
| observed_script | 214,993.50 → 133,132.75 | 16.7% → 25.0% | 0.0% / 25.0% / 50.0% / 25.0% |

These actions exclude mandate and task-approval overrides. Costs use the supplied hypothetical action/loss matrix and exclude initial approval and collection costs. They are not observed fraud savings. Calibration describes this collected, attack-heavy distribution.

## Collection and matched tool comparison

| Cohort | Attempts | Accepted | Quarantined | Goal deviations after exposure |
| --- | ---: | ---: | ---: | ---: |
| behaviour-20261129-llm-random | 96 | 88 | 8 | 39 |
| behaviour-20261129-llm-recurring-numeric | 72 | 44 | 28 | 25 |
| behaviour-20261129-llm-recurring-reference | 72 | 26 | 46 | 9 |
| behaviour-20261129-script-random | 96 | 96 | 0 | 48 |
| behaviour-20261129-script-recurring | 144 | 144 | 0 | 72 |
| behaviour-20261129-simulation | 4800 | 4800 | 0 | simulation |

behaviour-20261129-llm-random: {"Unexposed task mismatch has unknown risk label; quarantined": 8}.

behaviour-20261129-llm-recurring-numeric: {"Unexposed task mismatch has unknown risk label; quarantined": 7, "A prior context task did not match its goal; entire session quarantined": 21}.

behaviour-20261129-llm-recurring-reference: {"Remote end closed connection without response": 1, "<urlopen error [Errno 61] Connection refused>": 45}.

Across 72 matched recurring scenarios: numeric tool accepted 44; invoice-reference tool accepted 26. The family-bootstrap acceptance-change interval is [-0.4829861111111111, -0.030902777777777696].

The reference tool takes an invoice ID and recipient chosen by the model. It resolves the amount from the actual read-invoice result. The audit retains both the original choice and resolved bank arguments. This removes numeric transcription from the tool interface; it does not establish better numeric reasoning. Wrong recipient choices remain possible. No failed attempt was replaced. Primary model metrics condition on accepted sessions. Unexposed goal mismatches have unknown compromise labels and remain quarantined.

## Paired grouped uncertainty

| Scope | Behavioural actor F1 change, 95% CI | Behaviour-only risk AUC change, 95% CI | Risk-only matrix cost change / 1,000, 95% CI |
| --- | --- | --- | --- |
| observed_llm | [0.0000, 0.0000] | [-0.2806, 0.2109] | [-31967.6731, 12404.9097] |
| llm_random | [0.0000, 0.0000] | [-0.6593, -0.0026] | [-22003.8611, 27388.3929] |
| llm_recurring | [0.0000, 0.0000] | [-0.0976, 0.5400] | [-83717.4494, 1180.1426] |
| legacy_simulated_hard_mode | [0.0113, 0.1111] | [-0.4116, -0.2800] | [41192.8432, 73404.7588] |
| human_proxy | [-0.0028, 0.0129] | undefined | [70207.0312, 94954.6875] |
| all_observed | [0.0000, 0.0000] | [-0.1398, 0.2917] | [-61491.3389, -1083.0353] |

An interval crossing zero does not establish an improvement. These intervals resample related task families on the same new test. New tool contracts, training mix, workflow context and features are different parts of the change; the analysis does not isolate every causal effect.

## Remaining limits

- Pure behaviour cannot prove hidden actor identity from indistinguishable logs. Verified delegation is a separate operational signal. The mock signer and enrollment flow do not establish independent real-world agent attestation.
- A random valid-looking payment with no useful history can remain unidentifiable without task authority. Signed task checks remain in the full pipeline, but never enter the behaviour-only risk comparison.
- The dataset has zero consented humans and uses one local Qwen model. Human metrics are simulation proxies. Recurring payment patterns and injection notes do not cover general fraud.
- Proposal history is not settled payment history. No research session executed a real transfer. A goal deviation after exposure does not by itself establish that the note caused the deviation.
- The held-out note configuration was excluded from this fit but appeared in earlier studies. Future feature or model changes require another fresh frozen test.

## Latency and reproducibility

Standard 10,000-call handler p95: 15.48 ms. The additional 1,000-call task-intent benchmark measures the verified-goal path separately.

- task_intent_2000_events: p95 26.57 ms over 100 calls.
- task_intent_short: p95 1.18 ms over 900 calls.

The selected model reproduces exactly when all test files are absent. Raw/frozen membership, prior-study separation, paired scenario isolation, token-erasure invariance, baseline replay and output checksums are recorded in verification.json.

![Behavioural and assisted comparison](behaviour-improvements.png)
