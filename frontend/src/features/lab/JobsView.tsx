import { useEffect, useState } from "react";
import { labClient } from "../../api/lab";
import { EmptyState } from "../../components/shared/EmptyState";
import { StatusBadge } from "../../components/shared/StatusBadge";
import type { Job } from "../../types/lab";
import { activeJob, label } from "../../utils/format";
import { Metric } from "./LabPrimitives";

export function JobsView({
  jobs,
  selected,
  onSelect,
  act,
  onResults,
}: {
  jobs: Job[];
  selected: string;
  onSelect: (id: string) => void;
  act: (task: () => Promise<void>) => Promise<void>;
  onResults: (name: string) => void;
}) {
  const id = jobs.some((j) => j.id === selected) ? selected : jobs[0]?.id;
  const [detail, setDetail] = useState<Job | null>(null);
  const [log, setLog] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!id) return;
    let live = true;
    let offset = 0;
    let inFlight = false;
    setLog("");
    setDetail(null);
    const poll = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const result = await labClient.getJob(id, offset);
        if (!live) return;
        offset = result.next_offset ?? offset;
        setDetail(result);
        setLog((prev) => (prev + (result.log ?? "")).slice(-180000));
      } catch (e) {
        if (live) {
          setError(e instanceof Error ? e.message : "Job unavailable");
        }
      } finally {
        inFlight = false;
      }
    };
    void poll();
    const timer = window.setInterval(poll, 1500);
    const currentStageIndex = detail ? stages.indexOf(detail.stage) : -1;

  return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [id]);

  const stages =
    detail?.kind === "experiment"
      ? ["queued", "training", "evaluation", "benchmark", "complete"]
      : detail?.kind === "freeze"
        ? ["queued", "validation", "freeze", "complete"]
        : [
            "queued",
            detail?.kind === "simulate"
              ? "simulation"
              : detail?.kind === "validate"
                ? "validation"
                : detail?.kind === "benchmark"
                  ? "benchmark"
                  : "collection",
            "complete",
          ];

  const progress = log
    .split("\n")
    .reverse()
    .map((line) => {
      try {
        return JSON.parse(line) as { completed?: unknown; total?: unknown };
      } catch {
        return null;
      }
    })
    .find(
      (row): row is { completed: number; total: number } =>
        Boolean(row) &&
        typeof row?.completed === "number" &&
        typeof row?.total === "number",
    );

  const currentStageIndex = detail ? stages.indexOf(detail.stage) : -1;

  return (
    <div className="lab-job-grid">
      <section className="al-panel">
        <div className="al-panel-header">
          <h2>Recent jobs</h2>
        </div>
        <div className="lab-job-list">
          {jobs.length ? (
            jobs.map((j) => (
              <button
                type="button"
                className={`lab-job-item ${j.id === id ? "selected" : ""}`}
                key={j.id}
                onClick={() => onSelect(j.id)}
              >
                <strong>{j.name}</strong>
                <div className="lab-job-item-meta">
                  <span>{label(j.kind)}</span>
                  <StatusBadge
                    tone={
                      j.status === "succeeded"
                        ? "good"
                        : j.status === "failed"
                          ? "bad"
                          : "neutral"
                    }
                  >
                    {j.status}
                  </StatusBadge>
                </div>
                <small>{new Date(j.created_at_ms).toLocaleString()}</small>
              </button>
            ))
          ) : (
            <EmptyState
              illustration="jobs"
              title="No jobs yet"
              description="Start a collector, dataset freeze, or experiment to watch live stages."
            />
          )}
        </div>
      </section>

      <section className="al-panel">
        {error && (
          <div className="wb-error" style={{ margin: "16px" }} role="alert">
            <span>{error}</span>
          </div>
        )}
        {detail ? (
          <>
            <div className="al-panel-header">
              <div>
                <span className="al-eyebrow">{label(detail.kind)}</span>
                <h2>{detail.name}</h2>
              </div>
              <StatusBadge
                tone={
                  detail.status === "succeeded"
                    ? "good"
                    : detail.status === "failed"
                      ? "bad"
                      : "warn"
                }
              >
                {detail.status}
              </StatusBadge>
            </div>
            <div className="lab-panel-body">
              <div className="lab-stage-track">
                {stages.map((s, idx) => {
                  const isCurrent = detail.stage === s;
                  const isDone =
                    detail.status === "succeeded" ||
                    (currentStageIndex > idx && detail.status !== "failed");
                  return (
                    <span
                      key={s}
                      className={
                        isCurrent ? "current" : isDone ? "done" : ""
                      }
                    >
                      {s}
                    </span>
                  );
                })}
              </div>
              <p className="lab-help">
                {detail.message ?? label(detail.stage)}
              </p>

              {progress && (
                <div className="lab-progress">
                  <progress value={progress.completed} max={progress.total} />
                  <span>
                    {progress.completed} / {progress.total} attempted sessions
                    processed
                  </span>
                </div>
              )}

              {activeJob(detail) && (
                <div>
                  <button
                    type="button"
                    className="al-btn al-btn-secondary al-btn-sm"
                    onClick={() =>
                      void act(async () => {
                        await labClient.cancelJob(detail.id);
                      })
                    }
                  >
                    Cancel job
                  </button>
                </div>
              )}

              {detail.error && <p className="lab-warning">{detail.error}</p>}

              <pre aria-label="Live job output" className="lab-log" tabIndex={0}>
                {log || "Waiting for worker output…"}
              </pre>

              {detail.result != null && (
                <>
                  {typeof detail.result === "object" &&
                    "accepted" in detail.result && (
                      <div className="al-metric-strip">
                        {[
                          "attempted",
                          "accepted",
                          "quarantined",
                          "compromised",
                        ].map((key) => (
                          <Metric
                            key={key}
                            title={key}
                            value={String(
                              (detail.result as Record<string, unknown>)[key] ??
                                "—",
                            )}
                          />
                        ))}
                      </div>
                    )}
                  <details className="lab-disclosure" open>
                    <summary>Recorded outcome</summary>
                    <pre className="lab-json">
                      {JSON.stringify(detail.result, null, 2)}
                    </pre>
                  </details>
                </>
              )}

              {detail.status === "succeeded" &&
                detail.kind === "experiment" && (
                  <div>
                    <button
                      type="button"
                      className="al-btn al-btn-primary"
                      onClick={() => onResults(detail.name)}
                    >
                      Inspect results →
                    </button>
                  </div>
                )}

              {detail.status === "succeeded" &&
                detail.kind === "benchmark" && (
                  <div>
                    <a
                      className="al-btn al-btn-secondary"
                      href={labClient.runFileUrl(detail.name, "latency.json")}
                    >
                      Download latency JSON ↓
                    </a>
                  </div>
                )}

              <details className="lab-disclosure">
                <summary>Submitted parameters</summary>
                <pre className="lab-json">
                  {JSON.stringify(detail.parameters, null, 2)}
                </pre>
              </details>
            </div>
          </>
        ) : (
          <EmptyState
            illustration="jobs"
            title={id ? "Loading job…" : "Select a job"}
            description="Choose a recent job from the list to inspect live output and recorded results."
          />
        )}
      </section>
    </div>
  );
}
