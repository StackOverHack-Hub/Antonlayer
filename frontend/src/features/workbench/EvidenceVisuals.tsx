import type { Action, ActorClass, Decision } from "../../types/bank";

const actorOrder: { key: ActorClass; label: string; tone: string }[] = [
  { key: "human", label: "Human", tone: "human" },
  { key: "scripted_bot", label: "Scripted bot", tone: "script" },
  { key: "llm_agent", label: "LLM agent", tone: "llm" },
];

const actionOrder: Action[] = ["allow", "step_up", "hold", "block"];

export function EvidenceVisuals({ decision }: { decision: Decision }) {
  const probabilities = decision.agent_class_probabilities;
  const costs = decision.action_costs_inr;
  const maxCost = costs
    ? Math.max(1, ...actionOrder.map((action) => costs[action] ?? 0))
    : 1;

  return (
    <div className="wb-viz-band">
      <div className="wb-viz-col">
        <span className="wb-viz-title">Actor inference spectrum</span>
        <div className="wb-spectrum-track" aria-hidden="true">
          {actorOrder.map(({ key, tone }) => {
            const p = probabilities[key] ?? 0;
            if (p <= 0.005) return null;
            return (
              <div
                key={key}
                className={`wb-spectrum-seg ${tone}`}
                style={{ width: `${p * 100}%` }}
              />
            );
          })}
        </div>
        <div className="wb-spectrum-list">
          {actorOrder.map(({ key, label, tone }) => {
            const p = probabilities[key] ?? 0;
            const isTop = decision.agent_class === key;
            return (
              <div key={key} className="wb-spectrum-item">
                <span className="wb-spectrum-name">
                  <span className={`wb-spec-dot ${tone}`} />
                  <span style={{ fontWeight: isTop ? 600 : 400 }}>{label}</span>
                </span>
                <span className="mono tabular">{(p * 100).toFixed(1)}%</span>
              </div>
            );
          })}
        </div>
      </div>

      <div className="wb-viz-col">
        <span className="wb-viz-title">Expected policy cost (INR)</span>
        {costs ? (
          <div className="wb-cost-list">
            {actionOrder.map((action) => {
              const cost = costs[action] ?? 0;
              const chosen = decision.action === action;
              return (
                <div
                  key={action}
                  className={`wb-cost-row ${chosen ? "chosen" : ""}`}
                >
                  <div className="wb-bar-label">
                    <span style={{ textTransform: "capitalize" }}>
                      {action.replace("_", " ")}
                    </span>
                    <span className="mono tabular">₹{cost.toFixed(2)}</span>
                  </div>
                  <div className="wb-bar-track">
                    <div
                      className={`wb-bar-fill ${chosen ? "" : "muted"}`}
                      style={{
                        width: `${Math.min(100, Math.max(3, (cost / maxCost) * 100))}%`,
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <p className="wb-mandate-note">
            Cost matrix unavailable for this scoring mode.
          </p>
        )}
      </div>
    </div>
  );
}
