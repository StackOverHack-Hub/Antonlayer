# BFSI research review

Review date: 28 November 2026, India time. Selected problem: **Problem 2 — Know Your Agent (KYA)**.

## Recommendation

Build a local banking simulator with a KYA decision service. Keep four results separate: session actor class, verified agent identity, mandate validity, and transaction risk. Use deterministic authority checks before a cost-based action policy. Go deep on trust scoring while delivering the complete required pipeline.

The dossier supports this direction. Its main weakness is that it gives an architecture but leaves the experiment, event contract, trust-score meaning, and implementation sequence open. Those decisions are specified in the [build plan](build-plan.md).

The contribution should be an evaluated combination of controls. Cryptographic mandates and agent identity protocols already exist. We should not claim to have invented them. A useful demonstration shows a registered agent becoming unsafe after it has received valid credentials. It must include an attack inside the mandate as well as an action outside its scope.

## Material inspected and limits

| Material | Inspection performed | Authority and limits |
| --- | --- | --- |
| `Perfios_Problem_statement__compressed_3zbsiOf.pdf` | Read the complete NotebookLM source text. Retrieved the original from the portal and read its 13 pages separately. | Controlling competition brief. Original page boundaries were verified. |
| `Perfios_Techfest_2026_Complete_Research_Dossier.pdf` | Read the full exposed source text, including sections 1–10 and appendices A–D. | Secondary analysis. NotebookLM exposed continuous text without the dossier's physical page boundaries. Review below uses its section labels. |
| Live Techfest competition page | Read structure, timeline, rules, FAQs, and team status. | Current portal corroborates the brief. StackOverHack appeared as a complete team. This does not establish any later submission status. |
| Agentic AI BFSI Blueprint | Inspected its 13-slide outline and image descriptions. | Generated study aid. Full slide text was not independently audited. |
| Agentic AI Hackathon Blueprint | Opened and visually read the infographic. | Generated study aid; it mixes an engineering recommendation with mandatory scope. |
| Interactive learning overview | Read the full exposed prose for introduction, voice sections, KYA, decision engineering, and summary. | Generated study aid. Embedded interactive examples were not audited. |
| Hackathon Overview Mindmap | Read the complete exposed tree. | Useful navigation aid. It omits some mandatory KYA data and evaluation details. |
| 8:40 video and 23:19 audio | Inventoried titles, durations, and source links. | These were not replayed or transcribed. No claim in this review relies on them. |

The notebook contains **two research sources**. The six Studio items derive from those same sources and are not independent evidence. This review covers all exposed research-source text. It does not claim a full audiovisual audit or a physical page audit of the dossier.

The original brief is available from the portal's [Problem Statement PDF](https://techfest.org/media/compiProbStatement/Perfios_Problem_statement__compressed_3zbsiOf.pdf). The retrieved copy has SHA-256 `268031749a3e3946cbe8476feb54387c2281a0a0b9a3cdeac8555a6661ac1aa8`. Source PDFs and private team details are not copied into this repository.

## Official brief: page-by-page review

