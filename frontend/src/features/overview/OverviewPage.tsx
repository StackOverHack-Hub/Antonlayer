import { useCallback, useEffect, useState } from "react";
import { ApiError } from "../../api/client";
import { labClient } from "../../api/lab";
import { workbenchApi } from "../../api/workbench";
import { Icon } from "../../components/shared/Icon";
import { useHealth } from "../../state/health";
import { useRouter } from "../../state/router";
import {
  listKnownSessionIds,
  pruneKnownSession,
  registerKnownSession,
  setActiveSessionId,
} from "../../state/sessionRegistry";
import { useShell } from "../../state/shell";
import type { Scenario, Snapshot } from "../../types/bank";
import type { Overview as LabOverview } from "../../types/lab";
import { ActivitySummary } from "./ActivitySummary";
import { OverviewMetrics } from "./OverviewMetrics";
import { RecentSessionsTable } from "./RecentSessionsTable";
import { TrustPosture } from "./TrustPosture";

export function OverviewPage() {
  const { health, modelLabel, connection } = useHealth();
  const { navigate, clearRequestedSession } = useRouter();
  const { setTopbarAction } = useShell();

  const [sessions, setSessions] = useState<Snapshot[]>([]);
  const [lastOpenedMap, setLastOpenedMap] = useState<Record<string, number>>(
    {},
  );
  const [labOverview, setLabOverview] = useState<LabOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    const known = listKnownSessionIds();
    const map: Record<string, number> = {};
    for (const entry of known) {
      map[entry.session_id] = entry.last_opened_ms;
    }
    setLastOpenedMap(map);

    const [sessionResults, labResult] = await Promise.all([
      Promise.allSettled(
        known.map((entry) => workbenchApi.getSession(entry.session_id)),
      ),
      labClient.getOverview().catch(() => null),
    ]);

    const liveSessions: Snapshot[] = [];
    sessionResults.forEach((result, idx) => {
      const id = known[idx].session_id;
      if (result.status === "fulfilled") {
        if (result.value.setup !== "observed") {
          liveSessions.push(result.value);
        } else {
          pruneKnownSession(id);
        }
      } else if (
        result.reason instanceof ApiError &&
        result.reason.status === 404
      ) {
        pruneKnownSession(id);
      }
    });

    setSessions(liveSessions);
    setLabOverview(labResult);
    setLoading(false);
  }, []);

  useEffect(() => {
    if (connection === "online") void loadData();
    else if (connection === "offline") setLoading(false);
  }, [loadData, connection]);

  useEffect(() => {
    setTopbarAction(
      <button
        type="button"
        className="al-btn al-btn-secondary al-btn-sm"
        aria-label="Refresh overview"
        onClick={() => void loadData()}
        disabled={loading}
      >
        <Icon name="refresh" size={13} />
        <span>Refresh</span>
      </button>,
    );
    return () => setTopbarAction(null);
  }, [loadData, loading, setTopbarAction]);

  function openSessionInWorkbench(sessionId: string) {
    clearRequestedSession();
    setActiveSessionId(sessionId);
    navigate({ page: "workbench" });
  }

  async function startNewManualSession() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      clearRequestedSession();
      const created = await workbenchApi.createSession("human");
      registerKnownSession(created);
      navigate({ page: "workbench" });
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Failed to create session.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function launchScenario(scenario: Scenario) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      clearRequestedSession();
      const state = await workbenchApi.runDemo(scenario);
      registerKnownSession(state);
      navigate({ page: "workbench" });
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Failed to launch scenario.",
      );
    } finally {
      setBusy(false);
    }
  }

  const scoredDecisions = sessions.flatMap((s) =>
    s.payments
      .map((p) => p.decision)
      .filter((d): d is NonNullable<typeof d> => d !== null),
  );
  return (
    <div className="ov-page">
      <section className="ov-hero-band">
        <div className="ov-hero-copy">
          <div>
            <div className="ov-context-label">
              <span className="ov-context-line" />
              AGENT TRUST INTELLIGENCE
            </div>
            <h1>
              Verify authority before funds move<span>.</span>
            </h1>
            <p>
              A clear view of who is acting, what they can do, and when a
              payment needs your review.
            </p>
          </div>
          <div className="ov-hero-actions">
            <button
              type="button"
              className="al-btn al-btn-primary"
              onClick={() => navigate({ page: "workbench" })}
            >
              <span>Open Payment Workbench</span>
              <Icon name="arrow" size={15} />
            </button>
            <button
              type="button"
              className="al-btn al-btn-secondary"
              onClick={() => void startNewManualSession()}
              disabled={busy}
            >
              <Icon name="plus" size={15} />
              <span>New manual session</span>
            </button>
          </div>
          <div className="ov-evidence-rail">
            <span>
              <Icon name="shield" size={13} />
              Actor identity
            </span>
            <span>
              <Icon name="key" size={13} />
              Scoped authority
            </span>
            <span>
              <Icon name="runs" size={13} />
              Payment risk
            </span>
          </div>
        </div>

        <TrustPosture
          decisions={scoredDecisions}
          sessionCount={sessions.length}
          loading={loading}
        />
      </section>

      {error && (
        <div className="wb-error" role="alert">
          <span>{error}</span>
          <button
            type="button"
            className="wb-error-close"
            onClick={() => setError("")}
            aria-label="Dismiss error"
          >
            <Icon name="x" size={16} />
          </button>
        </div>
      )}

      <OverviewMetrics
        loading={loading}
        sessions={sessions}
        labOverview={labOverview}
        health={health}
        modelLabel={modelLabel()}
      />

      <div className="ov-section-heading">
        <div>
          <span className="al-eyebrow">WORKSPACE</span>
          <h2>From session to decision</h2>
        </div>
        <span>Explore a payment or build the evidence.</span>
      </div>
      <section className="ov-rail-grid" aria-label="Scenarios and pipelines">
        <div className="al-panel">
          <div className="al-panel-header">
            <h2>Demo scenarios</h2>
            <span className="al-eyebrow">1-click trace</span>
          </div>
          <div className="ov-list-rows">
            {[
              {
                id: "human" as Scenario,
                num: "01",
                title: "Human payment",
                desc: "Browser channel paying a known utility",
              },
              {
                id: "legitimate-agent" as Scenario,
                num: "02",
                title: "Authorized agent",
                desc: "Signed request within mandate limits",
              },
              {
                id: "malicious-agent" as Scenario,
                num: "03",
                title: "Compromised agent",
                desc: "Redirected payee triggers policy block",
              },
            ].map((item) => (
              <button
                key={item.id}
                type="button"
                className="ov-list-row"
                onClick={() => void launchScenario(item.id)}
                disabled={busy}
              >
                <span className="ov-list-row-left">
                  <span className="ov-list-num">{item.num}</span>
                  <span className="ov-list-copy">
                    <strong>{item.title}</strong>
                    <small>{item.desc}</small>
                  </span>
                </span>
                <Icon name="arrow" size={14} />
              </button>
            ))}
          </div>
        </div>

        <div className="al-panel">
          <div className="al-panel-header">
            <h2>Research Lab pipeline</h2>
            <span className="al-eyebrow">Local evaluation</span>
          </div>
          <div className="ov-lab-pipeline">
            <button
              type="button"
              className="ov-lab-step"
              onClick={() => navigate({ page: "lab", tab: "collect" })}
            >
              <div className="ov-lab-step-top">
                <span className="al-eyebrow">01 / Collect</span>
                <Icon name="arrow" size={13} />
              </div>
              <div>
                <strong>
                  {labOverview ? labOverview.collections.length : "—"} raw
                  collections
                </strong>
                <small>Script, Ollama LLM &amp; consented human tasks</small>
              </div>
            </button>

            <button
              type="button"
              className="ov-lab-step"
              onClick={() => navigate({ page: "lab", tab: "data" })}
            >
              <div className="ov-lab-step-top">
                <span className="al-eyebrow">02 / Datasets</span>
                <Icon name="arrow" size={13} />
              </div>
              <div>
                <strong>
                  {labOverview ? labOverview.releases.length : "—"} frozen
                  releases
                </strong>
                <small>Grouped splits &amp; provenance verification</small>
              </div>
            </button>

            <button
              type="button"
              className="ov-lab-step"
              onClick={() => navigate({ page: "lab", tab: "runs" })}
            >
              <div className="ov-lab-step-top">
                <span className="al-eyebrow">03 / Experiments</span>
                <Icon name="arrow" size={13} />
              </div>
              <div>
                <strong>
                  {labOverview ? labOverview.runs.length : "—"} evaluated runs
                </strong>
                <small>Calibration, policy cost &amp; model hot-swap</small>
              </div>
            </button>

            <button
              type="button"
              className="ov-lab-step"
              onClick={() => navigate({ page: "lab", tab: "jobs" })}
            >
              <div className="ov-lab-step-top">
                <span className="al-eyebrow">04 / Job monitor</span>
                <Icon name="arrow" size={13} />
              </div>
              <div>
                <strong>
                  {labOverview ? labOverview.jobs.length : "—"} recorded jobs
                </strong>
                <small>Live worker streams &amp; cancellation</small>
              </div>
            </button>
          </div>
        </div>
      </section>

      <div className="ov-main-grid">
        <RecentSessionsTable
          sessions={sessions}
          lastOpenedMap={lastOpenedMap}
          loading={loading}
          onOpenSession={openSessionInWorkbench}
          onStartNewSession={() => void startNewManualSession()}
        />
        <ActivitySummary
          sessions={sessions}
          labOverview={labOverview}
          onOpenSession={openSessionInWorkbench}
        />
      </div>

      <div className="ov-disclosure-note">
        <span>
          Scope: Overview displays sessions registered in this browser on the
          active mock bank (excluding observed collection tasks), not
          server-wide totals.
        </span>
        <span className="mono">{modelLabel()}</span>
      </div>
    </div>
  );
}
