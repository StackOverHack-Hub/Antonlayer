import { useEffect, useState } from "react";
import { labClient } from "../../api/lab";
import { EmptyState } from "../../components/shared/EmptyState";
import { StatusBadge } from "../../components/shared/StatusBadge";
import type { Prediction, RunDetail } from "../../types/lab";
import { decimal, label, percent, rupees } from "../../utils/format";
import { Field, Metric } from "./LabPrimitives";
import { ReliabilityPlot } from "./ReliabilityPlot";

export function ResultExplorer({ name }: { name: string }) {
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [slice, setSlice] = useState("all");
  const [source, setSource] = useState("");
  const [errors, setErrors] = useState(false);
  const [offset, setOffset] = useState(0);
  const [predictions, setPredictions] = useState<{
    total: number;
    rows: Prediction[];
  }>({ total: 0, rows: [] });
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    setDetail(null);
    setSlice("all");
    setOffset(0);
    if (name) {
      void labClient
        .getRun(name)
        .then((d) => {
          if (live) setDetail(d);
        })
        .catch((e: Error) => {
          if (live) setError(e.message);
        });
    }
    return () => {
      live = false;
    };
  }, [name]);

  useEffect(() => {
    let live = true;
    if (name) {
      void labClient
        .getRunPredictions(name, { offset, errorsOnly: errors, source })
        .then((p) => {
          if (live) setPredictions(p);
        })
        .catch((e: Error) => {
          if (live) setError(e.message);
        });
    }
    return () => {
      live = false;
    };
  }, [name, source, errors, offset]);

  if (!name) return null;
  if (!detail) {
    return (
      <section className="al-panel">
        <div className="al-empty">
          <p>{error || "Loading result artifacts…"}</p>
        </div>
      </section>
    );
  }

  const m = detail.metrics.slices[slice];
  const d = detail.metrics.dataset;

  return (
    <section className="al-panel">
      <div className="al-panel-header" style={{ flexWrap: "wrap" }}>
        <div>
          <span className="al-eyebrow">Result inspector</span>
          <h2>{name}</h2>
        </div>
        <div style={{ display: "flex", gap: "12px", alignItems: "center" }}>
          <a
            className="al-btn al-btn-secondary al-btn-sm"
            href={labClient.runExportUrl(name, "zip")}
          >
            Export experiment ↓
          </a>
          <a
            className="al-link-btn"
            href={labClient.runExportUrl(name, "csv")}
          >
            Predictions CSV ↓
          </a>
        </div>
      </div>

      <div className="lab-panel-body">
        <div className="lab-warning">
          <strong>
            {d.data_scope === "development_mixed"
              ? "Development data"
              : "Observed collection"}{" "}
            · {d.observed_human_sessions} consented human sessions
          </strong>
          <span>
            Collection minimum{" "}
            {d.competition_data_gate_passed ? "met" : "unmet"}. Read
            observed-source and hard-mode slices before using aggregate metrics.
            These are not measured bank savings.
          </span>
        </div>

        {typeof detail.selection === "object" &&
          detail.selection !== null &&
          "risk_fallback" in detail.selection && (
            <div className="lab-warning">
              <strong>Task approval features are enabled</strong>
              <span>
                Risk uses a verified task approval for observed agent payments.
                Sessions without that approval use a separate behavioural
                model. The combined policy also enforces exact task approval as
                a hard control. Read the interpretation report to separate model
                results from that control.
              </span>
            </div>
          )}

        {detail.study && (
          <div className="al-panel" style={{ padding: "18px" }}>
            <h3 style={{ fontSize: "15px", fontWeight: 600, marginBottom: "6px" }}>
              What changed on the same fresh test
            </h3>
            <p className="lab-help" style={{ marginBottom: "12px" }}>
              Previous model {detail.study.baseline_version} and its original
              policy, compared with {detail.study.model_version}. Signed task
              approval is new runtime evidence. This comparison does not
              establish general fraud detection.
            </p>
            <div className="wb-table-wrap">
              <table className="wb-table">
                <thead>
                  <tr>
                    <th>Scope</th>
                    <th>Risk AUC: old → new</th>
                    <th>Legitimate blocks: old → new</th>
                  </tr>
                </thead>
                <tbody>
                  {["all_observed", "observed_llm", "observed_script"].map(
                    (key) => {
                      const comparison = detail.study!.comparison[key];
                      if (!comparison) return null;
                      const old = comparison.old_weights_old_policy;
                      const next = comparison.new_weights_new_policy;
                      if (!old || !next) return null;
                      return (
                        <tr key={key}>
                          <td>
                            {label(key)} · {next.sessions}
                          </td>
                          <td className="mono tabular">
                            {decimal(old.risk_roc_auc)} →{" "}
                            {decimal(next.risk_roc_auc)}
                          </td>
                          <td className="mono tabular">
                            {percent(
                              old.policies?.combined.legitimate_action_rates
                                .block,
                            )}{" "}
                            →{" "}
                            {percent(
                              next.policies?.combined.legitimate_action_rates
                                .block,
                            )}
                          </td>
                        </tr>
                      );
                    },
                  )}
                </tbody>
              </table>
            </div>
            <div style={{ marginTop: "12px" }}>
              <a
                className="al-link-btn"
                href={labClient.runFileUrl(name, "interpretation.md")}
              >
                Read the comparison, ablations and remaining failures ↓
              </a>
            </div>
            {detail.files.includes("improvements.png") && (
              <img
                className="lab-eval-img"
                src={labClient.runFileUrl(name, "improvements.png")}
                alt="Same-test risk ranking, legitimate blocks, compromise blocking and behavioural-only ablation"
              />
            )}
          </div>
        )}

        <div
          style={{
            display: "flex",
            gap: "18px",
            alignItems: "flex-end",
            flexWrap: "wrap",
          }}
        >
          <div style={{ minWidth: "260px" }}>
            <Field title="Evaluation slice">
              <select
                value={slice}
                onChange={(e) => setSlice(e.target.value)}
              >
                {Object.entries(detail.metrics.slices).map(([key, value]) => (
                  <option key={key} value={key}>
                    {label(key)} · {value.sessions} sessions
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <span className="al-eyebrow" style={{ paddingBottom: "10px" }}>
            {m.groups ?? 0} independent groups · model{" "}
            {detail.metrics.model_version}
          </span>
        </div>

        {m.status === "unavailable" ? (
          <EmptyState
            illustration="runs"
            title="Slice unavailable"
            description="This slice has no collected sessions. No score is available."
          />
        ) : (
          <>
            <div className="al-metric-strip">
              <Metric
                title="Actor macro-F1"
                value={decimal(m.actor_macro_f1)}
                note={`Rules ${decimal(m.rule_actor_macro_f1)} · metadata ablation ${decimal(m.metadata_actor_macro_f1)}`}
              />
              <Metric
                title="Risk ROC-AUC"
                value={decimal(m.risk_roc_auc)}
                note={
                  m.risk_roc_auc == null
                    ? "Undefined with one outcome"
                    : "Ranking on this slice only"
                }
              />
              <Metric
                title="Risk average precision"
                value={decimal(m.risk_pr_auc_average_precision)}
                note={`Brier ${decimal(m.risk_brier)} · log loss ${decimal(m.risk_log_loss)}`}
              />
              <Metric
                title="Reason coverage"
                value={percent(m.reason_coverage)}
                note={`${m.sessions} payment decisions`}
              />
            </div>

            <div className="lab-chart-grid">
              <div>
                <h3 style={{ fontSize: "14px", fontWeight: 600, marginBottom: "4px" }}>
                  Actor confusion matrix
                </h3>
                <p className="lab-help">
                  Rows: actual actor. Columns: predicted actor.
                </p>
                <table className="lab-confusion">
                  <thead>
                    <tr>
                      <th />
                      <th>Human</th>
                      <th>Script</th>
                      <th>LLM</th>
                    </tr>
                  </thead>
                  <tbody>
                    {m.actor_confusion_matrix?.map((row, i) => {
                      const maxVal = Math.max(
                        1,
                        ...m.actor_confusion_matrix!.flat(),
                      );
                      return (
                        <tr key={i}>
                          <th>{["Human", "Script", "LLM"][i]}</th>
                          {row.map((n, j) => {
                            const ratio = n / maxVal;
                            return (
                              <td
                                key={j}
                                style={{
                                  background: `color-mix(in srgb, var(--accent) ${Math.min(68, ratio * 68)}%, var(--bg-surface-subtle))`,
                                  color:
                                    ratio > 0.65
                                      ? "var(--text-on-accent)"
                                      : "var(--text-primary)",
                                }}
                              >
                                {n}
                              </td>
                            );
                          })}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
                <div style={{ display: "flex", gap: "14px", flexWrap: "wrap" }}>
                  {Object.entries(m.actor_recall ?? {}).map(([actor, v]) => (
                    <span key={actor} className="al-eyebrow" style={{ textTransform: "none" }}>
                      {label(actor)} recall: {percent(v)}
                    </span>
                  ))}
                </div>
              </div>

              <ReliabilityPlot metrics={m} />
            </div>

            <div>
              <h3 style={{ fontSize: "14px", fontWeight: 600, marginBottom: "10px" }}>
                Policy cost &amp; legitimate friction
              </h3>
              <div className="wb-table-wrap">
                <table className="wb-table">
                  <thead>
                    <tr>
                      <th>Policy</th>
                      <th>Matrix cost / 1,000</th>
                      <th>Allow</th>
                      <th>Step-up</th>
                      <th>Hold</th>
                      <th>Block</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(m.policies ?? {}).map(([policy, p]) => (
                      <tr key={policy}>
                        <td>
                          <strong>
                            {policy === "mandate_only" && detail.study
                              ? "Authority only (mandate + task)"
                              : label(policy)}
                          </strong>
                        </td>
                        <td className="mono tabular">
                          {rupees(p.cost_per_1000_inr)}
                        </td>
                        {["allow", "step_up", "hold", "block"].map((a) => (
                          <td key={a} className="mono tabular">
                            {percent(p.legitimate_action_rates[a])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="lab-help" style={{ marginTop: "8px" }}>
                Action rates refer to legitimate sessions. Matrix costs assume
                the brief&apos;s residual losses after step-up or hold.
              </p>
            </div>
          </>
        )}

        {detail.latency && (
          <details className="lab-disclosure" open>
            <summary>
              Handler latency ·{" "}
              {detail.latency.overall.calls.toLocaleString()} measured calls
            </summary>
            <p className="lab-help" style={{ marginTop: "8px" }}>
              {detail.latency.hardware.cpu ??
                detail.latency.hardware.architecture}{" "}
              · excludes network · keys/models cached · features recomputed per
              request
            </p>
            <div className="wb-table-wrap" style={{ marginTop: "10px" }}>
              <table className="wb-table">
                <thead>
                  <tr>
                    <th>Workload</th>
                    <th>Calls</th>
                    <th>p50</th>
                    <th>p95</th>
                    <th>100 ms threshold</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    ["overall", detail.latency.overall],
                    ...Object.entries(detail.latency.by_workload),
                  ].map(([key, value]) => {
                    const v = value as {
                      calls: number;
                      p50_ms: number;
                      p95_ms: number;
                    };
                    return (
                      <tr key={key as string}>
                        <td>{label(key as string)}</td>
                        <td className="mono tabular">{v.calls}</td>
                        <td className="mono tabular">
                          {decimal(v.p50_ms, 2)} ms
                        </td>
                        <td className="mono tabular">
                          {decimal(v.p95_ms, 2)} ms
                        </td>
                        <td>
                          <StatusBadge
                            tone={v.p95_ms < 100 ? "good" : "bad"}
                          >
                            {v.p95_ms < 100 ? "met" : "unmet"}
                          </StatusBadge>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </details>
        )}

        <details className="lab-disclosure">
          <summary>Model selection &amp; grouped confidence intervals</summary>
          <pre className="lab-json">
            {JSON.stringify(
              {
                selection: detail.selection,
                bootstrap: detail.metrics.bootstrap,
              },
              null,
              2,
            )}
          </pre>
        </details>

        <details className="lab-disclosure">
          <summary>Full evaluation plots</summary>
          <img
            className="lab-eval-img"
            src={labClient.runFileUrl(name, "evaluation.png")}
            alt="Frozen-test actor confusion matrix, ROC, precision-recall, and reliability plots"
          />
        </details>

        <div
          style={{
            display: "flex",
            alignItems: "flex-end",
            justifyContent: "space-between",
            gap: "16px",
            flexWrap: "wrap",
            paddingTop: "10px",
            borderTop: "1px solid var(--border-subtle)",
          }}
        >
          <div>
            <h3 style={{ fontSize: "15px", fontWeight: 600 }}>
              Decision-level inspection
            </h3>
            <p className="lab-help">
              Disagreements mean actor errors or risk predictions at 0.5 that
              disagree with the outcome label.
            </p>
          </div>
          <div style={{ display: "flex", gap: "16px", alignItems: "center", flexWrap: "wrap" }}>
            <div style={{ minWidth: "170px" }}>
              <Field title="Prediction source">
                <select
                  value={source}
                  onChange={(e) => {
                    setSource(e.target.value);
                    setOffset(0);
                  }}
                >
                  <option value="">All sources</option>
                  {[
                    "simulated_trace",
                    "observed_script",
                    "observed_llm",
                    "consented_human",
                  ].map((s) => (
                    <option key={s} value={s}>
                      {label(s)}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
            <label className="lab-checkbox" style={{ paddingTop: "18px" }}>
              <input
                type="checkbox"
                checked={errors}
                onChange={(e) => {
                  setErrors(e.target.checked);
                  setOffset(0);
                }}
              />
              Diagnostic disagreements
            </label>
          </div>
        </div>

        <div className="wb-table-wrap">
          <table className="wb-table">
            <thead>
              <tr>
                <th>Sample / source</th>
                <th>Actual → predicted actor</th>
                <th>Actual outcome</th>
                <th>Risk</th>
                <th>Action</th>
                <th>Amount</th>
              </tr>
            </thead>
            <tbody>
              {predictions.rows.map((p) => (
                <tr key={p.sample_id}>
                  <td>
                    <span className="mono">{p.sample_id}</span>
                    <div className="al-eyebrow" style={{ textTransform: "none" }}>
                      {label(p.provenance)}
                    </div>
                  </td>
                  <td>
                    {label(p.actor_true)} → {label(p.actor_predicted)}
                  </td>
                  <td>{p.fraud_true ? "compromised" : "legitimate"}</td>
                  <td className="mono tabular">{percent(p.risk_probability)}</td>
                  <td>
                    <StatusBadge tone="neutral">
                      {label(p.actions.combined)}
                    </StatusBadge>
                  </td>
                  <td className="mono tabular">
                    {rupees(p.amount_minor / 100)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="lab-pagination">
          <span>
            {predictions.total ? offset + 1 : 0}–
            {Math.min(offset + 25, predictions.total)} of {predictions.total}
          </span>
          <div className="lab-pagination-btns">
            <button
              type="button"
              className="al-btn al-btn-secondary al-btn-sm"
              disabled={offset === 0}
              onClick={() => setOffset((n) => Math.max(0, n - 25))}
            >
              ← Previous
            </button>
            <button
              type="button"
              className="al-btn al-btn-secondary al-btn-sm"
              disabled={offset + 25 >= predictions.total}
              onClick={() => setOffset((n) => n + 25)}
            >
              Next →
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
