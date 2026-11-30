import { useEffect, useState } from "react";
import { labClient } from "../../api/lab";
import { Icon } from "../../components/shared/Icon";
import { useHealth } from "../../state/health";
import type { LabTab } from "../../state/router";
import { useShell } from "../../state/shell";
import type { Job, Overview } from "../../types/lab";
import { activeJob, label } from "../../utils/format";
import { CollectView } from "./CollectView";
import { DataView } from "./DataView";
import { JobsView } from "./JobsView";
import { Metric } from "./LabPrimitives";
import { RunsView } from "./RunsView";

const empty: Overview = {
  collections: [],
  releases: [],
  runs: [],
  models: [],
  jobs: [],
  active_model: "rules-v0.1",
};

const viewHeadings: Record<LabTab, { title: string; subtitle: string }> = {
  collect: {
    title: "Build the evidence.",
    subtitle: "Run collectors, hand off human tasks, and retain failures.",
  },
  data: {
    title: "Freeze what you test.",
    subtitle:
      "Inspect provenance, validate records, and lock independent groups.",
  },
  runs: {
    title: "Inspect the results.",
    subtitle:
      "Train on frozen data. Read the weak slices alongside the strong ones.",
  },
  jobs: {
    title: "Watch the work.",
    subtitle: "Live stages and logs, with durable outcomes and cancellation.",
  },
};

