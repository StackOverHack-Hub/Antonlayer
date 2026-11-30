import type { Decision } from "../../types/bank";

export function TrustGauge({ decision }: { decision: Decision }) {
  const scopeText =
    decision.trust_score_basis === "insufficient_evidence"
      ? "Insufficient payment evidence · zero is not a fraud finding"
      : decision.trust_score_basis === "authority_failure"
        ? "Authority checks require a zero trust score"
        : decision.data_scope === "rules"
          ? "Rules estimate · uncalibrated"
          : decision.data_scope === "development_mixed"
            ? "Risk calibration · development data only"
            : "Risk calibration · held-out observed data";

  const headline =
    decision.action === "block"
      ? "Payment blocked by policy"
      : decision.action === "hold"
        ? "Hold for manual review"
        : decision.action === "step_up"
          ? "Step-up approval required"
          : "Within current controls";

  const radius = 50;
  const circumference = 2 * Math.PI * radius;
  const arcLength = (decision.trust_score / 100) * circumference;

  return (
    <div className="wb-score-hero">
      <div className={`wb-gauge ${decision.action}`}>
        <svg viewBox="0 0 124 124" aria-hidden="true">
          <circle
            className="wb-gauge-outer"
            cx="62"
            cy="62"
            r="58"
            strokeDasharray="2 5"
          />
          <circle className="wb-gauge-track" cx="62" cy="62" r={radius} />
          <circle
            className="wb-gauge-fill"
            cx="62"
            cy="62"
            r={radius}
            strokeDasharray={`${arcLength} ${circumference}`}
          />
        </svg>
        <div className="wb-gauge-center">
          <strong data-testid="trust-score" className="tabular">
            {decision.trust_score}
          </strong>
          <span>/ 100</span>
        </div>
      </div>

      <div className="wb-score-meta">
        <span className="al-eyebrow">Policy trust assessment</span>
        <h3>{headline}</h3>
        <div className="wb-score-stats">
          <span>
            Risk{" "}
            <strong className="mono tabular">
              {decision.risk_probability === null
                ? "Unavailable"
                : decision.calibration_status.includes("conservative")
                  ? `${decision.risk_probability.toFixed(3)} · diagnostic`
                  : `${(decision.risk_probability * 100).toFixed(1)}%`}
            </strong>
          </span>
          <span>·</span>
          <span>
            Latency{" "}
            <strong className="mono tabular">
              {decision.scoring_latency_ms.toFixed(2)} ms
            </strong>
          </span>
        </div>
        <p>{scopeText}</p>
      </div>
    </div>
  );
}
