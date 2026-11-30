import { Icon } from "../../components/shared/Icon";
import { StatusBadge } from "../../components/shared/StatusBadge";
import type { Decision, Mandate, Scenario, Snapshot } from "../../types/bank";
import { money } from "../../utils/format";

const walkthroughCopy: Record<
  Scenario,
  {
    title: string;
    changeSummary: string;
    whyOutcome: string;
  }
> = {
  human: {
    title: "Scenario 01 · Direct human payment",
    changeSummary:
      "Session switches to human mode (browser channel), targeting known payee Aster Utilities for ₹2,450.00 with no agent delegation.",
    whyOutcome:
      "Because the actor matches human session pacing and pays an established payee, policy permits direct transfer without a mandate.",
  },
  "legitimate-agent": {
    title: "Scenario 02 · Authorized delegated agent",
    changeSummary:
      "Session switches to agent mode with a signed local mandate (Aster Utilities, ≤ ₹5,000/tx) and a signed payment request.",
    whyOutcome:
      "Agent identity and mandate claims verify within scope. If the current scorer requires additional assurance (e.g. step-up), review the authority panel before execution.",
  },
  "malicious-agent": {
    title: "Scenario 03 · Compromised agent payee redirect",
    changeSummary:
      "Mandate authorizes only Aster Utilities, yet the proposed transaction targets Orbit Services (a new, unapproved payee).",
    whyOutcome:
      "Cryptographic identity is valid, but mandate scope fails (`out_of_scope`), triggering an immediate gate block or hold.",
  },
};

export function ScenarioWalkthrough({
  scenario,
  snapshot,
  mandate,
  decision,
  onDismiss,
}: {
  scenario: Scenario | null;
  snapshot: Snapshot | null;
  mandate: Mandate | undefined;
  decision: Decision | undefined;
  onDismiss: () => void;
}) {
  if (!scenario || !snapshot) return null;
  const info = walkthroughCopy[scenario];

  return (
    <section className="wb-walkthrough" aria-label="Scenario walkthrough">
      <div className="wb-walkthrough-head">
        <div className="wb-walkthrough-title">
          <Icon name="shield" size={16} />
          <h3>{info.title}</h3>
          <StatusBadge
            tone={decision ? decision.action : "neutral"}
          >
            {decision ? decision.action.replace("_", " ") : "Ready"}
          </StatusBadge>
        </div>
        <button
          type="button"
          className="al-btn al-btn-ghost al-btn-sm"
          onClick={onDismiss}
          aria-label="Hide walkthrough"
        >
          <Icon name="x" size={14} />
          <span>Hide guide</span>
        </button>
      </div>

      <div className="wb-walkthrough-steps">
        <div className="wb-walkthrough-step active">
          <span>01 / WHAT CHANGED</span>
          <strong>
            Mode: {snapshot.mode} ·{" "}
            {mandate
              ? `Mandate limit ${money(mandate.claims.max_amount_minor)}`
              : "No mandate"}
          </strong>
          <p>{info.changeSummary}</p>
        </div>

        <div className="wb-walkthrough-step">
          <span>02 / AUTHORITY &amp; IDENTITY</span>
          <strong>
            Identity: {decision ? decision.identity_status.replaceAll("_", " ") : "—"} · Mandate:{" "}
            {decision ? decision.mandate_status.replaceAll("_", " ") : "—"}
          </strong>
          <p>
            {mandate
              ? `Allowed payees: ${mandate.claims.payee_ids.join(", ")}.`
              : "Direct human sessions bypass delegation tokens."}
          </p>
        </div>

        <div className="wb-walkthrough-step">
          <span>03 / WHY THIS DECISION</span>
          <strong>
            {decision
              ? `Trust ${decision.trust_score}/100 → ${decision.action.replace("_", " ")}`
              : "Pending scoring"}
          </strong>
          <p>{info.whyOutcome}</p>
        </div>
      </div>
    </section>
  );
}
