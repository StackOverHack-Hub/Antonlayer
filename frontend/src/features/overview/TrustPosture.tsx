import { Icon } from "../../components/shared/Icon";
import type { Decision } from "../../types/bank";

const actions = [
  { key: "allow", label: "Allow" },
  { key: "step_up", label: "Step-up" },
  { key: "hold", label: "Hold" },
  { key: "block", label: "Block" },
] as const;

export function TrustPosture({
  decisions,
  sessionCount,
  loading,
}: {
  decisions: Decision[];
  sessionCount: number;
  loading: boolean;
}) {
  const mean = decisions.length
    ? Math.round(
        decisions.reduce((sum, d) => sum + d.trust_score, 0) / decisions.length,
      )
    : null;
  const initialLoad = loading && decisions.length === 0;

  return (
    <aside
      className="ov-posture-card"
      aria-label="Browser-known trust posture"
      aria-busy={initialLoad}
    >
      <div className="ov-posture-top">
        <span className="ov-posture-eyebrow">Decision overview</span>
        <span className="ov-posture-chip">Browser sessions</span>
      </div>
      <div className="ov-posture-mid">
        <div className="ov-trust-instrument" aria-hidden="true">
          <svg viewBox="0 0 120 120" fill="none">
            <circle cx="60" cy="60" r="52" className="ov-ring-track" />
            <circle
              cx="60"
              cy="60"
              r="52"
              className="ov-ring-value"
              pathLength="100"
              strokeDasharray={`${mean ?? 0} 100`}
              transform="rotate(-90 60 60)"
            />
            <circle cx="60" cy="60" r="42" className="ov-ring-inner" />
          </svg>
          <span className="ov-instrument-symbol">
            <Icon name="shield" size={25} />
          </span>
        </div>
        <div className="ov-posture-detail">
          <span className="ov-posture-label">Mean trust score</span>
          <div className="ov-posture-score">
            <strong>{initialLoad ? "—" : (mean ?? "—")}</strong>
            <span>/ 100</span>
          </div>
          <p>
            {initialLoad
              ? "Reading local sessions…"
              : `${decisions.length} scored payments across ${sessionCount} sessions`}
          </p>
        </div>
      </div>
      <div className="ov-posture-spectrum">
        <div className="ov-spectrum-bar" aria-hidden="true">
          {actions.map(({ key }) => {
            const count = decisions.filter((d) => d.action === key).length;
            return (
              count > 0 && (
                <span
                  key={key}
                  className={`ov-spectrum-seg ${key}`}
                  style={{ flex: count }}
                />
              )
            );
          })}
        </div>
        <div className="ov-spectrum-legend">
          {actions.map(({ key, label }) => (
            <span key={key} className={`ov-legend-item ${key}`}>
              <span className="ov-legend-dot" />
              {label}
              <strong>
                {initialLoad
                  ? "—"
                  : decisions.filter((d) => d.action === key).length}
              </strong>
            </span>
          ))}
        </div>
      </div>
    </aside>
  );
}
