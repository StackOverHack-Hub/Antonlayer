import { useEffect, useRef, useState, type FormEvent } from "react";
import { workbenchApi } from "../../api/workbench";
import { ApiError } from "../../api/client";
import { Icon } from "../../components/shared/Icon";
import { StatusBadge } from "../../components/shared/StatusBadge";
import { useHealth } from "../../state/health";
import { useRouter } from "../../state/router";
import {
  clearActiveSessionId,
  getActiveSessionId,
  pruneKnownSession,
  registerKnownSession,
} from "../../state/sessionRegistry";
import { useShell } from "../../state/shell";
import type { MerchantCategory, Scenario, Snapshot } from "../../types/bank";
import { amountInPaise } from "../../utils/format";
import { AccountCard } from "./AccountCard";
import { AddPayeeDrawer } from "./AddPayeeDrawer";
import { DecisionEvidence } from "./DecisionEvidence";
import { EventLogTable } from "./EventLogTable";
import { MandatePanel } from "./MandatePanel";
import { PaymentForm } from "./PaymentForm";
import { ScenarioGrid } from "./ScenarioGrid";
import { ScenarioWalkthrough } from "./ScenarioWalkthrough";

export function WorkbenchPage() {
  const { health, connection } = useHealth();
  const { collectionRequested, requestedSessionId, clearRequestedSession } =
    useRouter();
  const { setActiveSession, setWorkbenchActions, setTopbarAction } = useShell();

  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [scenario, setScenario] = useState<Scenario | null>(null);
  const [showWalkthrough, setShowWalkthrough] = useState(true);
  const [busy, setBusy] = useState("Connecting");
  const [error, setError] = useState("");
  const [amount, setAmount] = useState("2450.00");
  const [payee, setPayee] = useState("aster-utilities");
  const [allEvents, setAllEvents] = useState(false);
  const [showAddPayee, setShowAddPayee] = useState(false);
  const [newName, setNewName] = useState("");
  const [category, setCategory] = useState<MerchantCategory>("services");
  const [stepApproved, setStepApproved] = useState(false);
  const [nowMs, setNowMs] = useState(() => Date.now());

  const interactionQueue = useRef<Promise<void>>(Promise.resolve());
  const interactionError = useRef<Error | null>(null);

  const collecting =
    collectionRequested &&
    snapshot?.setup === "observed" &&
    snapshot.mode === "human";

  const payment = snapshot?.payments[0];
  const decision = payment?.decision;
  const mandate = snapshot?.mandates[0];
  const dataScope = decision?.data_scope ?? health?.data_scope ?? "rules";

  // Reactive expiry check when a pending decision has a TTL.
  useEffect(() => {
    if (!decision || payment?.receipt) return;
    const remaining = decision.expires_at_ms - Date.now();
    if (remaining <= 0) {
      setNowMs(Date.now());
      return;
    }
    const timer = window.setTimeout(
      () => setNowMs(Date.now()),
      Math.min(remaining + 25, 60_000),
    );
    return () => window.clearTimeout(timer);
  }, [decision?.decision_id, decision?.expires_at_ms, payment?.receipt]);

  const paymentNeedsReview = Boolean(
    payment &&
    decision &&
    (payment.transaction.amount_minor !== amountInPaise(amount) ||
      payment.transaction.payee_id !== payee ||
      decision.state_version !== snapshot?.version ||
      (health && decision.model_version !== health.model_version) ||
      decision.expires_at_ms <= nowMs),
  );
  const approvalRetained =
    decision?.action === "step_up" &&
    !paymentNeedsReview &&
    decision.reasons.some(
      (reason) => reason.code === "PAYMENT_APPROVAL_RETAINED",
    );

  const payeeName = (id: string) =>
    snapshot?.payees.find((p) => p.id === id)?.name ?? id;

  function accept(state: Snapshot) {
    setSnapshot(state);
    setNowMs(Date.now());
    registerKnownSession(state, { collectionRequested });
    setActiveSession({
      sessionId: state.session_id,
      mode: state.mode,
      setup: state.setup,
    });
  }

  useEffect(() => {
    if (connection !== "online") {
      setBusy(connection === "connecting" ? "Connecting" : "");
      return;
    }
    let cancelled = false;
    async function connect() {
      setBusy("Connecting");
      setError("");
      try {
        const saved = requestedSessionId ?? getActiveSessionId();
        let state: Snapshot | null = null;
        if (saved) {
          try {
            state = await workbenchApi.getSession(saved);
          } catch (cause) {
            if (
              requestedSessionId ||
              !(cause instanceof ApiError) ||
              cause.status !== 404
            )
              throw cause;
            pruneKnownSession(saved);
            clearActiveSessionId(saved);
          }
        }
        state ??= await workbenchApi.createSession("human");
        if (
          collectionRequested &&
          (state.setup !== "observed" || state.mode !== "human")
        ) {
          throw new Error(
            "This link does not refer to an observed human collection session.",
          );
        }
        if (
          collectionRequested &&
          !cancelled &&
          snapshot?.session_id !== state.session_id
        ) {
          await workbenchApi.recordTelemetry(state.session_id, {
            event_type: "page_view",
            page: "payments",
            interaction_count: 0,
          });
        }
        if (!cancelled) {
          accept(state);
          const latest = state.payments[0]?.transaction;
          if (latest && snapshot?.session_id !== state.session_id) {
            setAmount((latest.amount_minor / 100).toFixed(2));
            setPayee(latest.payee_id);
          }
        }
      } catch (cause) {
        if (!cancelled) {
          setError(
            cause instanceof Error
              ? cause.message
              : "The local bank is unavailable. Start the API to reconnect.",
          );
        }
      } finally {
        if (!cancelled) setBusy("");
      }
    }
    void connect();
    return () => {
      cancelled = true;
    };
  }, [requestedSessionId, collectionRequested, connection]);

  function recordInteraction(eventType: "click" | "keystroke") {
    if (!collecting || busy || !snapshot) return;
    const sid = snapshot.session_id;
    interactionQueue.current = interactionQueue.current
      .then(async () => {
        await workbenchApi.recordTelemetry(sid, {
          event_type: eventType,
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
    if (snapshot) {
      accept(await workbenchApi.getSession(snapshot.session_id));
    }
  }

  function runScenario(id: Scenario) {
    if (collectionRequested) return;
    void work("Loading example", async () => {
      clearRequestedSession();
      const state = await workbenchApi.runDemo(id);
      accept(state);
      setScenario(id);
      setShowWalkthrough(true);
      setAmount("2450.00");
      setPayee(id === "malicious-agent" ? "orbit-services" : "aster-utilities");
      setStepApproved(false);
      setShowAddPayee(false);
    });
  }

  function newSession() {
    if (collectionRequested) return;
    void work("Opening session", async () => {
      clearRequestedSession();
      accept(await workbenchApi.createSession("human"));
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
      if (minor === null) {
        throw new Error(
          "Enter an amount from ₹0.01 to ₹10,00,000, with at most two decimal places.",
        );
      }
      await interactionQueue.current;
      if (interactionError.current) throw interactionError.current;
      await workbenchApi.recordTelemetry(snapshot.session_id, {
        event_type: "form_submit",
        page: "payments",
        interaction_count: collecting ? 1 : amount.length,
      });
      const tx = await workbenchApi.proposePayment(snapshot.session_id, {
        amount_minor: minor,
        payee_id: payee,
      });
      await workbenchApi.scorePayment(snapshot.session_id, tx.transaction_id);
      await refresh();
      setStepApproved(false);
    });
  }

  function execute() {
    if (!snapshot || !payment || !decision || paymentNeedsReview) return;
    void work("Confirming transfer", async () => {
      try {
        await workbenchApi.executePayment(
          snapshot.session_id,
          payment.transaction.transaction_id,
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

  function approveStepUp() {
    if (!snapshot || !payment || !decision || paymentNeedsReview) return;
    void work("Confirming reviewed payment", async () => {
      await workbenchApi.confirmReviewedPayment(
        snapshot.session_id,
        payment.transaction.transaction_id,
        {
          decision_id: decision.decision_id,
          idempotency_key: payment.transaction.idempotency_key,
        },
      );
      setStepApproved(false);
      await refresh();
    });
  }

  function approveMandate() {
    if (!snapshot) return;
    void work("Approving mandate", async () => {
      await workbenchApi.approveMandate(snapshot.session_id, {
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
    void work("Approving task and reviewing payment", async () => {
      const minor = amountInPaise(amount);
      if (minor === null) {
        throw new Error("Enter a valid payment amount first.");
      }
      await interactionQueue.current;
      if (interactionError.current) throw interactionError.current;
      const tx = await workbenchApi.approveAndProposeTask(snapshot.session_id, {
        payee_id: payee,
        amount_minor: minor,
      });
      await workbenchApi.scorePayment(snapshot.session_id, tx.transaction_id);
      await refresh();
      setStepApproved(false);
    });
  }

  function revokeMandate() {
    if (!snapshot || !mandate) return;
    void work("Revoking mandate", async () => {
      await workbenchApi.revokeMandate(snapshot.session_id, mandate.id);
      await refresh();
    });
  }

  function addPayee(event: FormEvent) {
    event.preventDefault();
    if (!snapshot) return;
    void work("Adding payee", async () => {
      const result = await workbenchApi.addPayee(snapshot.session_id, {
        name: newName.trim(),
        merchant_category: category,
      });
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

  useEffect(() => {
    setWorkbenchActions({
      canMutate: !busy && !collectionRequested,
      onNewSession: newSession,
      onRunScenario: runScenario,
      onExportEvents: snapshot ? exportEvents : undefined,
    });
    return () => setWorkbenchActions({ canMutate: false });
  }, [busy, collectionRequested, snapshot]);

  useEffect(() => {
    setTopbarAction(
      <button
        type="button"
        className="al-btn al-btn-secondary al-btn-sm"
        aria-label="New session"
        onClick={newSession}
        disabled={Boolean(busy) || collectionRequested}
      >
        <Icon name="plus" size={14} />
        <span>New session</span>
      </button>,
    );
    return () => setTopbarAction(null);
  }, [busy, collectionRequested, setTopbarAction]);

  const events = [...(snapshot?.events ?? [])].reverse();
  const locked = Boolean(busy);

  return (
    <div className="wb-page">
      {collecting && (
        <div role="status" className="wb-notice">
          <Icon name="lock" size={16} />
          <span>
            Collection session: interaction times and counts are recorded. Key
            text is not recorded. Use the fictional task values supplied by the
            collector.
          </span>
        </div>
      )}

      <section className="wb-header">
        <div>
          <div className="al-eyebrow">Know Your Agent / Sandbox</div>
          <h1>
            Payment workbench<span>.</span>
          </h1>
          <p className="wb-subtitle">
            Propose a payment, evaluate actor and authority evidence, and verify
            what policy permits.
          </p>
        </div>
        <button
          type="button"
          className="al-btn al-btn-secondary"
          onClick={newSession}
          disabled={locked || collectionRequested}
        >
          <Icon name="plus" size={15} />
          <span>New manual session</span>
        </button>
      </section>

      {error && (
        <div className="wb-error" role="alert">
          <div className="wb-error-body">
            <strong>Action needs attention</strong>
            <span>{error}</span>
          </div>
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

      <ScenarioGrid
        selected={scenario}
        disabled={locked || collectionRequested}
        onSelect={runScenario}
      />

      {showWalkthrough && (
        <ScenarioWalkthrough
          scenario={scenario}
          snapshot={snapshot}
          mandate={mandate}
          decision={decision ?? undefined}
          onDismiss={() => setShowWalkthrough(false)}
        />
      )}

      <div className="wb-split-grid">
        <section
          className="al-panel"
          id="payment"
          aria-labelledby="payment-heading"
        >
          <div className="al-panel-header">
            <h2 id="payment-heading">New payment</h2>
            <StatusBadge tone="neutral">
              {snapshot?.mode === "agent"
                ? "Agent session"
                : snapshot?.mode === "script"
                  ? "Script session"
                  : "Manual session"}
            </StatusBadge>
          </div>

          <AccountCard snapshot={snapshot} />

          <PaymentForm
            payees={snapshot?.payees ?? []}
            payee={payee}
            amount={amount}
            busy={busy}
            locked={locked}
            disabled={!snapshot}
            showAddPayee={showAddPayee}
            onPayeeChange={setPayee}
            onAmountChange={setAmount}
            onToggleAddPayee={() => setShowAddPayee((prev) => !prev)}
            onSubmit={review}
            onRecordInteraction={recordInteraction}
          />

          {showAddPayee && (
            <AddPayeeDrawer
              name={newName}
              category={category}
              locked={locked}
              onNameChange={setNewName}
              onCategoryChange={setCategory}
              onSubmit={addPayee}
              onClose={() => setShowAddPayee(false)}
            />
          )}

          <MandatePanel
            snapshot={snapshot}
            mandate={mandate}
            locked={locked}
            payeeName={payeeName}
            onApproveMandate={approveMandate}
            onRevokeMandate={revokeMandate}
            onApproveExactTask={approveExactTask}
          />
        </section>

        <DecisionEvidence
          payment={payment}
          decision={decision}
          busy={busy}
          locked={locked}
          collecting={Boolean(collecting)}
          paymentNeedsReview={paymentNeedsReview}
          stepApproved={stepApproved || Boolean(approvalRetained)}
          payeeName={payeeName}
          onExecute={execute}
          onApproveStepUp={approveStepUp}
        />
      </div>

      <EventLogTable
        events={events}
        sessionId={snapshot?.session_id ?? null}
        allEvents={allEvents}
        payeeName={payeeName}
        onToggleAll={() => setAllEvents((prev) => !prev)}
        onExportJson={exportEvents}
      />

      <p
        className="al-eyebrow"
        style={{ letterSpacing: "0.02em", textTransform: "none" }}
      >
        {snapshot?.setup === "observed"
          ? "Observed interactions"
          : "Synthetic setup traces"}{" "}
        ·{" "}
        {dataScope === "rules"
          ? "Actor and risk estimates use uncalibrated rules."
          : dataScope === "development_mixed"
            ? "Trained on development data. Real human validation is pending."
            : "Trained models. Calibration applies to the declared collection only."}
      </p>
    </div>
  );
}
