import type { Slice } from "../../types/lab";
import { decimal } from "../../utils/format";

export function ReliabilityPlot({ metrics }: { metrics: Slice }) {
  const bins = metrics.reliability_bins ?? [];
  const points = bins.filter(
    (b) =>
      b.count > 0 && b.mean_prediction !== null && b.observed_rate !== null,
  );

  return (
    <div>
      <div className="al-section-band" style={{ marginBottom: "10px" }}>
        <h3 style={{ fontSize: "14px", fontWeight: 600 }}>Risk reliability</h3>
        <span className="al-eyebrow">Calibration curve</span>
      </div>
      <p className="lab-help" style={{ marginBottom: "8px" }}>
        Predicted probability vs observed compromise rate. Diagonal indicates
        perfect calibration.
      </p>
      <svg
        className="lab-reliability"
        viewBox="0 0 330 240"
        role="img"
        aria-label="Reliability plot: predicted probability on horizontal axis and observed compromise rate on vertical axis"
      >
        {[0.25, 0.5, 0.75, 1].map((tick) => {
          const y = 200 - tick * 185;
          return (
            <line
              key={tick}
              x1={40}
              y1={y}
              x2={315}
              y2={y}
              stroke="var(--border-subtle)"
              strokeDasharray="2 4"
            />
          );
        })}
        <path d="M40 15V200H315" fill="none" stroke="var(--border-strong)" />
        <path
          d="M40 200L315 15"
          stroke="var(--text-muted)"
          strokeDasharray="4 5"
        />
        {[0, 0.5, 1].map((n) => (
          <g key={n}>
            <text x={40 + n * 275} y={218} textAnchor="middle">
              {n}
            </text>
            <text x={28} y={203 - n * 185} textAnchor="end">
              {n}
            </text>
          </g>
        ))}
        <polyline
          points={points
            .map(
              (b) =>
                `${40 + b.mean_prediction! * 275},${200 - b.observed_rate! * 185}`,
            )
            .join(" ")}
          fill="none"
          stroke="var(--accent)"
          strokeWidth={2.2}
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        {points.map((b, i) => {
          const cx = 40 + b.mean_prediction! * 275;
          const cy = 200 - b.observed_rate! * 185;
          const r = 3.8 + Math.min(4.5, b.count / 30);
          return (
            <g key={i}>
              <circle
                cx={cx}
                cy={cy}
                r={r + 3}
                fill="var(--accent)"
                fillOpacity={0.14}
              />
              <circle cx={cx} cy={cy} r={r} fill="var(--accent)">
                <title>
                  {b.lower.toFixed(1)}–{b.upper.toFixed(1)}: n={b.count},
                  predicted={decimal(b.mean_prediction)}, observed=
                  {decimal(b.observed_rate)}
                </title>
              </circle>
            </g>
          );
        })}
        <text x="175" y="238" textAnchor="middle">
          Predicted probability
        </text>
      </svg>
      <div className="lab-bin-counts">
        {bins.map((b, i) => (
          <span
            key={i}
            title={`Bin ${b.lower}–${b.upper}: ${b.count} sessions`}
          >
            {b.count}
          </span>
        ))}
      </div>
      <p className="lab-help" style={{ marginTop: "6px" }}>
        Session counts per probability decile (0.0–1.0).
      </p>
    </div>
  );
}
