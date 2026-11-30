import { Icon } from "../../components/shared/Icon";
import type { Decision, Transaction } from "../../types/bank";

export function ReasonAccordion({
  decision,
  transaction,
}: {
  decision: Decision;
  transaction: Transaction;
}) {
  const visibleReasons = decision.reasons.filter(
    (r) => r.code !== "ACTOR_RULE_SIGNAL",
  );
  const ruleSignal = decision.reasons.find(
    (r) => r.code === "ACTOR_RULE_SIGNAL",
  );

  return (
    <>
      <div className="wb-reasons" aria-label="Decision reasons">
        {visibleReasons.map((reason, index) => {
          const entries = Object.entries(reason.evidence ?? {});
          return (
            <details key={reason.code} className="wb-reason-item">
              <summary className="wb-reason-summary">
                <span className="wb-reason-left">
                  <span className="wb-reason-idx">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <span>
                    <p>{reason.message}</p>
                    <code>{reason.code}</code>
                  </span>
                </span>
                {entries.length > 0 && <Icon name="chevron-down" size={14} />}
              </summary>
              {entries.length > 0 && (
                <div className="wb-reason-evidence">
                  <table className="wb-evidence-table">
                    <tbody>
                      {entries.map(([key, val]) => (
                        <tr key={key}>
                          <td>{key}</td>
                          <td>{val === null ? "null" : String(val)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </details>
          );
        })}
      </div>

      <details className="wb-tech-details">
        <summary>
          <span>Inspect scoring &amp; token metadata</span>
          <Icon name="plus" size={13} />
        </summary>
        <div className="wb-tech-body">
          <div className="wb-kv-grid">
            <div className="wb-kv-item">
              <span>Risk probability</span>
              <strong>
                {decision.risk_probability === null
                  ? "Unavailable · insufficient evidence"
                  : decision.calibration_status.includes("conservative")
                    ? `${decision.risk_probability.toFixed(3)} · diagnostic score`
                    : `${(decision.risk_probability * 100).toFixed(2)}%`}
              </strong>
            </div>
            <div className="wb-kv-item">
              <span>Calibration</span>
              <strong>
                {decision.calibration_status.replaceAll("_", " ")}
              </strong>
            </div>
            <div className="wb-kv-item">
              <span>Decision ID</span>
              <strong>{decision.decision_id}</strong>
            </div>
            <div className="wb-kv-item">
              <span>Model / policy</span>
              <strong>
                {decision.model_version} · {decision.policy_version}
              </strong>
            </div>
            <div className="wb-kv-item">
              <span>Payee metadata</span>
              <strong>
                {transaction.merchant_category} ·{" "}
                {transaction.new_payee ? "new payee" : "known payee"}
              </strong>
            </div>
            <div className="wb-kv-item">
              <span>Delegation tokens</span>
              <strong>
                {transaction.delegated
                  ? [
                      transaction.mandate_token ? "mandate" : null,
                      transaction.request_token ? "request" : null,
                      transaction.intent_token ? "intent" : null,
                    ]
                      .filter(Boolean)
                      .join(", ") || "none"
                  : "not delegated"}
              </strong>
            </div>
          </div>
          <p>
            Trust score basis:{" "}
            {decision.trust_score_basis?.replaceAll("_", " ") ??
              "Review again for current evidence"}{" "}
            · contract{" "}
            {decision.scoring_contract_version ?? "previous contract"}.
          </p>
          {decision.cost_optimal_action && (
            <p>
              Lowest matrix cost:{" "}
              {decision.cost_optimal_action.replaceAll("_", " ")}.
            </p>
          )}
          {(decision.policy_override_reasons ?? []).length > 0 && (
            <p>
              Policy overrides: {decision.policy_override_reasons.join(", ")}.
            </p>
          )}
          {ruleSignal && (
            <p style={{ marginTop: "4px" }}>
              <strong>Actor signal:</strong> {ruleSignal.message}
            </p>
          )}
        </div>
      </details>
    </>
  );
}
