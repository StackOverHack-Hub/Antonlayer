import { EmptyState } from "../../components/shared/EmptyState";
import { StatusBadge } from "../../components/shared/StatusBadge";
import type { BankEvent, Snapshot } from "../../types/bank";
import type { Overview as LabOverview } from "../../types/lab";
import { activeJob, formatTime, label, money } from "../../utils/format";

type ActivityItem = {
  id: string;
  sessionId: string;
  timestampMs: number;
  title: string;
  detail: string;
  tone: "neutral" | "allow" | "warn";
};

export function ActivitySummary({
  sessions,
  labOverview,
  onOpenSession,
}: {
  sessions: Snapshot[];
  labOverview: LabOverview | null;
  onOpenSession: (sessionId: string) => void;
}) {
  const recentEvents: ActivityItem[] = sessions
    .flatMap((session) =>
      session.events.slice(-4).map((ev: BankEvent) => ({
        id: `${session.session_id}-${ev.event_id}`,
        sessionId: session.session_id,
        timestampMs: ev.timestamp_ms,
        title: ev.transaction
          ? `${money(ev.transaction.amount_minor)} → ${ev.transaction.payee_id}`
          : `${label(ev.event_type)}${ev.page ? ` · ${label(ev.page)}` : ""}`,
        detail: `${session.session_id.slice(0, 12)}… · ${ev.source}`,
        tone: (ev.event_type === "transaction"
          ? "allow"
          : ev.source === "client"
            ? "warn"
            : "neutral") as ActivityItem["tone"],
      })),
    )
    .sort((a, b) => b.timestampMs - a.timestampMs)
    .slice(0, 7);

  const latestJob = labOverview?.jobs[0];

  return (
    <section className="al-panel" aria-labelledby="activity-feed-heading">
      <div className="al-panel-header">
        <div>
          <h2 id="activity-feed-heading">Activity timeline</h2>
        </div>
        {latestJob && (
          <StatusBadge tone={activeJob(latestJob) ? "warn" : "neutral"}>
            Lab: {latestJob.status}
          </StatusBadge>
        )}
      </div>

      {recentEvents.length === 0 ? (
        <EmptyState
          illustration="events"
          title="No recent browser activity"
          description="Interactions, mandate grants, and payment proposals from browser sessions appear here."
        />
      ) : (
        <div className="ov-timeline">
          {recentEvents.map((item) => (
            <div key={item.id} className="ov-timeline-item">
              <span
                className={`ov-timeline-node ${item.tone}`}
                aria-hidden="true"
              />
              <div className="ov-timeline-meta">
                <strong>{item.title}</strong>
                <small>
                  {formatTime(item.timestampMs)} · {item.detail}
                </small>
              </div>
              <button
                type="button"
                className="al-link-btn"
                onClick={() => onOpenSession(item.sessionId)}
              >
                Inspect
              </button>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
