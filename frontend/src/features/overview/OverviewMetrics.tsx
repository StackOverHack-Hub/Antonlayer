import type { HealthStatus, Snapshot } from "../../types/bank";
import type { Overview as LabOverview } from "../../types/lab";

export function OverviewMetrics({
  sessions,
  labOverview,
  health,
  modelLabel,
  loading,
}: {
  sessions: Snapshot[];
  labOverview: LabOverview | null;
  health: HealthStatus | null;
  modelLabel: string;
  loading: boolean;
}) {
  if (loading && sessions.length === 0 && !labOverview) {
    return (
      <section
        className="al-metric-strip"
        aria-label="Loading key indicators"
        aria-busy="true"
      >
        {[
          "Browser sessions",
          "Scored decisions",
          "Research inventory",
          "Active scoring engine",
        ].map((title) => (
          <div className="al-metric-cell" key={title}>
            <span className="al-eyebrow">{title}</span>
            <span className="al-skeleton figure" />
            <span className="al-skeleton line" />
          </div>
        ))}
      </section>
    );
  }
  const scoredPayments = sessions.flatMap((s) =>
    s.payments.filter((p) => p.decision !== null),
  );
  const flaggedCount = scoredPayments.filter(
    (p) =>
      p.decision?.action === "block" ||
      p.decision?.action === "hold" ||
      p.decision?.action === "step_up",
  ).length;
  const agentCount = sessions.filter((s) => s.mode !== "human").length;

  return (
    <section className="al-metric-strip" aria-label="Key indicators">
      <div className="al-metric-cell">
        <span className="al-eyebrow">Browser sessions</span>
        <strong className="al-metric-figure tabular">{sessions.length}</strong>
        <span className="al-metric-note">
          {sessions.length
            ? `${sessions.length - agentCount} human · ${agentCount} delegated / script`
            : "No non-collection sessions stored"}
        </span>
      </div>

      <div className="al-metric-cell">
        <span className="al-eyebrow">Scored decisions</span>
        <strong className="al-metric-figure tabular">
          {scoredPayments.length}
        </strong>
        <span className="al-metric-note">
          {scoredPayments.length
            ? `${flaggedCount} gated (step-up, hold, or block)`
            : "Run a scenario or review a payment"}
        </span>
      </div>

      <div className="al-metric-cell">
        <span className="al-eyebrow">Collections / releases</span>
        <strong className="al-metric-figure tabular">
          {labOverview
            ? `${labOverview.collections.length} / ${labOverview.releases.length}`
            : "—"}
        </strong>
        <span className="al-metric-note">
          {labOverview
            ? `${labOverview.runs.length} evaluated runs · ${labOverview.models.length} models`
            : "Lab overview unavailable"}
        </span>
      </div>

      <div className="al-metric-cell">
        <span className="al-eyebrow">Active scoring engine</span>
        <strong
          className="al-metric-figure"
          style={{
            fontSize: "13px",
            lineHeight: "1.6",
            paddingTop: "5px",
            overflowWrap: "anywhere",
          }}
        >
          {health ? health.model_version : "Connecting…"}
        </strong>
        <span className="al-metric-note">{modelLabel}</span>
      </div>
    </section>
  );
}