Each row paraphrases the page and records its effect on Problem 2. All requirements in this table come from the [official brief](https://techfest.org/media/compiProbStatement/Perfios_Problem_statement__compressed_3zbsiOf.pdf).

| Page | Content checked | Effect on our work |
| --- | --- | --- |
| 1 | Vision, two banking domains, Round 1 plan versus finals prototype, start of Problem 1 | Choose one problem. Explain a complete banking workflow. |
| 2 | Problem 1 acoustic outputs, corpora, content invariance, speaker confounds | No voice-model work belongs in the selected KYA scope. |
| 3 | Problem 1 language, annotations, streaming, distress protection, MVP, stretch goals | The voice distress override is specific to Problem 1. Do not present it as a KYA deliverable. |
| 4 | Remaining voice metrics; KYA problem; required input and output | Accept one session's ordered JSON event list. Return actor class, 0–100 trust score, action, ranked reasons, and latency. |
| 5 | Mock bank, actor collection, data minimum, tracks, latency, explainability, cost, privacy | Build at least 1,000 labelled sessions, including at least 50 human sessions. Hold out an agent framework or attack configuration. Complete all pipeline stages and go deep on at least one track. |
| 6 | Cost matrix, MVP, stretch scope, all KYA success metrics | Evaluate class detection, fraud ranking, cost against two baselines, latency, and reason coverage. Signed mandates are listed as a stretch goal; we select them for our trust-scoring depth. |
| 7 | Data/tools rules, honest testing, maximum team size, eligibility, round structure | Use synthetic/public financial content and consent-based volunteer collection. Declare paid generation tools. Freeze test data before tuning. Core scoring must run from submitted code. |
| 8 | Abstract format, minimum scope, stretch ambitions, impact | Produce 600–900 words and an optional one-page diagram. Tie every claimed capability to a planned demo or metric. |
| 9 | Novelty, evaluation, responsible design, feasibility, submission rules | Round 1 needs no code or results. Only the team leader submits. Do not invent team experience or submit multiple versions. |
| 10 | Round 1 weights: understanding 20%, technical feasibility 25%, innovation 20%, clarity 10%, evaluation 15%, readiness 10% | Give most space to method, test design, and feasibility. A broad product pitch is insufficient. |
| 11 | Finals weights and deliverables | Deliver README and reproducible code, a report of at most six pages, a complete results table, and a backup video of at most three minutes. Metrics receive 30% of finals marks. |
| 12 | Presentation, required demos, dates, originality rule | Show a human, legitimate agent, and malicious agent live. Presentation is 20 minutes plus five minutes of questions. Round 1 is 30 November; shortlist is 4 December; finals are 15–18 December. |
| 13 | Portal questions, announcements, certificates, prize process | Keep procedural questions in the portal. These administrative rules do not expand the technical build. |

Two wording issues need care. Page 8 refers to three problem statements, while the brief and current portal describe two. The portal supports our selection of Problem 2. The originality wording on page 12 is broad, while page 7 explicitly permits open-source tools and pretrained models. Use an original implementation and cite dependencies. Ask the organisers through the portal only if a particular reuse or IP choice makes the wording material.

## Dossier: section-by-section assessment

These observations refer to the second PDF in the [shared notebook](https://notebook.google.com/notebook/92388c89-0280-493b-91dc-b687a6b27df5).

| Section | Assessment | Decision or correction |
| --- | --- | --- |
| Cover, use guide, contents | Correctly separates competition requirements, external evidence, recommendations, and open questions. | Keep this separation in all project claims. |
| Executive summary | KYA is more controllable because the mock bank and data generators can be built locally. | Accept as a feasibility inference. Synthetic control also creates a risk of easy, artificial benchmarks. |
| 1: Competition context | Dates, team size, rounds, and submission format match the inspected portal. | The dossier's registration warning is resolved for this account by the complete team shown in the portal. Exact submission cutoff time remains unknown. |
| 2: Voice architecture | Relevant to the alternative problem, not our implementation. | Retain only the general lesson: separate prediction from enforced policy. |
| 3: Voice data and safeguards | Discusses corpus shift, shortcut learning, annotation, and consent. | Transfer leakage and generalisation lessons to KYA. Speech dataset counts and licences were not revalidated because no speech data is selected. |
| 4: KYA definition, schema, features | Correct required outputs and useful timing/navigation/transaction features. | Its illustrative `client.agent_type` field can reveal the target. Keep true actor class out of model inputs. Treat client declarations as unverified evidence. |
| 5: Identity and mandates | Correctly separates authenticity, authority, and safety. AP2 and Visa serve different roles. | Build a small local mandate verifier. Use an explicit trust store and real signature verification. Describe it as AP2-inspired, without claiming protocol compliance. |
| 6: Fraud data, models, policy | Correct data minimum, unseen configuration, separate models, calibration, and cost formulas. | Add exact collection provenance, grouped splits, independent labels, calibration boundaries, and an in-scope attack test. Public transaction data cannot supply actor-class labels. |
| 7: Comparison and architecture | Sensible modular KYA design. | Implement one service with small modules. Multiple deployed services would add work without proving the hypothesis. |
| 8: Regulation and responsible design | Distinguishes phased legal commencement from competition data restrictions. | No legal-compliance claim is needed for the mock prototype. Recovery-agent rules concern the voice workflow. Legal notification details were not independently audited in this pass. |
| 9: Competition strategy | Submission content, weights, deliverables, and demo requirements match the brief. | Prepare the abstract now. Keep measured results explicitly pending. |
| 10: Risks and next steps | Correctly prioritises factorised trust, compromise tests, unseen configurations, and reproducibility. | Make these concrete acceptance criteria and a dependency-ordered backlog. |
| Appendix A | Useful resource cards and links. | Use selected primary protocol/security sources; postpone PaySim and IEEE-CIS enrichment. |
| Appendix B | Useful glossary. | Use one name for each actor class, action, and score across API, report, and UI. |
| Appendix C | Source register covers technical, legal, and event material. | Check central KYA references directly; a source list alone does not verify a claim. |
| Appendix D and closing assessment | Broad page map and coherent recommendation. | The official brief page map above uses the actual page boundaries, including voice metrics at the start of page 4 and ground rules starting on page 6. |

## Primary-source checks

The following sources were opened on the review date. This is a focused verification of the selected technical premise, not an exhaustive market or legal review.

| Source | What the source supports | Consequence |
| --- | --- | --- |
| [AP2 documentation](https://ap2-protocol.org/) | Verifiable mandates express delegated checkout and payment intent. | Signed constraints already have substantial prior art. Reuse the principle with clear attribution. |
| [AP2 authorization framework](https://ap2-protocol.org/ap2/agent_authorization/) | Delegation and action authorization are separate stages. Trusted surfaces and issuer/provider trust models matter. | A JSON token with an agent-chosen key is insufficient. Establish who can issue a mandate and how consent is captured. |
| [Visa Trusted Agent Protocol specifications](https://developer.visa.com/docs/trusted-agent-protocol/trusted-agent-protocol-specifications) | Signed request evidence helps merchants recognise agents and verify request integrity. | This is complementary to user authority. A verified origin still needs risk assessment. |
| [OWASP Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/) | Goal hijack, tool misuse, and identity/privilege abuse are distinct threat categories. | Map each implemented scenario to a threat and an observable outcome. OWASP is not a labelled KYA dataset. |
| [AgentDojo](https://github.com/ethz-spylab/agentdojo) | Provides an environment for evaluating attacks and defences on tool-using agents. | Use its experimental approach for injection scenarios. Do not substitute its results for our banking evaluation. |
| [Agent Security Bench](https://github.com/agiresearch/ASB) | Studies agent attacks and defences across multiple settings. | Useful secondary scenario source. A full benchmark integration is not required for the MVP. |
| [scikit-learn calibration guide](https://scikit-learn.org/stable/modules/calibration.html) | Model probabilities can require calibration. Reliability curves assess predicted versus observed frequency. | Calibrate using validation data. Report reliability alongside ranking metrics. |
| [Techfest portal](https://techfest.org/competitions/Agentic-AI) | Confirms current competition structure, dates, and submission rules. | Prioritise the abstract by 30 November. |

The dossier's detailed AP2 release-date/history claim is not necessary for the architecture or abstract. The current protocol content supports the design without relying on a release chronology.

## Gaps that change the build

1. **Actor class is not intent.** Include legitimate scripted automation, legitimate LLM agents, and malicious LLM agents. Human-assisted scam cases can be a separate analysis. Do not automatically call a bot fraudulent.
2. **Some actor classes are observationally indistinguishable.** A script can replay an LLM trace. An LLM can use the same tools and cadence as a script. Report probabilities and uncertainty. Do not promise universal identification from event logs.
3. **Signatures do not establish all behaviour.** A compromised registered agent can sign harmful requests. Signing is an authority control, not a complete fraud detector.
4. **An easy attack does not prove the ML value.** Out-of-payee-scope attacks should fail deterministic checks. To justify risk modelling, also test a suspicious in-scope transfer with intact signatures.
5. **Scoring cannot enforce a payment by itself.** The mock bank must check the decision and current mandate state at execution. Prevent duplicate execution and concurrent budget overspend.
6. **A synthetic dataset cannot validate bank performance.** Use overlapping distributions, multiple generators, grouped splits, and hard mode. State that bank transferability remains unproven.
7. **Cost depends on calibration and amount.** Fixed score bands are not the policy implied by the brief's matrix. Calculate all four action costs for each payment.
8. **Sparse data limits tail probabilities.** A dataset near the minimum cannot validate very rare fraud probabilities well. Report that limitation, especially where action thresholds are below 1%.
9. **Generated study aids lose qualifications.** The infographic describes failed-mandate overrides as mandatory safeguards, although signed mandates are an official stretch goal. The interactive guide simplifies AP2 to an account-owner-signed immutable token and makes broad compliance statements. Use the brief and primary specifications for submission claims.
10. **Coverage requires a complete metric table.** The mindmap does not replace the data-minimum or unseen-configuration requirements. A polished interface cannot substitute for those results.

## Alternatives considered

| Option | Benefit | Limitation | Decision |
| --- | --- | --- | --- |
| Timing-based bot detector | Fast to build and benchmark | Weak against human-like agents; cannot assess delegated authority | Keep as baseline. |
| Signed-mandate gate | Clear, fast authority enforcement | Misses harmful activity inside a valid mandate; does not complete actor classification | Include as a module and ablation. |
| LLM judging every payment | Can interpret rich text context | Adds latency, cost, variability, and another injection surface | Exclude from the scoring path. Use LLMs to generate actual agent sessions. |
| Factorised KYA plus cost policy | Covers required outputs and tests complementary evidence | Requires careful labels, calibration, and integration | Recommended MVP direction. |
| Broad fraud platform with graphs and many protocols | Wider scenario coverage | High scope and data burden before the deadline | Postpone until the core system has credible results. |

The recommendation is conditional on evidence: retain the combined design only if ablations show what each module contributes. If the simple policy wins, report it and use it.
