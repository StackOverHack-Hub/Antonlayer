import { Icon } from "../../components/shared/Icon";
import type { Action, Decision, Payment } from "../../types/bank";
import { formatDateTime, money } from "../../utils/format";

const actionNames: Record<Action, string> = {
  allow: "Allow payment",
  step_up: "Step-up required",
  hold: "Hold for review",
  block: "Payment blocked",
};

export function PaymentOutcome({
  payment,
  decision,
  collecting,
  paymentNeedsReview,
  stepApproved,
  locked,
  payeeName,
  onExecute,
  onApproveStepUp,
}: {
  payment: Payment;
  decision: Decision;
  collecting: boolean;
  paymentNeedsReview: boolean;
  stepApproved: boolean;
  locked: boolean;
  payeeName: (id: string) => string;
  onExecute: () => void;
  onApproveStepUp: () => void;
}) {
  const receipt = payment.receipt;
  const bannerAction = receipt ? "allow" : decision.action;

  return (
    <div className="wb-exec-block">
      <div
        className={`wb-outcome-card ${bannerAction}`}
        data-testid="decision-action"
      >
        <div className="wb-outcome-top">
          <div className="wb-outcome-main">
            <Icon
              name={
                receipt || decision.action === "allow"
                  ? "check"
                  : decision.action === "block"
                    ? "x"
                    : "alert"
              }
              size={18}
            />
            <div>
              <strong>
                {receipt ? "Transfer completed" : actionNames[decision.action]}
              </strong>
              <span>
                {money(payment.transaction.amount_minor)} to{" "}
                {payeeName(payment.transaction.payee_id)}
              </span>
            </div>
          </div>
        </div>

        {receipt && (
          <details className="wb-receipt-details">
            <summary>Expand receipt details ({receipt.receipt_id})</summary>
            <div className="wb-kv-grid">
              <div className="wb-kv-item">
                <span>Receipt ID</span>
                <strong>{receipt.receipt_id}</strong>
              </div>
              <div className="wb-kv-item">
                <span>Status</span>
                <strong>{receipt.status}</strong>
              </div>
              <div className="wb-kv-item">
                <span>Transaction ID</span>
                <strong>
                  {receipt.transaction_id ?? payment.transaction.transaction_id}
                </strong>
              </div>
              <div className="wb-kv-item">
                <span>Executed</span>
                <strong>
                  {receipt.executed_at_ms
                    ? formatDateTime(receipt.executed_at_ms)
                    : "Just now"}
                </strong>
              </div>
              {receipt.balance_minor !== undefined && (
                <div className="wb-kv-item">
                  <span>Post-transfer balance</span>
                  <strong>{money(receipt.balance_minor)}</strong>
                </div>
              )}
              <div className="wb-kv-item">
                <span>Ledger</span>
                <strong>
                  {receipt.fictional_funds === false
                    ? "Live"
                    : "Fictional sandbox funds"}
                </strong>
              </div>
            </div>
          </details>
        )}
      </div>

      {stepApproved && !paymentNeedsReview && !receipt && (
        <div className="wb-exec-note">
          Approval current for this exact payment.
        </div>
      )}

      {collecting ? (
        <div className="wb-exec-note">
          <Icon name="lock" size={14} />
          <span>Proposal recorded. Stop here and notify the collector.</span>
        </div>
      ) : receipt ? (
        <div className="wb-exec-note">
          <Icon name="check" size={14} />
          <span>Fictional balance updated and receipt persisted locally.</span>
        </div>
      ) : paymentNeedsReview ? (
        <div className="wb-exec-note">
          <Icon name="shield" size={14} />
          <span>
            Payment details, authority, model, or decision TTL changed. Review
            the payment again.
          </span>
        </div>
      ) : decision.action === "allow" || stepApproved ? (
        <button
          type="button"
          className="al-btn al-btn-primary"
          style={{ width: "100%", justifyContent: "space-between" }}
          onClick={onExecute}
          disabled={locked}
        >
          <span>Confirm transfer</span>
          <Icon name="arrow" size={16} />
        </button>
      ) : decision.action === "step_up" ? (
        <>
          <button
            type="button"
            className="al-btn al-btn-secondary"
            style={{ width: "100%", justifyContent: "space-between" }}
            onClick={onApproveStepUp}
            disabled={locked || decision.mandate_status === "missing"}
          >
            <span>Approve and confirm transfer</span>
            <Icon name="shield" size={16} />
          </button>
          {decision.mandate_status === "missing" && (
            <p className="wb-mandate-note">
              Approve a mandate first, then review a new payment.
            </p>
          )}
        </>
      ) : (
        <div className="wb-exec-note">
          <Icon name="shield" size={14} />
          <span>
            {decision.action === "block"
              ? "Execution prevented by the payment gate."
              : "Execution paused for review."}
          </span>
        </div>
      )}
    </div>
  );
}
