import { EmptyState } from "../../components/shared/EmptyState";
import { StatusBadge } from "../../components/shared/StatusBadge";
import type { Decision, Payment } from "../../types/bank";
import { EvidenceVisuals } from "./EvidenceVisuals";
import { PaymentOutcome } from "./PaymentOutcome";
import { ReasonAccordion } from "./ReasonAccordion";
import { TrustGauge } from "./TrustGauge";

const actorNames = {
  human: "Human",
  scripted_bot: "Scripted bot",
  llm_agent: "LLM agent",
};

export function DecisionEvidence({
  payment,
  decision,
  busy,
  locked,
  collecting,
  paymentNeedsReview,
  stepApproved,
  payeeName,
  onExecute,
  onApproveStepUp,
}: {
  payment: Payment | undefined;
  decision: Decision | null | undefined;
  busy: string;
  locked: boolean;
  collecting: boolean;
  paymentNeedsReview: boolean;
  stepApproved: boolean;
  payeeName: (id: string) => string;
  onExecute: () => void;
  onApproveStepUp: () => void;
}) {
  return (
    <section
      className="al-panel wb-instrument"
      id="evidence"
      aria-labelledby="decision-heading"
      aria-live="polite"
      aria-busy={locked}
    >
      <div className="al-panel-header">
        <div>
          <h2 id="decision-heading">Decision intelligence</h2>
        </div>
        <StatusBadge tone={busy ? "warn" : "neutral"}>
          {busy ? busy : "Scoring API"}
        </StatusBadge>
      </div>

      {decision && payment ? (
        <div className="wb-evidence-body">
          <TrustGauge decision={decision} />

          <div className="wb-pillars-strip" aria-label="Trust pillars">
            <div className="wb-pillar">
              <span className="al-eyebrow">Actor</span>
              <strong>
                {decision.actor_verdict === "verified_agent_request"
                  ? "Verified agent request"
                  : decision.actor_verdict === "unresolved" ||
                      decision.actor_assessment === "unresolved"
                    ? "Unresolved actor"
                    : decision.actor_assessment === "automation_likely"
                      ? "Automation likely"
                      : actorNames[decision.agent_class]}
              </strong>
              {decision.actor_evidence === "verified_agent_request" && (
                <small>
                  Behaviour:{" "}
                  {
                    actorNames[
                      decision.behavioral_agent_class ?? decision.agent_class
                    ]
                  }
                </small>
              )}
              {decision.actor_uncertain && (
                <small>Uncertain classification</small>
              )}
            </div>
            <div className="wb-pillar">
              <span className="al-eyebrow">Identity</span>
              <strong>{decision.identity_status.replaceAll("_", " ")}</strong>
            </div>
            <div className="wb-pillar">
              <span className="al-eyebrow">Authority</span>
              <strong>{decision.mandate_status.replaceAll("_", " ")}</strong>
            </div>
          </div>

          <PaymentOutcome
            payment={payment}
            decision={decision}
            collecting={collecting}
            paymentNeedsReview={paymentNeedsReview}
            stepApproved={stepApproved}
            locked={locked}
            payeeName={payeeName}
            onExecute={onExecute}
            onApproveStepUp={onApproveStepUp}
          />

          <EvidenceVisuals decision={decision} />

          <ReasonAccordion
            decision={decision}
            transaction={payment.transaction}
          />
        </div>
      ) : (
        <EmptyState
          illustration="decision"
          title="Evidence before action."
          description="Review a payment to inspect actor inference, cryptographic authority, risk probability, and policy costs."
          checks={[
            "01 Identify actor",
            "02 Verify authority",
            "03 Enforce gate",
          ]}
        />
      )}
    </section>
  );
}
