import { Fragment, useState } from "react";
import { EmptyState } from "../../components/shared/EmptyState";
import { Icon } from "../../components/shared/Icon";
import { StatusBadge } from "../../components/shared/StatusBadge";
import type { BankEvent } from "../../types/bank";
import { formatTime, money } from "../../utils/format";

type FilterMode = "all" | "transactions" | "telemetry";

export function EventLogTable({
  events,
  sessionId,
  allEvents,
  payeeName,
  onToggleAll,
  onExportJson,
}: {
  events: BankEvent[];
  sessionId: string | null;
  allEvents: boolean;
  payeeName: (id: string) => string;
  onToggleAll: () => void;
  onExportJson: () => void;
}) {
  const [filter, setFilter] = useState<FilterMode>("all");
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const filtered = events.filter((ev) => {
    if (filter === "transactions") return ev.event_type === "transaction";
    if (filter === "telemetry") return ev.source === "client";
    return true;
  });

  const visible = allEvents ? filtered : filtered.slice(0, 6);

  return (
    <section
      className="al-panel"
      id="events"
      aria-labelledby="events-heading"
    >
      <div className="al-panel-header" style={{ flexWrap: "wrap" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
          <h2 id="events-heading">Session event log</h2>
          <StatusBadge tone="neutral">{events.length}</StatusBadge>
        </div>

        <div className="wb-events-toolbar">
          <div
            className="wb-filter-pills"
            role="group"
            aria-label="Filter events"
          >
            {(
              [
                ["all", "All"],
                ["transactions", "Transactions"],
                ["telemetry", "Client telemetry"],
              ] as const
            ).map(([key, text]) => (
              <button
                key={key}
                type="button"
                className={`wb-filter-pill ${filter === key ? "active" : ""}`}
                onClick={() => setFilter(key)}
              >
                {text}
              </button>
            ))}
          </div>

          <button
            type="button"
            className="al-btn al-btn-secondary al-btn-sm"
            onClick={onExportJson}
            disabled={!sessionId}
          >
            <Icon name="download" size={14} />
            <span>Export JSON</span>
          </button>
        </div>
      </div>

      {visible.length === 0 ? (
        <EmptyState
          illustration="events"
          title="No matching session events"
          description="Events appear as telemetry, authority updates, and transactions are recorded."
        />
      ) : (
        <div className="wb-table-wrap">
          <table className="wb-table">
            <thead>
              <tr>
                <th>Seq</th>
                <th>Time</th>
                <th>Event</th>
                <th>Context</th>
                <th>Channel / device</th>
                <th>Count</th>
                <th>Source</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((event) => {
                const isExpanded = expandedId === event.event_id;
                const isTx = event.event_type === "transaction";
                return (
                  <Fragment key={event.event_id}>
                    <tr
                      className="expandable"
                      onClick={() =>
                        setExpandedId(isExpanded ? null : event.event_id)
                      }
                    >
                      <td className="mono tabular">
                        {String(event.server_sequence).padStart(3, "0")}
                      </td>
                      <td className="mono tabular">
                        {formatTime(event.timestamp_ms)}
                      </td>
                      <td>
                        <StatusBadge tone={isTx ? "allow" : "neutral"}>
                          {event.event_type.replaceAll("_", " ")}
                        </StatusBadge>
                      </td>
                      <td>
                        {event.transaction
                          ? `${money(event.transaction.amount_minor)} → ${payeeName(event.transaction.payee_id)}`
                          : (event.page?.replaceAll("_", " ") ?? "—")}
                      </td>
                      <td className="mono">
                        {event.client?.control_channel ?? "—"} ·{" "}
                        {event.device?.kind ?? "desktop"}
                      </td>
                      <td className="mono tabular">
                        {event.interaction_count ?? "—"}
                      </td>
                      <td>
                        <StatusBadge
                          tone={event.source === "client" ? "warn" : "neutral"}
                        >
                          {event.source}
                        </StatusBadge>
                      </td>
                    </tr>
                    {isExpanded && (
                      <tr className="wb-event-detail-row">
                        <td colSpan={7}>
                          <div className="wb-kv-grid">
                            <div className="wb-kv-item">
                              <span>Event ID</span>
                              <strong>{event.event_id}</strong>
                            </div>
                            <div className="wb-kv-item">
                              <span>Browser</span>
                              <strong>
                                {event.device?.browser ?? "Unknown"}
                              </strong>
                            </div>
                            {event.transaction && (
                              <>
                                <div className="wb-kv-item">
                                  <span>Transaction ID</span>
                                  <strong>
                                    {event.transaction.transaction_id}
                                  </strong>
                                </div>
                                <div className="wb-kv-item">
                                  <span>Delegated / Agent</span>
                                  <strong>
                                    {event.transaction.delegated
                                      ? (event.transaction.agent_id ?? "Yes")
                                      : "No"}
                                  </strong>
                                </div>
                              </>
                            )}
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <div className="wb-events-footer">
        <span className="mono">
          {sessionId ? `${sessionId.slice(0, 18)}…` : "Waiting for session"} ·
          newest first
        </span>
        <button
          type="button"
          className="al-link-btn"
          onClick={onToggleAll}
          disabled={filtered.length <= 6}
        >
          <span>
            {allEvents
              ? "Show latest events"
              : `View all ${filtered.length} events`}
          </span>
          <Icon name="chevron" size={13} />
        </button>
      </div>
    </section>
  );
}
