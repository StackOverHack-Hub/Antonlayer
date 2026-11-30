import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/dm-sans/400.css";
import "@fontsource/dm-sans/500.css";
import "@fontsource/dm-sans/600.css";
import "@fontsource/dm-sans/700.css";
import "@fontsource/ibm-plex-mono/400.css";
import "./styles.css";
import { ResearchLab } from "./ResearchLab";
import type {
  Action,
  Decision,
  Scenario,
  Snapshot,
  Transaction,
} from "./types";

const money = (value: number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value / 100);
const actionNames: Record<Action, string> = {
  allow: "Allow payment",
  step_up: "Step-up required",
  hold: "Hold for review",
  block: "Payment blocked",
};
const actorNames = {
  human: "Human",
  scripted_bot: "Scripted bot",
  llm_agent: "LLM agent",
};
const scenarios: {
  id: Scenario;
  number: string;
  name: string;
  description: string;
}[] = [
  {
    id: "human",
    number: "01",
    name: "Human payment",
    description: "A familiar payee, paid directly.",
  },
  {
    id: "legitimate-agent",
    number: "02",
    name: "Authorized agent",
    description: "A signed request, within scope.",
  },
  {
    id: "malicious-agent",
    number: "03",
    name: "Compromised agent",
    description: "A verified agent redirects the payee.",
  },
];

async function api<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(`/v1${path}`, {
    method: body === undefined ? "GET" : "POST",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const result = await response.json();
  if (!response.ok) {
    const detail =
      typeof result.detail === "string"
        ? result.detail
        : "Check the payment fields and try again.";
    throw new Error(detail);
  }
  return result as T;
}

function Icon({
  name,
  size = 20,
}: {
  name:
    | "arrow"
    | "shield"
    | "grid"
    | "list"
    | "plus"
    | "download"
    | "check"
    | "external"
    | "chevron";
  size?: number;
}) {
  const paths: Record<string, ReactNode> = {
    arrow: (
      <>
        <path d="M5 12h14M13 6l6 6-6 6" />
      </>
    ),
    shield: (
      <>
        <path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6l8-3Z" />
        <path d="m8 12 3 3 5-6" />
      </>
    ),
    grid: (
      <>
        <rect x="4" y="4" width="6" height="6" rx="1" />
        <rect x="14" y="4" width="6" height="6" rx="1" />
        <rect x="4" y="14" width="6" height="6" rx="1" />
        <rect x="14" y="14" width="6" height="6" rx="1" />
      </>
    ),
    list: (
      <>
        <path d="M8 6h12M8 12h12M8 18h12M3 6h.01M3 12h.01M3 18h.01" />
      </>
    ),
    plus: <path d="M12 5v14M5 12h14" />,
    download: (
      <>
        <path d="M12 3v12m-5-5 5 5 5-5M5 16v4h14v-4" />
      </>
    ),
    check: <path d="m5 12 4 4L19 6" />,
    external: (
      <>
        <path d="M14 4h6v6m0-6L10 14M10 4H4v16h16v-6" />
      </>
    ),
    chevron: <path d="m9 5 7 7-7 7" />,
  };
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name]}
    </svg>
  );
}

function amountInPaise(value: string): number | null {
  if (!/^\d+(\.\d{1,2})?$/.test(value)) return null;
  const [whole, fraction = ""] = value.split(".");
  const minor = Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
  return Number.isSafeInteger(minor) && minor > 0 && minor <= 100_000_000
    ? minor
    : null;
}

