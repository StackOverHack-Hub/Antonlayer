import { EmptyState } from "../../components/shared/EmptyState";
import { Icon } from "../../components/shared/Icon";
import { StatusBadge } from "../../components/shared/StatusBadge";
import type { Snapshot } from "../../types/bank";
import { formatRelativeTime, money } from "../../utils/format";

export function RecentSessionsTable({
  sessions,
  lastOpenedMap,
  loading,
  onOpenSession,
  onStartNewSession,
}: {
  sessions: Snapshot[];
  lastOpenedMap: Record<string, number>;
  loading: boolean;
  onOpenSession: (sessionId: string) => void;
  onStartNewSession: () => void;
}) {
  return (
    <section className="al-panel" aria-labelledby="recent-sessions-heading">
      <div className="al-panel-header">
        <div>
          <h2 id="recent-sessions-heading">Recent browser sessions</h2>
        </div>
        <StatusBadge tone="neutral">{sessions.length} known</StatusBadge>
      </div>

      {loading && sessions.length === 0 ? (
        <div
          className="al-loading-rows"
          aria-busy="true"
          aria-label="Loading browser-known sessions"
        >
          {[0, 1, 2].map((row) => (
            <div key={row} className="al-loading-row">
              <span className="al-skeleton" />
              <span className="al-skeleton" />
              <span className="al-skeleton" />
            </div>
          ))}
        </div>
      ) : sessions.length === 0 ? (
        <EmptyState
          illustration="sessions"
          title="No browser sessions recorded yet"
          description="Sessions you open or create in this browser appear here. Participant collection links are automatically excluded."
          action={
            <button
              type="button"
              className="al-btn al-btn-primary al-btn-sm"
              onClick={onStartNewSession}
            >
              <Icon name="plus" size={14} />
              <span>Create first session</span>
            </button>
          }
        />
      ) : (
        <div className="wb-table-wrap">
          <table className="wb-table">
            <thead>
              <tr>
                <th>Session</th>
                <th>Mode</th>
                <th>Balance</th>
                <th>Latest gate</th>
                <th>Updated</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {sessions.map((session) => {
                const latestPayment = session.payments[0];
                const latestDecision = latestPayment?.decision;
                const ts =
                  lastOpenedMap[session.session_id] ??
                  session.events.at(-1)?.timestamp_ms ??
                  session.created_at_ms;

                return (
                  <tr key={session.session_id}>
                    <td className="mono">{session.session_id.slice(0, 14)}…</td>
                    <td>
                      <StatusBadge
                        tone={session.mode === "human" ? "neutral" : "good"}
                      >
                        {session.mode}
                      </StatusBadge>
                    </td>
                    <td className="mono tabular">
                      {money(session.balance_minor)}
                    </td>
                    <td>
                      {latestDecision ? (
                        <StatusBadge tone={latestDecision.action}>
                          {latestDecision.action.replace("_", " ")} ·{" "}
                          {latestDecision.trust_score}
                        </StatusBadge>
                      ) : (
                        <span style={{ color: "var(--text-muted)" }}>
                          No payments
                        </span>
                      )}
                    </td>
                    <td className="mono">
                      {ts ? formatRelativeTime(ts) : "—"}
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <button
                        type="button"
                        className="al-link-btn"
                        onClick={() => onOpenSession(session.session_id)}
                      >
                        <span>Open</span>
                        <Icon name="arrow" size={13} />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
