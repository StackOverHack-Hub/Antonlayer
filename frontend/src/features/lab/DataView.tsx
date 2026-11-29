import { useEffect, useState } from "react";
import { labClient } from "../../api/lab";
import { EmptyState } from "../../components/shared/EmptyState";
import { StatusBadge } from "../../components/shared/StatusBadge";
import type { CollectionDetail, Overview } from "../../types/lab";
import { label, stamp } from "../../utils/format";
import { Field } from "./LabPrimitives";

export function DataView({
  overview,
  busy,
  onSubmit,
}: {
  overview: Overview;
  busy: boolean;
  onSubmit: (p: Record<string, unknown>) => void;
}) {
  const [selected, setSelected] = useState<string[]>([]);
  const [name, setName] = useState(`release-${stamp()}`);
  const [inspect, setInspect] = useState("");
  const [detail, setDetail] = useState<CollectionDetail | null>(null);
  const [offset, setOffset] = useState(0);
  const [sample, setSample] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    if (inspect) {
      setDetail(null);
      void labClient
        .getCollection(inspect, offset)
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
  }, [inspect, offset]);

  const selectedSources = overview.collections.filter((c) =>
    selected.includes(c.name),
  );

  return (
    <>
      <section className="al-panel">
        <div className="al-panel-header">
          <div>
            <span className="al-eyebrow">Raw record inventory</span>
            <h2>Collections &amp; quality</h2>
          </div>
          <StatusBadge tone="neutral">{selected.length} selected</StatusBadge>
        </div>

        <div className="lab-panel-body">
          <p className="lab-help">
            Inventory counts are descriptive. Validate checksums and provenance
            before freezing. Quarantined attempts are kept outside primary model
            labels.
          </p>

          {overview.collections.length ? (
            <div className="wb-table-wrap">
              <table className="wb-table">
                <thead>
                  <tr>
                    <th>Select / collection</th>
                    <th>Sessions</th>
                    <th>Provenance</th>
                    <th>Quarantine</th>
                    <th>Quality</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {overview.collections.map((c) => (
                    <tr key={c.name}>
                      <td>
                        <label className="lab-checkbox">
                          <input
                            type="checkbox"
                            checked={selected.includes(c.name)}
                            disabled={c.locked}
                            onChange={(e) =>
                              setSelected((prev) =>
                                e.target.checked
                                  ? [...prev, c.name]
                                  : prev.filter((n) => n !== c.name),
                              )
                            }
                          />
                          <strong>{c.name}</strong>
                        </label>
                      </td>
                      <td className="mono tabular">{c.sessions}</td>
                      <td>
                        {Object.entries(c.provenance).map(([source, n]) => (
                          <div key={source} className="al-eyebrow" style={{ textTransform: "none" }}>
                            {label(source)} · {n}
                          </div>
                        ))}
                      </td>
                      <td className="mono tabular">{c.quarantined}</td>
                      <td>
                        <StatusBadge
                          tone={
                            c.issues.length
                              ? "bad"
                              : c.locked
                                ? "warn"
                                : "neutral"
                          }
                        >
                          {c.issues.length
                            ? `${c.issues.length} read issues`
                            : c.locked
                              ? "writer active"
                              : "validate to check"}
                        </StatusBadge>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="al-link-btn"
                          onClick={() => {
                            setInspect(c.name);
                            setOffset(0);
                            setSample(null);
                          }}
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
              illustration="data"
              title="No raw collections found"
              description="Collect sessions first to inspect provenance and freeze immutable splits."
            />
          )}

          <form
            className="lab-freeze-bar"
            onSubmit={(e) => {
              e.preventDefault();
              onSubmit({
                kind: "freeze",
                name,
                collections: selected,
                seed: 42,
              });
            }}
          >
            <Field title="New immutable release name">
              <input
                required
                pattern="[A-Za-z0-9][A-Za-z0-9_-]*"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </Field>
            <div>
              <strong style={{ fontSize: "13px" }}>
                {selectedSources
                  .reduce((n, c) => n + c.sessions, 0)
                  .toLocaleString()}{" "}
                selected records
              </strong>
              <p className="lab-help">
                Linked groups stay together. Reserved configuration:
                invoice-note-v2.
              </p>
            </div>
            <button
              type="button"
              className="al-btn al-btn-secondary"
              disabled={busy || !selected.length}
              onClick={() =>
                onSubmit({
                  kind: "validate",
                  name: `validation-${stamp()}`,
                  collections: selected,
                })
              }
            >
              Validate selected
            </button>
            <button
              type="submit"
              className="al-btn al-btn-primary"
              disabled={busy || !selected.length}
            >
              Freeze release →
            </button>
          </form>
        </div>
      </section>

      {inspect && (
        <section className="al-panel">
          <div className="al-panel-header">
            <h2>{inspect}</h2>
            <button
              type="button"
              className="al-link-btn"
              onClick={() => {
                setInspect("");
                setSample(null);
              }}
            >
              Close inspector ×
            </button>
          </div>
          <div className="lab-panel-body">
            {error && (
              <div className="wb-error" role="alert">
                <span>{error}</span>
              </div>
            )}
            {!detail ? (
              <div className="al-empty">
                <p>Reading collection…</p>
              </div>
            ) : (
              <>
                <div className="wb-table-wrap">
                  <table className="wb-table">
                    <thead>
                      <tr>
                        <th>Sample</th>
                        <th>Actor label</th>
                        <th>Outcome label</th>
                        <th>Configuration</th>
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {detail.samples.map((r) => (
                        <tr key={r.sample_id}>
                          <td className="mono">{r.sample_id}</td>
                          <td>{String(r.labels?.actor_class ?? r.error)}</td>
                          <td>
                            {r.labels?.fraud_or_compromise
                              ? "compromised"
                              : "legitimate"}
                          </td>
                          <td>
                            {String(r.metadata?.evaluation_config ?? "—")}
                          </td>
                          <td>
                            <button
                              type="button"
                              className="al-link-btn"
                              onClick={() => {
                                setError("");
                                void labClient
                                  .getSample(inspect, r.sample_id)
                                  .then(setSample)
                                  .catch((e: Error) => setError(e.message));
                              }}
                            >
                              Trace &amp; features
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="lab-pagination">
                  <span>
                    {detail.total ? offset + 1 : 0}–
                    {Math.min(offset + 25, detail.total)} of {detail.total}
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
                      disabled={offset + 25 >= detail.total}
                      onClick={() => setOffset((n) => n + 25)}
                    >
                      Next →
                    </button>
                  </div>
                </div>

                {detail.quarantine.length > 0 && (
                  <details className="lab-disclosure">
                    <summary>
                      Quarantined attempts ({detail.quarantine.length} shown)
                    </summary>
                    <div style={{ marginTop: "8px" }}>
                      {detail.quarantine.map((q, i) => (
                        <p key={i} className="lab-help">
                          Attempt {q.index}: {q.error}
                        </p>
                      ))}
                    </div>
                  </details>
                )}
              </>
            )}

            {sample && (
              <details className="lab-disclosure" open>
                <summary>
                  Verified sample · labels, features, event trace &amp; tool
                  audit
                </summary>
                <pre className="lab-json">
                  {JSON.stringify(sample, null, 2)}
                </pre>
              </details>
            )}
          </div>
        </section>
      )}

      <section className="al-panel">
        <div className="al-panel-header">
          <div>
            <span className="al-eyebrow">Locked membership</span>
            <h2>Frozen releases</h2>
          </div>
        </div>
        <div className="lab-panel-body">
          {overview.releases.length ? (
            <div className="wb-table-wrap">
              <table className="wb-table">
                <thead>
                  <tr>
                    <th>Release</th>
                    <th>Train</th>
                    <th>Calibrate</th>
                    <th>Select</th>
                    <th>Test</th>
                    <th>Observed / human</th>
                    <th>Collection gate</th>
                  </tr>
                </thead>
                <tbody>
                  {overview.releases.map((r) => (
                    <tr key={r.name}>
                      <td>
                        <strong>{r.name}</strong>
                        <div className="al-eyebrow">
                          {r.dataset_hash.slice(0, 16)}
                        </div>
                      </td>
                      {[
                        "train",
                        "validation_calibration",
                        "validation_selection",
                        "test",
                      ].map((role) => (
                        <td key={role} className="mono tabular">
                          {r.counts[role]}
                        </td>
                      ))}
                      <td className="mono tabular">
                        {r.observed_primary_sessions} /{" "}
                        {r.observed_human_sessions}
                      </td>
                      <td>
                        <StatusBadge
                          tone={
                            r.competition_data_gate_passed ? "good" : "warn"
                          }
                        >
                          {r.competition_data_gate_passed ? "met" : "unmet"}
                        </StatusBadge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState
              illustration="data"
              title="No frozen releases yet"
              description="Select one or more collections above and click Freeze release."
            />
          )}
          <p className="lab-help">
            Collection gate: at least 1,000 observed sessions and 50 consented
            human sessions. Simulation does not increase either count. Training
            never reads test payloads.
          </p>
        </div>
      </section>
    </>
  );
}
