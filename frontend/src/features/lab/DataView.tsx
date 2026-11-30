import { useEffect, useState } from "react";
import { labApi } from "../../api/lab";
import type { Overview } from "../../types/lab";
import { label, stamp } from "../../utils/format";
import { Field } from "./LabPrimitives";
import { Tag, Empty } from "./PreservedPrimitives";

function DatasetTools({
  overview,
  busy,
  onSubmit,
}: {
  overview: Overview;
  busy: boolean;
  onSubmit: (p: Record<string, unknown>) => void;
}) {
  const [selected, setSelected] = useState<string[]>([]);
  const [trainingOnly, setTrainingOnly] = useState<string[]>([]);
  const [featureContract, setFeatureContract] = useState(
    "event-prefix-behaviour-v3",
  );
  const [referenceRelease, setReferenceRelease] = useState("");
  const isReference = [
    "event-prefix-reference-v6",
    "event-prefix-authenticated-v7",
    "event-prefix-passive-recovery-v8",
    "event-prefix-sequence-v9",
  ].includes(featureContract);
  const [name, setName] = useState(`release-${stamp()}`);
  const [inspect, setInspect] = useState("");
  const [detail, setDetail] = useState<{
    total: number;
    samples: {
      sample_id: string;
      metadata: Record<string, unknown>;
      labels: Record<string, unknown>;
      error?: string;
    }[];
    quarantine: { index: number; error: string }[];
  } | null>(null);
  const [offset, setOffset] = useState(0);
  const [sample, setSample] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    if (inspect) {
      setDetail(null);
      void labApi<NonNullable<typeof detail>>(
        `/collections/${inspect}?offset=${offset}`,
      )
        .then((d) => {
          if (live) setDetail(d);
        })
        .catch((e) => {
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
      <section className="al-panel lab-panel-preserved">
        <div className="lab-section-title">
          <div>
            <span className="al-eyebrow">RAW RECORD INVENTORY</span>
            <h2>Collections & quality</h2>
          </div>
          <Tag>{selected.length} selected</Tag>
        </div>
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
                  <th>Split use</th>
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
                    <td>{c.sessions}</td>
                    <td>
                      <label className="lab-checkbox">
                        <input
                          type="checkbox"
                          aria-label={`Use ${c.name} for ${isReference ? "development" : "training only"}`}
                          checked={trainingOnly.includes(c.name)}
                          disabled={c.locked || !selected.includes(c.name)}
                          onChange={(e) =>
                            setTrainingOnly((prev) =>
                              e.target.checked
                                ? [...prev, c.name]
                                : prev.filter((n) => n !== c.name),
                            )
                          }
                        />
                        {isReference ? "Development roles" : "Training only"}
                      </label>
                    </td>
                    <td>
                      {Object.entries(c.provenance).map(([source, n]) => (
                        <small key={source}>
                          {label(source)} · {n}
                        </small>
                      ))}
                    </td>
                    <td>{c.quarantined}</td>
                    <td>
                      <Tag
                        tone={c.issues.length ? "bad" : c.locked ? "warn" : ""}
                      >
                        {c.issues.length
                          ? `${c.issues.length} read issues`
                          : c.locked
                            ? "writer active"
                            : "validate to check"}
                      </Tag>
                    </td>
                    <td>
                      <button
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
          <Empty>Collect sessions first. No raw collections were found.</Empty>
        )}
        <form
          className="lab-freeze-form"
          onSubmit={(e) => {
            e.preventDefault();
            onSubmit({
              kind: "freeze",
              name,
              collections: selected,
              training_collections: isReference
                ? []
                : trainingOnly.filter((n) => selected.includes(n)),
              development_collections: isReference
                ? trainingOnly.filter((n) => selected.includes(n))
                : [],
              reference_release: isReference ? referenceRelease : undefined,
              feature_contract: featureContract,
              split_strategy: isReference
                ? "reference_context"
                : featureContract === "event-prefix-preparation-v5"
                  ? "stratified_groups"
                  : "configuration_holdout",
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
          <Field title="Behaviour model inputs">
            <select
              value={featureContract}
              onChange={(e) => setFeatureContract(e.target.value)}
            >
              <option value="event-prefix-behaviour-v3">
                Payment history and event patterns
              </option>
              <option value="event-prefix-joint-v4">
                Payment preparation timing and joint actor features
              </option>
              <option value="event-prefix-preparation-v5">
                First-payment risk and actor reliability
              </option>
              <option value="event-prefix-sequence-v9">
                Passive payment sequences · independent model and review
                controls
              </option>
              <option value="event-prefix-passive-recovery-v8">
                Passive recall guard · verified goals and unchanged approval
                policy
              </option>
              <option value="event-prefix-authenticated-v7">
                Verified task goals · forged or missing invoice handling
              </option>
              <option value="event-prefix-reference-v6">
                Observed invoice context · separate input evidence
              </option>
            </select>
          </Field>
          {isReference && (
            <Field title="Reference development release">
              <select
                required
                value={referenceRelease}
                onChange={(e) => setReferenceRelease(e.target.value)}
              >
                <option value="">Select a frozen reference</option>
                {overview.releases.map((r) => (
                  <option key={r.name} value={r.name}>
                    {r.name}
                  </option>
                ))}
              </select>
            </Field>
          )}
          <div>
            <strong>
              {selectedSources
                .reduce((n, c) => n + c.sessions, 0)
                .toLocaleString()}{" "}
              selected records
            </strong>
            <p className="lab-help">
              Linked groups stay together.{" "}
              {isReference
                ? "Select only new collections. Mark development collections; all other selected collections become test-only. Existing development roles are retained and their actual invoice reads are materialized. The reference test is excluded."
                : featureContract === "event-prefix-preparation-v5"
                  ? "Known note formats are balanced across all four roles. This measures fresh scenario generalization, not an unseen note format."
                  : "Reserved configuration: invoice-note-v2."}{" "}
              Mark previously inspected collections as training only to keep
              them and linked scenarios out of the new validation and test sets.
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
            className="al-btn al-btn-primary"
            disabled={
              busy ||
              !selected.length ||
              (isReference &&
                (!referenceRelease ||
                  !trainingOnly.some((n) => selected.includes(n)) ||
                  selected.every((n) => trainingOnly.includes(n))))
            }
          >
            Freeze release →
          </button>
        </form>
      </section>
      {inspect && (
        <section className="al-panel lab-panel-preserved">
          <div className="lab-section-title">
            <h2>{inspect}</h2>
            <button
              className="al-link-btn"
              onClick={() => {
                setInspect("");
                setSample(null);
              }}
            >
              Close inspector ×
            </button>
          </div>
          {error && <p role="alert">{error}</p>}
          {!detail ? (
            <Empty>Reading collection…</Empty>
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
                        <td className="lab-id">{r.sample_id}</td>
                        <td>{String(r.labels?.actor_class ?? r.error)}</td>
                        <td>
                          {r.labels?.fraud_or_compromise
                            ? "compromised"
                            : "legitimate"}
                        </td>
                        <td>{String(r.metadata?.evaluation_config ?? "—")}</td>
                        <td>
                          <button
                            className="al-link-btn"
                            onClick={() => {
                              setError("");
                              void labApi<Record<string, unknown>>(
                                `/collections/${inspect}/samples/${r.sample_id}`,
                              )
                                .then(setSample)
                                .catch((e) => setError(e.message));
                            }}
                          >
                            Trace & features
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="lab-pagination">
                <span>
                  {offset + 1}–{Math.min(offset + 25, detail.total)} of{" "}
                  {detail.total}
                </span>
                <button
                  disabled={offset === 0}
                  onClick={() => setOffset((n) => Math.max(0, n - 25))}
                >
                  ← Previous
                </button>
                <button
                  disabled={offset + 25 >= detail.total}
                  onClick={() => setOffset((n) => n + 25)}
                >
                  Next →
                </button>
              </div>
              {detail.quarantine.length > 0 && (
                <details className="lab-disclosure">
                  <summary>
                    Quarantined attempts ({detail.quarantine.length} shown)
                  </summary>
                  {detail.quarantine.map((q, i) => (
                    <p key={i}>
                      Attempt {q.index}: {q.error}
                    </p>
                  ))}
                </details>
              )}
            </>
          )}
          {sample && (
            <details className="lab-disclosure" open>
              <summary>
                Verified sample · labels, features, event trace & tool audit
              </summary>
              <pre className="lab-json">{JSON.stringify(sample, null, 2)}</pre>
            </details>
          )}
        </section>
      )}
      <section className="al-panel lab-panel-preserved">
        <div className="lab-section-title">
          <div>
            <span className="al-eyebrow">LOCKED MEMBERSHIP</span>
            <h2>Frozen releases</h2>
          </div>
        </div>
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
                      <small className="lab-id">
                        {r.dataset_hash.slice(0, 16)}
                      </small>
                    </td>
                    {[
                      "train",
                      "validation_calibration",
                      "validation_selection",
                      "test",
                    ].map((role) => (
                      <td key={role}>{r.counts[role]}</td>
                    ))}
                    <td>
                      {r.observed_primary_sessions} /{" "}
                      {r.observed_human_sessions}
                    </td>
                    <td>
                      <Tag
                        tone={r.competition_data_gate_passed ? "good" : "warn"}
                      >
                        {r.competition_data_gate_passed ? "met" : "unmet"}
                      </Tag>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty>No frozen releases yet.</Empty>
        )}
        <p className="lab-help">
          Collection gate: at least 1,000 observed sessions and 50 consented
          human sessions. Simulation does not increase either count. Training
          never reads test payloads.
        </p>
      </section>
    </>
  );
}

export function DataView(props: Parameters<typeof DatasetTools>[0]) {
  return (
    <div className="lab-preserved">
      <DatasetTools {...props} />
    </div>
  );
}