export function ResearchLabPage({
  activeTab,
  onNavigateTab,
}: {
  activeTab: LabTab;
  onNavigateTab: (tab: LabTab) => void;
}) {
  const { refreshHealth } = useHealth();
  const { setActiveJobInfo, setTopbarAction } = useShell();

  const [overview, setOverview] = useState<Overview>(empty);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [selectedJob, setSelectedJob] = useState("");
  const [selectedRun, setSelectedRun] = useState("");

  async function refresh() {
    const result = await labClient.getOverview();
    setOverview(result);
    setLoaded(true);
  }

  useEffect(() => {
    let live = true;
    let loading = false;
    const load = () => {
      if (loading) return;
      loading = true;
      void labClient
        .getOverview()
        .then((o) => {
          if (live) {
            setOverview(o);
            setLoaded(true);
            setLoadError("");
          }
        })
        .catch((e: Error) => {
          if (live) setLoadError(e.message);
        })
        .finally(() => {
          loading = false;
        });
    };
    void load();
    const interval = window.setInterval(load, 4000);
    return () => {
      live = false;
      window.clearInterval(interval);
    };
  }, []);

  async function act(task: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await task();
      await refresh();
      await refreshHealth();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Operation failed.");
    } finally {
      setBusy(false);
    }
  }

  function submit(parameters: Record<string, unknown>) {
    void act(async () => {
      const job: Job = await labClient.submitJob(parameters);
      setSelectedJob(job.id);
      onNavigateTab("jobs");
    });
  }

  const running = overview.jobs.find(activeJob);

  useEffect(() => {
    setActiveJobInfo(
      running
        ? { id: running.id, name: running.name, stage: running.stage }
        : null,
    );
    return () => setActiveJobInfo(null);
  }, [running?.id, running?.name, running?.stage, setActiveJobInfo]);

  useEffect(() => {
    setTopbarAction(
      <button
        type="button"
        className="al-btn al-btn-secondary al-btn-sm"
        aria-label="Refresh research workspace"
        onClick={() => void act(refresh)}
        disabled={busy}
      >
        <Icon name="refresh" size={13} />
        <span>Refresh</span>
      </button>,
    );
    return () => setTopbarAction(null);
  }, [busy, setTopbarAction]);

  const selectedDatasetHash = overview.runs.find((r) => r.name === selectedRun)
    ?.dataset.dataset_hash;
  const activeModel = overview.models.find(
    (model) => model.model_version === overview.active_model,
  );
  const latest =
    overview.releases.find((r) => r.dataset_hash === selectedDatasetHash) ??
    overview.releases.find(
      (r) => r.dataset_hash === activeModel?.dataset_hash,
    ) ??
    overview.runs[0]?.dataset ??
    overview.releases.at(-1);
  const heading = viewHeadings[activeTab];

  return (
    <div className="lab-page">
      <section className="lab-header">
        <div>
          <div className="al-eyebrow">Experiment operations / Local CPU</div>
          <h1>
            {heading.title.slice(0, -1)}
            <span>.</span>
          </h1>
          <p>{heading.subtitle}</p>
        </div>

        <div
          className="lab-tab-strip"
          role="tablist"
          aria-label="Research lab sections"
        >
          {(
            [
              ["collect", "01 Collect"],
              ["data", "02 Datasets"],
              ["runs", "03 Experiments"],
              ["jobs", "04 Jobs"],
            ] as const
          ).map(([tab, text]) => (
            <button
              key={tab}
              type="button"
              role="tab"
              aria-selected={activeTab === tab}
              className={`lab-tab-btn ${activeTab === tab ? "active" : ""}`}
              onClick={() => onNavigateTab(tab)}
            >
              <span>{text}</span>
              {tab === "jobs" && running && <span className="lab-live-dot" />}
            </button>
          ))}
        </div>
      </section>

      {(error || loadError) && (
        <div className="wb-error" role="alert">
          <span>{error || loadError}</span>
          <button
            type="button"
            className="wb-error-close"
            onClick={() => {
              setError("");
              setLoadError("");
            }}
            aria-label="Dismiss error"
          >
            <Icon name="x" size={16} />
          </button>
        </div>
      )}

      {running && activeTab !== "jobs" && (
        <button
          type="button"
          className="lab-running-banner"
          onClick={() => {
            setSelectedJob(running.id);
            onNavigateTab("jobs");
          }}
        >
          <span className="lab-live-dot" />
          <strong>{running.name}</strong>
          <span>{label(running.stage)}</span>
          <span>View live job →</span>
        </button>
      )}

      {!loaded ? (
        <div
          className="lab-loading"
          aria-busy="true"
          aria-label="Loading the research workspace"
        >
          <div className="al-metric-strip">
            {[0, 1, 2, 3].map((n) => (
              <div className="al-metric-cell" key={n}>
                <span className="al-skeleton line" />
                <span className="al-skeleton figure" />
                <span className="al-skeleton line" />
              </div>
            ))}
          </div>
          <div className="al-panel al-loading-rows">
            {[0, 1, 2, 3].map((n) => (
              <div className="al-loading-row" key={n}>
                <span className="al-skeleton" />
                <span className="al-skeleton" />
                <span className="al-skeleton" />
              </div>
            ))}
          </div>
        </div>
      ) : (
        <>
          <section className="al-metric-strip" aria-label="Research summary">
            <Metric
              title="Raw collections"
              value={overview.collections.length}
              note={`${overview.collections.reduce((n, c) => n + c.sessions, 0).toLocaleString()} records across all batches`}
            />
            <Metric
              title="Frozen releases"
              value={overview.releases.length}
              note="Grouped train / calibration / selection / test"
            />
            <Metric
              title="Observed / human"
              value={
                latest
                  ? `${latest.observed_primary_sessions} / ${latest.observed_human_sessions}`
                  : "0 / 0"
              }
              note={latest ? `Release: ${latest.name}` : "No release yet"}
            />
            <Metric
              title="Evaluated runs"
              value={overview.runs.length}
              note={
                latest?.competition_data_gate_passed
                  ? "Collection minimum met in selected release"
                  : "Observed-data minimum remains unmet"
              }
            />
          </section>

          {activeTab === "collect" && (
            <CollectView
              busy={busy}
              workerBusy={Boolean(running)}
              onSubmit={submit}
              act={act}
            />
          )}
          {activeTab === "data" && (
            <DataView
              overview={overview}
              busy={busy || Boolean(running)}
              onSubmit={submit}
            />
          )}
          {activeTab === "runs" && (
            <RunsView
              overview={overview}
              busy={busy}
              workerBusy={Boolean(running)}
              selectedRun={selectedRun}
              onSelectRun={setSelectedRun}
              onSubmit={submit}
              act={act}
            />
          )}
          {activeTab === "jobs" && (
            <JobsView
              jobs={overview.jobs}
              selected={selectedJob}
              onSelect={setSelectedJob}
              act={act}
              onResults={(name) => {
                setSelectedRun(name);
                onNavigateTab("runs");
              }}
            />
          )}
        </>
      )}

      <p
        className="al-eyebrow"
        style={{ textTransform: "none", letterSpacing: "0.02em" }}
      >
        Research outputs stay local · simulation is labelled separately · human
        consent is never inferred.
      </p>
    </div>
  );
}
