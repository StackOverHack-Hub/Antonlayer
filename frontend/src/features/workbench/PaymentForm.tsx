import type { FormEvent } from "react";
import { Icon } from "../../components/shared/Icon";
import type { Payee } from "../../types/bank";

export function PaymentForm({
  payees,
  payee,
  amount,
  busy,
  locked,
  disabled,
  showAddPayee,
  onPayeeChange,
  onAmountChange,
  onToggleAddPayee,
  onSubmit,
  onRecordInteraction,
}: {
  payees: Payee[];
  payee: string;
  amount: string;
  busy: string;
  locked: boolean;
  disabled: boolean;
  showAddPayee: boolean;
  onPayeeChange: (val: string) => void;
  onAmountChange: (val: string) => void;
  onToggleAddPayee: () => void;
  onSubmit: (event: FormEvent) => void;
  onRecordInteraction: (kind: "click" | "keystroke") => void;
}) {
  const options =
    payees.length > 0
      ? payees
      : [
          {
            id: "aster-utilities",
            name: "Aster Utilities",
            merchant_category: "utilities" as const,
            known: 1,
          },
        ];

  return (
    <form
      onSubmit={onSubmit}
      className="wb-form"
      onClickCapture={() => onRecordInteraction("click")}
      onKeyDownCapture={(event) => {
        if (
          event.key.length === 1 &&
          !event.ctrlKey &&
          !event.metaKey &&
          !event.altKey
        ) {
          onRecordInteraction("keystroke");
        }
      }}
    >
      <div className="wb-field">
        <div className="wb-field-row">
          <label htmlFor="payee">Pay to</label>
          <button
            type="button"
            className="al-link-btn"
            onClick={onToggleAddPayee}
            disabled={locked || disabled}
          >
            <Icon name={showAddPayee ? "minus" : "plus"} size={13} />
            {showAddPayee ? "Cancel" : "Add payee"}
          </button>
        </div>
        <select
          id="payee"
          className="wb-select"
          value={payee}
          onChange={(e) => onPayeeChange(e.target.value)}
          disabled={locked || disabled}
        >
          {options.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
              {!p.known ? " · new payee" : ""}
            </option>
          ))}
        </select>
      </div>

      <div className="wb-field">
        <label htmlFor="amount">Amount</label>
        <div className="wb-amount-box">
          <span className="wb-amount-prefix">₹</span>
          <input
            id="amount"
            name="amount"
            inputMode="decimal"
            value={amount}
            onChange={(e) => onAmountChange(e.target.value)}
            required
            pattern="[0-9]+(\.[0-9]{1,2})?"
            maxLength={12}
            autoComplete="off"
            disabled={locked || disabled}
          />
          <span className="al-eyebrow">INR</span>
        </div>
      </div>

      <div className="wb-form-hint">
        <span className="wb-dot" aria-hidden="true" />
        <span>Scoring executes before any fictional funds can move.</span>
      </div>

      <button
        className="al-btn al-btn-primary"
        style={{ width: "100%", justifyContent: "space-between" }}
        type="submit"
        disabled={locked || disabled}
      >
        <span>
          {busy === "Scoring payment" ? "Scoring payment…" : "Review payment"}
        </span>
        <Icon name="arrow" size={16} />
      </button>
    </form>
  );
}
