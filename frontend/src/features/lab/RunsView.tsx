import { useState } from "react";
import { labClient } from "../../api/lab";
import { EmptyState } from "../../components/shared/EmptyState";
import { useHealth } from "../../state/health";
import type { Overview } from "../../types/lab";
import { decimal, percent, rupees, stamp } from "../../utils/format";
import { Field } from "./LabPrimitives";
import { ResultExplorer } from "./ResultExplorer";

export function RunsView({
  overview,
  busy,
  workerBusy,
  selectedRun,
  onSelectRun,
  onSubmit,
  act,
}: {
  overview: Overview;
  busy: boolean;
  workerBusy: boolean;
  selectedRun: string;
  onSelectRun: (name: string) => void;
  onSubmit: (p: Record<string, unknown>) => void;
  act: (task: () => Promise<void>) => Promise<void>;
}) {
  const { refreshHealth } = useHealth();
  const [name, setName] = useState(`experiment-${stamp()}`);
  const [dataset, setDataset] = useState(overview.releases[0]?.name ?? "");
  const [calls, setCalls] = useState(10000);
  const [model, setModel] = useState(overview.models[0]?.name ?? "");

  const activeModelName =
    overview.models.find((m) => m.model_version === overview.active_model)
      ?.name ?? "";

  const resolvedRun = overview.runs.some((r) => r.name === selectedRun)
    ? selectedRun
    : (overview.runs[0]?.name ?? "");

  return (
    <>
      <section className="al-panel" style={{ padding: "20px" }}>
        <div className="lab-model-bar">
          <div>
            <h2 style={{ fontSize: "16px", fontWeight: 600 }}>
              Workbench model
            </h2>
            <p className="lab-help" style={{ marginTop: "4px" }}>
              Applies to this server process. Earlier decisions require a new
              review after a model change.
            </p>
          </div>
          <Field title="Active scorer">
            <select
              aria-label="Active workbench scorer"
              value={activeModelName}
              onChange={(e) => {
                const run = e.target.value;
                void act(async () => {
                  await labClient.setActiveModel(run || null);
                  await refreshHealth();
                });
              }}
              disabled={busy}
            >
              <option value="">Uncalibrated rules baseline</option>
              {overview.models.map((m) => (
                <option key={m.name} value={m.name}>
                  {m.name} · {m.data_scope}
                </option>
              ))}
            </select>
          </Field>
        </div>
      </section>

      <section className="al-panel">
        <div className="al-panel-header">
          <div>
            <span className="al-eyebrow">
              Train → Calibrate → Select → Test
            </span>
            <h2>Run a frozen experiment</h2>
          </div>
        </div>
        <div className="lab-panel-body">
          <p className="lab-help">
            Fits logistic and forest candidates on train. Separate validation
            groups calibrate risk and select models. Test opens after selection.
            Changed features or models require a new locked test release.
          </p>

          <form
            className="lab-form-grid"
            onSubmit={(e) => {
              e.preventDefault();
              onSubmit({ kind: "experiment", name, dataset, calls });
            }}
          >
            <Field title="New run name">
              <input
                required
                value={name}
                pattern="[A-Za-z0-9][A-Za-z0-9_-]*"
                onChange={(e) => setName(e.target.value)}
              />
            </Field>
            <Field title="Frozen dataset">
              <select
                required
                value={dataset}
                onChange={(e) => setDataset(e.target.value)}
              >
                <option value="" disabled>
                  Select a frozen release
                </option>
                {overview.releases.map((r) => (
                  <option key={r.name}>{r.name}</option>
                ))}
              </select>
            </Field>
            <Field title="Measured handler calls">
              <select value={calls} onChange={(e) => setCalls(+e.target.value)}>
                <option value={10000}>10,000 · full benchmark</option>
                <option value={1000}>1,000 · development check</option>
                <option value={100}>100 · quick check</option>
              </select>
            </Field>
            <div className="lab-form-end">
              <p>
                Exports selected models, test predictions, source slices,
                calibration plots, cost comparisons, bootstrap intervals, and
                latency.
              </p>
              <button
                type="submit"
                className="al-btn al-btn-primary"
                disabled={busy || workerBusy || !dataset}
              >
                Train &amp; evaluate →
              </button>
            </div>
          </form>

          <details className="lab-disclosure">
            <summary>Benchmark an existing model</summary>
            <form
              style={{
                display: "flex",
                alignItems: "flex-end",
                gap: "14px",
                flexWrap: "wrap",
                marginTop: "12px",
              }}
              onSubmit={(e) => {
                e.preventDefault();
                onSubmit({
                  kind: "benchmark",
                  name: `benchmark-${stamp()}`,
                  model_run: model,
                  calls,
                });
              }}
            >
              <div style={{ minWidth: "240px" }}>
                <Field title="Model run">
                  <select
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                    required
                  >
                    <option value="" disabled>
                      Select a model
                    </option>
                    {overview.models.map((m) => (
                      <option key={m.name}>{m.name}</option>
                    ))}
                  </select>
                </Field>
              </div>
              <button
                type="submit"
                className="al-btn al-btn-secondary"
                disabled={busy || workerBusy || !model}
              >
                Run latency benchmark
              </button>
              <span className="lab-help">
                Uses the handler-call count selected above.
              </span>
            </form>
          </details>
        </div>
      </section>

      <section className="al-panel">
        <div className="al-panel-header">
          <div>
            <span className="al-eyebrow">Frozen test comparison</span>
            <h2>Experiment ledger</h2>
          </div>
          <span className="al-eyebrow">{overview.runs.length} evaluated</span>
        </div>
        <div className="lab-panel-body">
          <p className="lab-help">
            Compare runs on the same dataset hash. Different datasets are not a
            controlled comparison.
          </p>
          {overview.runs.length ? (
            <div className="wb-table-wrap">
              <table className="wb-table">
                <thead>
                  <tr>
                    <th>Run / dataset hash</th>
                    <th>Actor F1</th>
                    <th>Risk AUC</th>
                    <th>Combined cost / 1k</th>
                    <th>Legit. block</th>
                    <th>p95</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {overview.runs.map((r) => (
                    <tr key={r.name}>
                      <td>
                        <strong>{r.name}</strong>
                        <div
                          className="al-eyebrow"
                          style={{ textTransform: "none" }}
                        >
                          {r.dataset.dataset_hash.slice(0, 12)} ·{" "}
                          {r.summary.sessions} test sessions
                        </div>
                      </td>
                      <td className="mono tabular">
                        {decimal(r.summary.actor_macro_f1)}
                      </td>
                      <td className="mono tabular">
                        {decimal(r.summary.risk_roc_auc)}
                      </td>
                      <td className="mono tabular">
                        {r.summary.policies
                          ? rupees(
                              r.summary.policies.combined.cost_per_1000_inr,
                            )
                          : "—"}
                      </td>
                      <td className="mono tabular">
                        {percent(
                          r.summary.policies?.combined.legitimate_action_rates
                            .block,
                        )}
                      </td>
                      <td className="mono tabular">
                        {decimal(r.latency?.overall.p95_ms, 1)} ms
                        {r.latency && (
                          <div
                            className="al-eyebrow"
                            style={{ textTransform: "none" }}
                          >
                            {r.latency.overall.calls.toLocaleString()} calls
                            {r.latency.overall.calls < 10000
                              ? " · quick check"
                              : ""}
                          </div>
                        )}
                      </td>
                      <td>
                        <button
                          type="button"
                          className="al-link-btn"
                          onClick={() => onSelectRun(r.name)}
                        >
                          Inspect →
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState
              illustration="runs"
              title="No evaluated runs yet"
              description="Select a frozen release above to train and evaluate candidate models."
            />
          )}
        </div>
      </section>

      <ResultExplorer name={resolvedRun} />
    </>
  );
}
