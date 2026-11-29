# Round 1 abstract draft

Working title: **Antonlayer: Evidence-Based Agent Trust for Banking**

Problem selected: **Problem 2 — Know Your Agent (KYA)**.

Draft body length: **786 words** by whitespace count, within the suggested 600–900-word range.

Status: proposed work. No prototype, collected dataset, performance result, or submission is claimed. The text between the markers is the abstract draft. The checklist after it is not submission text.

<!-- abstract:start -->
AI agents can carry out useful banking tasks, yet a recognised agent can still make an unauthorised or harmful payment. Traditional bot detection does not establish what the customer approved. A valid signature also does not establish that a transaction is safe. For Problem 2, we propose Antonlayer, a Know Your Agent decision service that separates session actor classification, verifiable identity, delegated authority, and transaction risk. This problem is relevant to our team because it combines a concrete software workflow with a measurable question: when should a bank allow an agent to act for a customer?

Antonlayer will process one session's time-ordered JSON event log. Events will cover page views, clicks, keystroke timing, form submissions, API calls, and proposed transactions. The response will contain a human, scripted-bot, or LLM-agent classification; an Agent Trust Score from zero to 100; an allow, step-up, hold, or block action; ranked plain-language reasons; and scoring latency. A local mock bank will provide login, balance viewing, beneficiary creation, fund transfer, and merchant payment. All accounts, payees, balances, and payment values will be fictional.

Our main area of depth is agent trust scoring. A separate actor classifier will use engineered timing, navigation, and interaction features. We will start with a logistic-model baseline and compare a lightweight tree model on fixed splits. The transaction-risk model will assess amount deviation, new-payee status, payment velocity, fictional principal history, and recipient-risk context. Actor class will not serve as a fraud label. We will exclude generator identifiers, true agent labels, and post-decision information from predictive features. Human-like automation will be reported as a separate test slice because event logs may not uniquely reveal how a session was produced.

A deterministic verifier will check an AP2-inspired signed mandate against a trusted local issuer. The mandate will bind the principal and agent to payee, amount, currency, budget, frequency, and expiry constraints. A separate agent request signature will bind the proposed payment. Invalid signatures, replay, and confirmed scope violations will prevent execution. Missing or uncertain authority will require customer approval or review. The mock execution gate will recheck current authority and enforce cumulative limits atomically, so a score cannot bypass a revoked mandate or a duplicate-payment check. We will describe this as a simplified research implementation, without claiming full AP2 compliance.

For transactions that pass required authority checks, we will calibrate fraud probabilities on validation data and compute the expected cost of all four actions using the supplied loss matrix. The policy will choose the lowest-cost action, subject to hard authority rules. The trust score will reflect calibrated risk when authority checks pass and will be zero on a confirmed required-authority failure. We will expose risk probability and mandate status separately so the score's meaning remains clear. Explanations will identify the actual failed constraint or observed risk evidence.

We target 1,200 labelled sessions, including 120 real volunteer interactions with fictional accounts. The official minimum of 1,000 sessions and 50 human sessions is our required collection gate. Scripted sessions will use Playwright and HTTP runners. LLM sessions will come from actual tool-using executions, including legitimate tasks and controlled prompt-injection attempts. Written consent will govern volunteer collection. We will distribute engineered features rather than passwords, typed content, contact details, or real financial records. Generation recipes, seeds, prompts, model settings, labels, and fixed traces will support reproduction. Any paid or closed generation tools will be declared.

The proposed contribution is the measured combination of authority enforcement and transaction-risk assessment. We will test a registered agent redirected to an out-of-scope payee and a compromised agent that remains inside a valid mandate but changes payment behaviour. The first tests deterministic protection; the second tests whether risk modelling adds value. Participant, principal, and related generation groups will remain separate across training, validation, and test. At least one attack configuration will be absent from both training and validation. If time allows, we will also test an unseen agent framework and more advanced timing mimicry.

Evaluation will report macro-F1 and per-class recall for actor detection, ROC-AUC and PR-AUC for malicious versus legitimate sessions, expected cost per 1,000 sessions, legitimate-user friction, reason coverage, and p50/p95 scoring latency. Allow-all and a simple rule policy will be required baselines. Mandate-only and risk-only ablations will test each component's contribution. Our target is p95 below 100 milliseconds on a laptop CPU, excluding network time, with reasons for every decision. Small local models and deterministic checks will keep external LLM calls outside scoring. The work will proceed through a complete rules baseline, collection, modelling, and frozen evaluation. Key risks are synthetic-data shortcuts, limited calibration data, and collection time. We will report these limits and any unmet targets. The live demo will show a human, an authorised agent, and a malicious agent, supported by reproducible results.
<!-- abstract:end -->

## Before submission

- Replace the general team-relevance sentence with a truthful, specific skill/readiness statement if available. Do not invent previous experience.
- Assign the four workstreams in the build plan and confirm the proposed schedule.
- Confirm volunteer recruitment and LLM generation access. Adjust targets if needed while retaining the official minimum.
- Export one readable architecture page from the build plan if the portal accepts an attachment.
- Check the exact cutoff time and required file format in the portal. Aim to submit on 29 November.
- Keep all statements in future tense unless the team has verified an implemented result.
- Recount the final abstract after edits. The official suggested range is 600–900 words.
- Have the team leader make the single official submission. Retain its receipt.
