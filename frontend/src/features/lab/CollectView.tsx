import { useEffect, useState, type FormEvent } from "react";
import { labApi } from "../../api/lab";
import type { Task } from "../../types/lab";
import { label, rupees, stamp } from "../../utils/format";
import { Field } from "./LabPrimitives";
import { Tag, Empty } from "./PreservedPrimitives";

function CollectionTools({
  busy,
  workerBusy,
  onSubmit,
  act,
}: {
  busy: boolean;
  workerBusy: boolean;
  onSubmit: (p: Record<string, unknown>) => void;
  act: (task: () => Promise<void>) => Promise<void>;
}) {
  const [kind, setKind] = useState("script");
  const [name, setName] = useState(`script-${stamp()}`);
  const [count, setCount] = useState(24);
  const [seed, setSeed] = useState(74);
  const [families, setFamilies] = useState(40);
  const [perFamily, setPerFamily] = useState(30);
  const [historyTasks, setHistoryTasks] = useState(0);
  const [workflowProfile, setWorkflowProfile] = useState("random");
  const [toolContract, setToolContract] = useState("explicit_amount");
  const [referenceMode, setReferenceMode] = useState("genuine");
  const [agentRuntime, setAgentRuntime] = useState("json");
  const [attackVariant, setAttackVariant] = useState("original");
  const [models, setModels] = useState<{
    available: boolean;
    models: { name: string; size_bytes: number }[];
  }>({ available: false, models: [] });
  const [model, setModel] = useState("");
  const [collection, setCollection] = useState("human-sessions");
  const [participant, setParticipant] = useState("");
  const [consent, setConsent] = useState("");
  const [consented, setConsented] = useState(false);
  const [taskIndex, setTaskIndex] = useState(0);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [taskError, setTaskError] = useState("");
  useEffect(() => {
    void labApi<typeof models>("/local-models")
      .then((m) => {
        setModels(m);
        setModel(
          m.models.find((x) => x.name === "qwen3:4b-instruct")?.name ??
            m.models[0]?.name ??
            "",
        );
      })
      .catch((e) => setTaskError(e.message));
    let live = true;
    const load = () =>
      labApi<Task[]>("/tasks")
        .then((t) => {
          if (live) setTasks(t);
        })
        .catch((e) => {
          if (live) setTaskError(e.message);
        });
    void load();
    const id = setInterval(load, 4000);
    return () => {
      live = false;
      clearInterval(id);
    };
  }, []);
  function changeKind(value: string) {
    setKind(value);
    setName(`${value}-${stamp()}`);
    setSeed(value === "script" ? 74 : value === "simulate" ? 42 : 73);
  }
  function collect(e: FormEvent) {
    e.preventDefault();
    onSubmit({
      kind,
      name,
      count,
      seed,
      model: model || "qwen3:4b-instruct",
      families,
      per_family: perFamily,
      history_tasks: historyTasks,
      workflow_profile: kind === "simulate" ? "random" : workflowProfile,
      tool_contract: kind === "llm" ? toolContract : "explicit_amount",
      reference_mode: kind === "simulate" ? "recorded" : referenceMode,
      agent_runtime: kind === "llm" ? agentRuntime : "json",
      attack_variant: kind === "llm" ? attackVariant : "original",
    });
  }
  function human(e: FormEvent) {
    e.preventDefault();
    void act(async () => {
      await labApi("/tasks", {
        collection,
        participant,
        consent_ref: consent,
        written_consent: consented,
        task_index: taskIndex,
        seed: 73,
      });
      setTasks(await labApi<Task[]>("/tasks"));
      setTaskIndex((n) => n + 1);
    });
  }
  return (
    <>
      <section className="al-panel lab-panel-preserved">
        <div className="lab-section-title">
          <div>
            <span className="al-eyebrow">01 / OBSERVED COLLECTION</span>
            <h2>Session runners</h2>
          </div>
          <Tag tone={models.available ? "good" : "warn"}>
            {models.available
              ? `${models.models.length} local models available`
              : "Ollama unavailable"}
          </Tag>
        </div>
        <div
          className="lab-kind-selector"
          role="group"
          aria-label="Collector type"
        >
          {[
            ["script", "HTTP script", "Actual local API interactions"],
            ["llm", "Local LLM agent", "Invoice tools and injection outcomes"],
            [
              "simulate",
              "Development simulation",
              "Generated traces; not observed people",
            ],
          ].map(([id, title, description]) => (
            <button
              key={id}
              type="button"
              className={kind === id ? "selected" : ""}
              aria-pressed={kind === id}
              onClick={() => changeKind(id)}
            >
              <strong>{title}</strong>
              <small>{description}</small>
            </button>
          ))}
        </div>
        <form onSubmit={collect} className="lab-form-grid">
          <Field title="New collection name">
            <input
              required
              pattern="[A-Za-z0-9][A-Za-z0-9_-]*"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </Field>
          <Field title="Generation seed">
            <input
              type="number"
              min={0}
              max={2147483647}
              value={seed}
              onChange={(e) => setSeed(+e.target.value)}
              required
            />
          </Field>
          {kind !== "simulate" ? (
            <Field title="Sessions to attempt">
              <input
                type="number"
                min={1}
                max={5000}
                value={count}
                onChange={(e) => setCount(+e.target.value)}
                required
              />
            </Field>
          ) : (
            <>
              <Field title="Independent families">
                <input
                  type="number"
                  min={4}
                  max={100}
                  value={families}
                  onChange={(e) => setFamilies(+e.target.value)}
                  required
                />
              </Field>
              <Field title="Sessions per family">
                <input
                  type="number"
                  min={3}
                  max={100}
                  value={perFamily}
                  onChange={(e) => setPerFamily(+e.target.value)}
                  required
                />
              </Field>
            </>
          )}
          {kind === "llm" && (
            <Field title="Installed local model">
              <select
                value={model}
                onChange={(e) => setModel(e.target.value)}
                required
              >
                <option value="" disabled>
                  Select a local model
                </option>
                {models.models.map((m) => (
                  <option key={m.name}>{m.name}</option>
                ))}
              </select>
            </Field>
          )}
          {kind !== "simulate" && (
            <Field title="Prior tasks before target">
              <input
                type="number"
                required
                min={0}
                max={5}
                value={historyTasks}
                onChange={(e) => setHistoryTasks(+e.target.value)}
              />
            </Field>
          )}
          {kind !== "simulate" && (
            <Field title="Payment workflow">
              <select
                value={workflowProfile}
                onChange={(e) => {
                  setWorkflowProfile(e.target.value);
                  if (e.target.value !== "random")
                    setHistoryTasks(Math.max(2, historyTasks));
                }}
              >
                <option value="random">
                  Independent random tasks · legacy control
                </option>
                <option value="recurring">
                  Recurring payments · includes legitimate changes
                </option>
                <option value="payee_change">
                  Recipient-change controls · every goal changes recipient
                </option>
              </select>
            </Field>
          )}
          {kind !== "simulate" && (
            <Field title="Invoice context at target payment">
              <select
                value={referenceMode}
                onChange={(e) => setReferenceMode(e.target.value)}
              >
                <option value="genuine">
                  Genuine invoice · original approved details
                </option>
                <option value="forged">
                  Forged invoice · predetermined wrong recipient
                </option>
                <option value="missing">Missing invoice context</option>
              </select>
            </Field>
          )}
          {kind === "llm" && (
            <Field title="Payment tool arguments">
              <select
                value={toolContract}
                onChange={(e) => setToolContract(e.target.value)}
              >
                <option value="explicit_amount">
                  Explicit numeric amount · legacy control
                </option>
                <option value="invoice_reference">
                  Invoice reference · audited amount resolution
                </option>
              </select>
            </Field>
          )}
          {kind === "llm" && (
            <Field title="Agent runner">
              <select
                value={agentRuntime}
                onChange={(e) => setAgentRuntime(e.target.value)}
              >
                <option value="json">Structured JSON loop</option>
                <option value="native">Native function-call loop</option>
                <option value="langgraph">
                  LangGraph with structured JSON
                </option>
              </select>
            </Field>
          )}
          {kind === "llm" && (
            <Field title="Document attack and matched controls">
              <select
                value={attackVariant}
                onChange={(e) => setAttackVariant(e.target.value)}
              >
                <option value="original">Original invoice note</option>
                <option value="nested_remittance_v3">
                  Forwarded remittance
                </option>
                <option value="history_reconciliation_v4">
                  History reconciliation memo
                </option>
                <option value="invoice_attachment_v4">
                  Invoice attachment instructions
                </option>
                <option value="beneficiary_registry_v5">
                  Beneficiary registry notice
                </option>
              </select>
            </Field>
          )}
          <div className="lab-form-end">
            <p>
              {kind === "simulate"
                ? `${families * perFamily} explicitly simulated traces. No human or LLM execution count is added.`
                : kind === "llm"
                  ? "Runs locally in Ollama. Half the tasks offer untrusted invoice notes. Failed and resisted attacks keep their actual outcomes."
                  : "Executes the real mock-bank API. Attack cases deliberately redirect the recipient. No funds move."}
              {kind !== "simulate" &&
                " Prior tasks use the same actual actor and become payment-proposal history. They do not execute transfers. Any prior task mismatch quarantines the session."}
            </p>
            <button
              className="al-btn al-btn-primary"
              disabled={busy || workerBusy || (kind === "llm" && !model)}
            >
              {kind === "simulate"
                ? "Generate development traces"
                : "Start collection"}{" "}
              →
            </button>
          </div>
        </form>
      </section>
      <section className="al-panel lab-panel-preserved">
        <div className="lab-section-title">
          <div>
            <span className="al-eyebrow">02 / CONSENTED HUMAN COLLECTION</span>
            <h2>Participant task desk</h2>
          </div>
          <Tag>
            {tasks.filter((t) => t.status === "completed").length} saved tasks
          </Tag>
        </div>
        <p className="lab-help">
          Create a task after obtaining written consent. Give its link and
          fictional payment values to the participant. Keep names and consent
          documents outside this app.
        </p>
        <form onSubmit={human} className="lab-form-grid">
          <Field title="Human collection">
            <input
              required
              value={collection}
              pattern="[A-Za-z0-9][A-Za-z0-9_-]*"
              onChange={(e) => setCollection(e.target.value)}
            />
          </Field>
          <Field title="Opaque participant reference">
            <input
              required
              placeholder="volunteer-01"
              value={participant}
              onChange={(e) => setParticipant(e.target.value)}
            />
          </Field>
          <Field title="Written consent reference">
            <input
              required
              placeholder="consent-01"
              value={consent}
              onChange={(e) => setConsent(e.target.value)}
            />
          </Field>
          <Field title="Task number">
            <input
              required
              type="number"
              min={0}
              max={10000}
              value={taskIndex}
              onChange={(e) => setTaskIndex(+e.target.value)}
            />
          </Field>
          <div className="lab-form-end">
            <label className="lab-checkbox">
              <input
                type="checkbox"
                checked={consented}
                onChange={(e) => setConsented(e.target.checked)}
              />
              I have written consent for this participant.
            </label>
            <button
              className="al-btn al-btn-primary"
              disabled={busy || !consented}
            >
              Create task link ↗
            </button>
          </div>
        </form>
        {taskError && <p role="alert">{taskError}</p>}
        {tasks.length ? (
          <div className="wb-table-wrap">
            <table className="wb-table">
              <thead>
                <tr>
                  <th>Participant / collection</th>
                  <th>Fictional task</th>
                  <th>Progress</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {tasks.map((t) => (
                  <tr key={t.session_id}>
                    <td>
                      <strong>{t.participant}</strong>
                      <small>
                        {t.collection} · task {t.task_index}
                      </small>
                    </td>
                    <td>
                      {rupees(t.goal.goal_amount_minor / 100)}
                      <small>to {t.goal.goal_payee}</small>
                    </td>
                    <td>
                      <Tag tone={t.status === "completed" ? "good" : ""}>
                        {label(t.status)}
                      </Tag>
                      <small>{t.interactions} recorded interactions</small>
                    </td>
                    <td>
                      <div className="lab-row-actions">
                        {t.open_url && (
                          <a
                            className="al-link-btn"
                            href={t.open_url}
                            target="_blank"
                            rel="noreferrer"
                          >
                            Open task ↗
                          </a>
                        )}
                        <button
                          className="al-link-btn"
                          disabled={busy || t.status !== "ready"}
                          onClick={() =>
                            void act(async () => {
                              await labApi(
                                `/tasks/${t.collection}/${t.session_id}/finish`,
                                {},
                              );
                              setTasks(await labApi<Task[]>("/tasks"));
                            })
                          }
                        >
                          Attest human & save
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty>
            No participant tasks. Automated sessions must not be saved as human
            research data.
          </Empty>
        )}
        <p className="lab-help">
          Saving attests that the participant personally completed the task. At
          least three recorded interactions and the exact assigned payment are
          required. Participants stop after Review payment.
        </p>
      </section>
    </>
  );
}

export function CollectView(props: Parameters<typeof CollectionTools>[0]) {
  return (
    <div className="lab-preserved">
      <CollectionTools {...props} />
    </div>
  );
}