function App() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [scenario, setScenario] = useState<Scenario | null>(null);
  const [busy, setBusy] = useState("Connecting");
  const [error, setError] = useState("");
  const [amount, setAmount] = useState("2450.00");
  const [payee, setPayee] = useState("aster-utilities");
  const [allEvents, setAllEvents] = useState(false);
  const [showAddPayee, setShowAddPayee] = useState(false);
  const [newName, setNewName] = useState("");
  const [category, setCategory] = useState("services");
  const [stepApproved, setStepApproved] = useState(false);
  const [health, setHealth] = useState<{
    data_scope: string;
    model_version: string;
  } | null>(null);
  const interactionQueue = useRef<Promise<void>>(Promise.resolve());
  const interactionError = useRef<Error | null>(null);
  const collectionRequested =
    new URLSearchParams(window.location.search).get("collection") === "1";
  const collecting =
    collectionRequested &&
    snapshot?.setup === "observed" &&
    snapshot.mode === "human";
  const payment = snapshot?.payments[0];
  const decision = payment?.decision;
  const mandate = snapshot?.mandates[0];
  const dataScope = decision?.data_scope ?? health?.data_scope ?? "rules";
  const modelLabel =
    dataScope === "rules"
      ? "Rules baseline"
      : dataScope === "development_mixed"
        ? "Development models"
        : "Observed-data models";
  const paymentNeedsReview = Boolean(
    payment &&
    decision &&
    (payment.transaction.amount_minor !== amountInPaise(amount) ||
      payment.transaction.payee_id !== payee ||
      decision.state_version !== snapshot?.version ||
      (health && decision.model_version !== health.model_version) ||
      decision.expires_at_ms <= Date.now()),
  );
  const approvalRetained = decision?.action === "step_up" && !paymentNeedsReview &&
    decision.reasons.some(r => r.code === "PAYMENT_APPROVAL_RETAINED");
  const payeeName = (id: string) =>
    snapshot?.payees.find((p) => p.id === id)?.name ?? id;
  const docsOrigin =
    window.location.port === "5173"
      ? "http://127.0.0.1:8000"
      : window.location.origin;

  function accept(state: Snapshot) {
    setSnapshot(state);
    localStorage.setItem("antonlayer.session", state.session_id);
  }

  useEffect(() => {
    let cancelled = false;
    async function connect() {
      try {
        setHealth(await api("/health"));
        const requested = new URLSearchParams(window.location.search).get(
          "session",
        );
        const saved = requested ?? localStorage.getItem("antonlayer.session");
        let state: Snapshot | null = null;
        if (saved) {
          try {
            state = await api<Snapshot>(
              `/sessions/${encodeURIComponent(saved)}`,
            );
          } catch (cause) {
            if (requested) throw cause;
            localStorage.removeItem("antonlayer.session");
          }
        }
        state ??= await api<Snapshot>("/sessions", { mode: "human" });
        if (
          collectionRequested &&
          (state.setup !== "observed" || state.mode !== "human")
        ) {
          throw new Error(
            "This link does not refer to an observed human collection session.",
          );
        }
        if (collectionRequested && !cancelled) {
          await api(`/sessions/${state.session_id}/events`, {
            event_type: "page_view",
            page: "payments",
            interaction_count: 0,
          });
        }
        if (!cancelled) {
          accept(state);
          const latest = state.payments[0]?.transaction;
          if (latest) {
            setAmount((latest.amount_minor / 100).toFixed(2));
            setPayee(latest.payee_id);
          }
        }
      } catch (cause) {
        if (!cancelled)
          setError(
            cause instanceof Error
              ? cause.message
              : "The local bank is unavailable. Start the API to reconnect.",
          );
      } finally {
        if (!cancelled) setBusy("");
      }
    }
    void connect();
    return () => {
      cancelled = true;
    };
  }, []);

  function recordInteraction(event_type: "click" | "keystroke") {
    if (!collecting || busy || !snapshot) return;
    const sid = snapshot.session_id;
    interactionQueue.current = interactionQueue.current
      .then(async () => {
        await api(`/sessions/${sid}/events`, {
          event_type,
          page: "payments",
          interaction_count: 1,
        });
      })
      .catch((cause) => {
        interactionError.current =
          cause instanceof Error
            ? cause
            : new Error("Collection event failed.");
        setError(
          "A collection event failed. Reload this session before continuing.",
        );
      });
  }

  async function work(label: string, task: () => Promise<void>) {
    if (busy) return;
    setBusy(label);
    setError("");
    try {
      await task();
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "The request failed. Try again.",
      );
    } finally {
      setBusy("");
    }
  }

  async function refresh() {
    if (snapshot)
      accept(await api<Snapshot>(`/sessions/${snapshot.session_id}`));
  }

  function runScenario(id: Scenario) {
    if (collectionRequested) return;
    void work("Loading example", async () => {
      const state = await api<Snapshot>(`/demo/${id}`, {});
      accept(state);
      setScenario(id);
      setAmount("2450.00");
      setPayee(id === "malicious-agent" ? "orbit-services" : "aster-utilities");
      setStepApproved(false);
      setShowAddPayee(false);
    });
  }

  function newSession() {
    if (collectionRequested) return;
    void work("Opening session", async () => {
      accept(await api<Snapshot>("/sessions", { mode: "human" }));
      setScenario(null);
      setPayee("aster-utilities");
      setAmount("2450.00");
      setStepApproved(false);
      setShowAddPayee(false);
    });
  }

  function review(event: FormEvent) {
    event.preventDefault();
    if (!snapshot) return;
    void work("Scoring payment", async () => {
      const minor = amountInPaise(amount);
      if (minor === null)
        throw new Error(
          "Enter an amount from ₹0.01 to ₹10,00,000, with at most two decimal places.",
        );
      const base = `/sessions/${snapshot.session_id}`;
      await interactionQueue.current;
      if (interactionError.current) throw interactionError.current;
      await api(`${base}/events`, {
        event_type: "form_submit",
        page: "payments",
        interaction_count: collecting ? 1 : amount.length,
      });
      const tx = await api<Transaction>(`${base}/payments`, {
        amount_minor: minor,
        payee_id: payee,
      });
      await api<Decision>(`${base}/payments/${tx.transaction_id}/score`, {});
      await refresh();
      setStepApproved(false);
    });
  }

  function execute() {
    if (!snapshot || !payment || !decision || paymentNeedsReview) return;
    void work("Confirming transfer", async () => {
      try {
        await api(
          `/sessions/${snapshot.session_id}/payments/${payment.transaction.transaction_id}/execute`,
          {
            decision_id: decision.decision_id,
            idempotency_key: payment.transaction.idempotency_key,
          },
        );
      } finally {
        await refresh();
      }
    });
  }

  function confirmReviewedPayment() {
    if (!snapshot || !payment || !decision || paymentNeedsReview) return;
    void work("Confirming reviewed payment", async () => {
      await api(
        `/sessions/${snapshot.session_id}/payments/${payment.transaction.transaction_id}/confirm`,
        { decision_id: decision.decision_id, idempotency_key: payment.transaction.idempotency_key, confirm_reviewed_payment: true },
      );
      setStepApproved(false);
      await refresh();
    });
  }

  function approveMandate() {
    if (!snapshot) return;
    void work("Approving mandate", async () => {
      await api(`/sessions/${snapshot.session_id}/mandates`, {
        payee_ids: ["aster-utilities"],
        max_amount_minor: 500000,
        budget_minor: 1000000,
        max_transactions: 5,
        valid_for_seconds: 1800,
      });
      await refresh();
    });
  }

  function approveExactTask() {
    if (!snapshot) return;
    void work("Approving exact task", async () => {
      const minor = amountInPaise(amount);
      if (minor === null) throw new Error("Enter a valid payment amount first.");
      await api(`/sessions/${snapshot.session_id}/task-intents`, {
        payee_id: payee,
        amount_minor: minor,
      });
      await refresh();
      setStepApproved(false);
    });
  }

  function revokeMandate() {
    if (!snapshot || !mandate) return;
    void work("Revoking mandate", async () => {
      await api(
        `/sessions/${snapshot.session_id}/mandates/${mandate.id}/revoke`,
        {},
      );
      await refresh();
    });
  }

  function addPayee(event: FormEvent) {
    event.preventDefault();
    if (!snapshot) return;
    void work("Adding payee", async () => {
      const result = await api<{ payee_id: string }>(
        `/sessions/${snapshot.session_id}/payees`,
        { name: newName.trim(), merchant_category: category },
      );
      await refresh();
      setPayee(result.payee_id);
      setNewName("");
      setShowAddPayee(false);
    });
  }

  function exportEvents() {
    if (!snapshot) return;
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(snapshot.events, null, 2)], {
        type: "application/json",
      }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = `${snapshot.session_id}.json`;
    link.click();
    URL.revokeObjectURL(url);
  }

  const events = [...(snapshot?.events ?? [])].reverse();
  const locked = Boolean(busy);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#top" aria-label="Antonlayer home">
          <span className="brand-mark">
            a<span>↗</span>
          </span>
          antonlayer<span className="brand-dot">.</span>
        </a>
        <div className="workspace-label">
          LOCAL WORKSPACE <span>01</span>
        </div>
        <nav aria-label="Workbench navigation">
          <a className="nav-item active" href="#payment">
            <Icon name="grid" /> Payment workbench <span>↗</span>
          </a>
          <a className="nav-item" href="#evidence">
            <Icon name="shield" /> Decision evidence
          </a>
          <a className="nav-item" href="#events">
            <Icon name="list" /> Session events
          </a>
          <a className="nav-item" href="#lab">
            <Icon name="grid" /> Research lab <span>↗</span>
          </a>
        </nav>
        <div className="sidebar-note">
          <div className="mini-orbit">
            <span></span>
            <span></span>
            <span></span>
          </div>
          <p>
            Identity. Authority.
            <br />
            <strong>Then, trust.</strong>
          </p>
          <small>
            Independent checks for
            <br />
            every proposed payment.
          </small>
        </div>
        <div className="sidebar-bottom">
          <span className="status-dot" /> MOCK BANK{" "}
          <span className="version">v0.1</span>
          <p>Fictional funds. Local execution.</p>
        </div>
      </aside>

      <main id="top">
        <header className="topbar">
          <span>
            Workspace <span className="slash">/</span>{" "}
            <strong>Payment operations</strong>
          </span>
          <div className="topbar-right">
            <a href="#lab">Research lab ↗</a>
            <span className="baseline-chip">{modelLabel}</span>
            <a href={`${docsOrigin}/docs`} target="_blank" rel="noreferrer">
              API reference <Icon name="external" size={14} />
            </a>
          </div>
        </header>
        <div className="content">
          {collecting && (
            <p role="status" className="collection-notice">
              Collection session: interaction times and counts are recorded. Key
              text is not recorded. Use the fictional task values supplied by
              the collector.
            </p>
          )}
          <section className="page-heading">
            <div>
              <div className="eyebrow">KNOW YOUR AGENT / SANDBOX</div>
              <h1>
                Payment workbench<span>.</span>
              </h1>
              <p>Make a payment. See what the evidence permits.</p>
            </div>
            <button
              className="button secondary new-session"
              onClick={newSession}
              disabled={locked || collectionRequested}
            >
              <Icon name="plus" size={16} /> New manual session
            </button>
          </section>
          {error && (
            <div className="error-banner" role="alert">
              <strong>Action needs attention</strong>
              <span>{error}</span>
              <button onClick={() => setError("")} aria-label="Dismiss error">
                ×
              </button>
            </div>
          )}

          <section
            className="scenario-section"
            aria-labelledby="scenario-heading"
          >
            <div className="section-top">
              <h2 id="scenario-heading">Explore a session</h2>
              <span>SYNTHETIC DEMO FIXTURES</span>
            </div>
            <div className="scenario-grid">
              {scenarios.map((item) => (
                <button
                  key={item.id}
                  className={`scenario-card ${scenario === item.id ? "selected" : ""}`}
                  onClick={() => runScenario(item.id)}
                  disabled={locked || collectionRequested}
                  aria-pressed={scenario === item.id}
                >
                  <span className="scenario-number">{item.number}</span>
                  <span className="scenario-text">
                    <strong>{item.name}</strong>
                    <small>{item.description}</small>
                  </span>
                  <Icon name="arrow" size={18} />
                </button>
              ))}
            </div>
          </section>

          <div className="work-grid">
            <section
              className="payment-panel panel"
              id="payment"
              aria-labelledby="payment-heading"
            >
              <div className="panel-heading">
                <h2 id="payment-heading">New payment</h2>
                <span className="small-tag">
                  {snapshot?.mode === "agent"
                    ? "AGENT SESSION"
                    : snapshot?.mode === "script"
                      ? "SCRIPT SESSION"
                      : "MANUAL SESSION"}
                </span>
              </div>
              <div className="account-card">
                <div>
                  <span className="account-caption">
                    SANDBOX CURRENT ACCOUNT
                  </span>
                  <span className="account-number">
                    AX ···· 0428 <span>INR</span>
                  </span>
                </div>
                <div className="balance">
                  <span>Available balance</span>
                  <strong data-testid="balance">
                    {snapshot ? money(snapshot.balance_minor) : "Connecting…"}
                  </strong>
                </div>
                <div className="account-seal">
                  <Icon name="shield" size={30} />
                </div>
              </div>
              <form
                onSubmit={review}
                className="payment-form"
                onClickCapture={() => recordInteraction("click")}
                onKeyDownCapture={(event) => {
                  if (
                    event.key.length === 1 &&
                    !event.ctrlKey &&
                    !event.metaKey &&
                    !event.altKey
                  )
                    recordInteraction("keystroke");
                }}
              >
                <div className="field-label">
                  <label htmlFor="payee">Pay to</label>
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => setShowAddPayee(!showAddPayee)}
                    disabled={locked || !snapshot}
                  >
                    <Icon name="plus" size={13} /> Add payee
                  </button>
                </div>
                <select
                  id="payee"
                  value={payee}
                  onChange={(e) => setPayee(e.target.value)}
                  disabled={locked || !snapshot}
                >
                  {(
                    snapshot?.payees ?? [
                      {
                        id: "aster-utilities",
                        name: "Aster Utilities",
                        known: 1,
                      },
                    ]
                  ).map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                      {!p.known ? " · new payee" : ""}
                    </option>
                  ))}
                </select>
                <label htmlFor="amount">Amount</label>
                <div className="amount-input">
                  <span>₹</span>
                  <input
                    id="amount"
                    name="amount"
                    inputMode="decimal"
                    value={amount}
                    onChange={(e) => setAmount(e.target.value)}
                    required
                    pattern="[0-9]+(\.[0-9]{1,2})?"
                    maxLength={12}
                    autoComplete="off"
                    disabled={locked || !snapshot}
                  />
                  <span className="currency">INR</span>
                </div>
                <div className="form-note">
                  <span className="tiny-dot" /> Scoring happens before funds can
                  move.
                </div>
                <button
                  className="button primary review-button"
                  type="submit"
                  disabled={locked || !snapshot}
                >
                  {busy === "Scoring payment"
                    ? "Scoring payment…"
                    : "Review payment"}
                  <Icon name="arrow" size={18} />
                </button>
              </form>
              {showAddPayee && (
                <form className="add-payee-form" onSubmit={addPayee}>
                  <h3>Add a fictional payee</h3>
                  <label htmlFor="new-payee">Display name</label>
                  <input
                    id="new-payee"
                    required
                    minLength={2}
                    maxLength={60}
                    value={newName}
                    onChange={(e) => setNewName(e.target.value)}
                    disabled={locked}
                  />
                  <label htmlFor="category">Category</label>
                  <select
                    id="category"
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    disabled={locked}
                  >
                    <option value="services">Services</option>
                    <option value="utilities">Utilities</option>
                    <option value="personal">Personal</option>
                  </select>
                  <button
                    className="button secondary"
                    disabled={locked || newName.trim().length < 2}
                  >
                    Save payee
                  </button>
                </form>
              )}
              <div className="mandate-section">
                <div className="mandate-title">
                  <Icon name="shield" size={17} />
                  <h3>Delegated authority</h3>
                  <span
                    className={`status-label ${mandate && !mandate.revoked ? "positive" : ""}`}
                  >
                    {snapshot?.mode === "human"
                      ? "Not needed"
                      : mandate?.revoked
                        ? "Revoked"
                        : mandate
                          ? mandate.claims.exp * 1000 <= Date.now()
                            ? "Expired"
                            : "Approved locally"
                          : "Not approved"}
                  </span>
                </div>
                {snapshot?.mode === "human" ? (
                  <p>
                    Direct human payments use the mock session. Agent payments
                    require a signed mandate.
                  </p>
                ) : (
                  <>
                    <p>
                      {mandate
                        ? `${mandate.claims.payee_ids.map(payeeName).join(", ")} · up to ${money(mandate.claims.max_amount_minor)} per payment.`
                        : "Approve the local agent to pay Aster Utilities, up to ₹5,000 per payment."}
                    </p>
                    <div className="mandate-actions">
                      <button
                        className="text-button"
                        onClick={approveMandate}
                        disabled={locked}
                      >
                        Approve demo mandate
                      </button>
                      {mandate && !mandate.revoked && (
                        <button
                          className="text-button muted"
                          onClick={revokeMandate}
                          disabled={locked}
                        >
                          Revoke
                        </button>
                      )}
                    </div>
                    <div className="mandate-actions">
                      <button
                        className="text-button"
                        onClick={approveExactTask}
                        disabled={locked || !snapshot}
                      >
                        Approve exact task
                      </button>
                    </div>
                    <small>
                      Exact task approval binds the selected payee and amount for one
                      transfer. Review a new payment after approval. This does not
                      expand the spending mandate.
                    </small>
                    <small>
                      Local principal-approval simulation. Review a new payment
                      after changing authority.
                    </small>
                  </>
                )}
              </div>
            </section>

            <section
              className={`decision-panel panel ${decision?.action ?? ""}`}
              id="evidence"
              aria-labelledby="decision-heading"
              aria-live="polite"
              aria-busy={locked}
            >
              <div className="panel-heading">
                <h2 id="decision-heading">Decision evidence</h2>
                <span className="live-label">
                  <span className="status-dot" /> {busy ? busy : "SCORING API"}
                </span>
              </div>
              {decision ? (
                <>
                  <div className="score-section">
                    <div className="score-gauge">
                      <svg viewBox="0 0 120 120" aria-hidden="true">
                        <circle
                          className="gauge-track"
                          cx="60"
                          cy="60"
                          r="51"
                        />
                        <circle
                          className="gauge-fill"
                          cx="60"
                          cy="60"
                          r="51"
                          strokeDasharray={`${(decision.trust_score ?? 0) * 3.2044} 320.44`}
                        />
                      </svg>
                      <div>
                        <strong data-testid="trust-score">
                          {decision.trust_score ?? "—"}
                        </strong>
                        <span>/ 100</span>
                      </div>
                    </div>
                    <div className="score-description">
                      <span className="eyebrow">POLICY TRUST SCORE</span>
                      <strong>
                        {decision.action === "block"
                          ? "Payment blocked by policy"
                          : decision.action === "hold"
                            ? "Review before proceeding"
                            : decision.action === "step_up"
                              ? approvalRetained ? "Approval is current" : "Approval comes first"
                              : "Within current controls"}
                      </strong>
                      <p>
                        {decision.trust_score_basis === "insufficient_evidence"
                          ? "Insufficient payment evidence · zero is not a fraud finding"
                          : decision.trust_score_basis === "authority_failure"
                          ? "Required authority check failed"
                          : decision.data_scope === "rules"
                          ? "Rules estimate · uncalibrated"
                          : decision.data_scope === "development_mixed"
                            ? "Risk calibration · development data only"
                            : "Risk calibration · held-out observed data"}
                        <br />
                        {decision.scoring_latency_ms.toFixed(2)} ms scoring time
                      </p>
                    </div>
                  </div>
                  <div className="evidence-facts">
                    <div>
                      <span>Actor estimate</span>
                      <strong>
                        {decision.actor_verdict === "verified_agent_request" ? "Verified agent request" : decision.actor_verdict === "unresolved" || decision.actor_assessment === "unresolved" ? "Unresolved actor" : decision.actor_assessment === "automation_likely" ? "Automation likely" : actorNames[decision.agent_class]}
                        {decision.actor_uncertain && <small>uncertain</small>}
                      </strong>
                      {decision.actor_evidence === "verified_agent_request" && decision.behavioral_agent_class && <small>
                        Verified delegation · behaviour: {actorNames[decision.behavioral_agent_class]}
                      </small>}
                    </div>
                    <div>
                      <span>Agent identity</span>
                      <strong>
                        {decision.identity_status.replaceAll("_", " ")}
                      </strong>
                    </div>
                    <div>
                      <span>Mandate</span>
                      <strong>
                        {decision.mandate_status.replaceAll("_", " ")}
                      </strong>
                    </div>
                  </div>
                  <div
                    className={`action-banner ${decision.action}`}
                    data-testid="decision-action"
                  >
                    <span className="action-symbol">
                      {decision.action === "allow"
                        ? "↗"
                        : decision.action === "block"
                          ? "×"
                          : "!"}
                    </span>
                    <div>
                      <strong>
                        {payment?.receipt
                          ? "Transfer completed"
                          : approvalRetained ? "Approval current" : actionNames[decision.action]}
                      </strong>
                      <span>
                        {money(payment!.transaction.amount_minor)} to{" "}
                        {payeeName(payment!.transaction.payee_id)}
                      </span>
                    </div>
                    {payment?.receipt && <Icon name="check" />}
                  </div>
                  <ol className="reason-list">
                    {decision.reasons
                      .filter((r) => r.code !== "ACTOR_RULE_SIGNAL")
                      .map((reason, index) => (
                        <li key={reason.code}>
                          <span className="reason-index">0{index + 1}</span>
                          <div>
                            <p>{reason.message}</p>
                            <code>{reason.code}</code>
                          </div>
                        </li>
                      ))}
                  </ol>
                  <div className="execution-actions">
                    {collecting ? (
                      <div className="receipt-note">
                        Proposal recorded. Stop here and notify the collector.
                      </div>
                    ) : payment?.receipt ? (
                      <div className="receipt-note">
                        <Icon name="check" size={16} /> Fictional balance
                        updated. Receipt saved.
                      </div>
                    ) : paymentNeedsReview ? (
                      <div className="execution-stopped">
                        <Icon name="shield" size={16} />
                        Payment details or authority changed. Review the payment
                        again.
                      </div>
                    ) : decision.action === "allow" || stepApproved || approvalRetained ? (
                      <button
                        className="button primary"
                        onClick={execute}
                        disabled={locked}
                      >
                        Confirm transfer <Icon name="arrow" size={18} />
                      </button>
                    ) : decision.action === "step_up" ? (
                      <>
                        <button
                          className="button secondary"
                          onClick={confirmReviewedPayment}
                          disabled={
                            locked || decision.mandate_status === "missing"
                          }
                        >
                          Approve and confirm transfer{" "}
                          <Icon name="shield" size={16} />
                        </button>
                        {decision.mandate_status === "missing" && (
                          <small>
                            Approve a mandate, then review a new payment.
                          </small>
                        )}
                      </>
                    ) : (
                      <div className="execution-stopped">
                        <Icon name="shield" size={16} />{" "}
                        {decision.action === "block"
                          ? "Execution prevented by the payment gate."
                          : "Execution paused for review."}
                      </div>
                    )}
                  </div>
                  <details className="audit-details">
                    <summary>
                      Inspect scoring details <Icon name="plus" size={13} />
                    </summary>
                    <div>
                      <p>
                        {decision.risk_probability === null
                          ? "Insufficient evidence: confirm the exact payment. No risk probability is available."
                          : decision.calibration_status.startsWith("conservative_max")
                          ? `Conservative risk score: ${decision.risk_probability.toFixed(3)} · This score is not a calibrated probability.`
                          : `Risk estimate: ${(decision.risk_probability * 100).toFixed(2)}% · ${decision.calibration_status.replaceAll("_", " ")}`}
                      </p>
                      {decision.cost_optimal_action && <p>Lowest matrix cost: {decision.cost_optimal_action.replaceAll("_", " ")}.</p>}
                      {!!decision.policy_override_reasons?.length && <p>Required control: {decision.policy_override_reasons.map(code => code.replaceAll("_", " ").toLowerCase()).join("; ")}.</p>}
                      {decision.invoice_context_status && <p>Invoice context: {decision.invoice_context_status.replaceAll("_", " ")}. This does not certify the invoice issuer.</p>}
                      {decision.action_costs_inr && decision.risk_probability !== null && (
                        <table>
                          <caption>
                            {decision.risk_probability === null
                          ? "Insufficient evidence: confirm the exact payment. No risk probability is available."
                          : decision.calibration_status.startsWith("conservative_max") ? "Cost estimates from the conservative risk score" : "Expected cost under the brief's matrix"}
                          </caption>
                          <thead>
                            <tr>
                              <th>Action</th>
                              <th>Cost (INR)</th>
                            </tr>
                          </thead>
                          <tbody>
                            {Object.entries(decision.action_costs_inr).map(
                              ([action, cost]) => (
                                <tr key={action}>
                                  <td>{action.replace("_", " ")}</td>
                                  <td>{cost.toFixed(2)}</td>
                                </tr>
                              ),
                            )}
                          </tbody>
                        </table>
                      )}
                      <p>
                        {
                          decision.reasons.find(
                            (r) => r.code === "ACTOR_RULE_SIGNAL",
                          )?.message
                        }
                      </p>
                      <code>
                        Decision {decision.decision_id}
                        <br />
                        {decision.model_version} · state{" "}
                        {decision.state_version}
                      </code>
                    </div>
                  </details>
                </>
              ) : (
                <div className="empty-decision">
                  <div className="empty-emblem">
                    <Icon name="shield" size={38} />
                  </div>
                  <h3>Evidence before action.</h3>
                  <p>
                    Review a payment to inspect its actor estimate, delegated
                    authority, and recommended action.
                  </p>
                  <div className="empty-checks">
                    <span>01 &nbsp; Identify the actor</span>
                    <span>02 &nbsp; Verify authority</span>
                    <span>03 &nbsp; Choose an action</span>
                  </div>
                </div>
              )}
            </section>
          </div>

          <section
            className="events-panel panel"
            id="events"
            aria-labelledby="events-heading"
          >
            <div className="panel-heading">
              <div className="events-title">
                <h2 id="events-heading">Session event log</h2>
                <span className="count-badge">{events.length}</span>
                <small>Newest first</small>
              </div>
              <button
                className="text-button"
                onClick={exportEvents}
                disabled={!snapshot}
              >
                <Icon name="download" size={15} /> Export JSON
              </button>
            </div>
            <div className="event-table-wrap">
              <table className="event-table">
                <thead>
                  <tr>
                    <th>SEQ</th>
                    <th>TIME</th>
                    <th>EVENT</th>
                    <th>CONTEXT</th>
                    <th>SOURCE</th>
                  </tr>
                </thead>
                <tbody>
                  {(allEvents ? events : events.slice(0, 6)).map((event) => (
                    <tr key={event.event_id}>
                      <td className="event-seq">
                        {String(event.server_sequence).padStart(3, "0")}
                      </td>
                      <td className="mono">
                        {new Date(event.timestamp_ms).toLocaleTimeString(
                          "en-IN",
                          { hour12: false },
                        )}
                      </td>
                      <td>
                        <span
                          className={`event-type ${event.event_type === "transaction" ? "transaction" : ""}`}
                        >
                          {event.event_type.replaceAll("_", " ")}
                        </span>
                      </td>
                      <td>
                        {event.transaction
                          ? `${money(event.transaction.amount_minor)} → ${payeeName(event.transaction.payee_id)}`
                          : (event.page?.replaceAll("_", " ") ?? "—")}
                      </td>
                      <td>
                        <span className="source-label">{event.source}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="events-footer">
              <span className="mono">
                {snapshot
                  ? `${snapshot.session_id.slice(0, 16)}…`
                  : "Waiting for session"}
              </span>
              <button
                className="text-button"
                onClick={() => setAllEvents(!allEvents)}
                disabled={events.length <= 6}
              >
                {allEvents
                  ? "Show latest events"
                  : `View all ${events.length} events`}{" "}
                <Icon name="chevron" size={13} />
              </button>
            </div>
          </section>
          <footer className="page-footer">
            <span>
              <span className="tiny-dot" /> Local prototype ·{" "}
              {snapshot?.setup === "observed"
                ? "observed interactions"
                : "synthetic setup traces"}{" "}
              · no real money
            </span>
            <span>
              {dataScope === "rules"
                ? "Actor and risk estimates use uncalibrated rules."
                : dataScope === "development_mixed"
                  ? "Trained on development data. Real human validation is pending."
                  : "Trained models. Calibration applies to the declared collection only."}
            </span>
          </footer>
        </div>
      </main>
    </div>
  );
}

function Workspace() {
  const [research, setResearch] = useState(window.location.hash === "#lab");
  useEffect(() => {
    const navigate = () => setResearch(window.location.hash === "#lab");
    window.addEventListener("hashchange", navigate);
    return () => window.removeEventListener("hashchange", navigate);
  }, []);
  return research ? <ResearchLab /> : <App />;
}

createRoot(document.getElementById("root")!).render(<Workspace />);
