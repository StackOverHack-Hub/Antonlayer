import { Icon } from "../../components/shared/Icon";
import { StatusBadge } from "../../components/shared/StatusBadge";
import type { Mandate, Snapshot } from "../../types/bank";
import { money } from "../../utils/format";

export function MandatePanel({
  snapshot,
  mandate,
  locked,
  payeeName,
  onApproveMandate,
  onRevokeMandate,
  onApproveExactTask,
}: {
  snapshot: Snapshot | null;
  mandate: Mandate | undefined;
  locked: boolean;
  payeeName: (id: string) => string;
  onApproveMandate: () => void;
  onRevokeMandate: () => void;
  onApproveExactTask: () => void;
}) {
  const isHuman = !snapshot || snapshot.mode === "human";
  const expired = Boolean(mandate && mandate.claims.exp * 1000 <= Date.now());
  const statusText = isHuman
    ? "Not needed"
    : mandate?.revoked
      ? "Revoked"
      : mandate
        ? expired
          ? "Expired"
          : "Approved locally"
        : "Not approved";

  const statusTone =
    isHuman || !mandate
      ? "neutral"
      : mandate.revoked || expired
        ? "bad"
        : "good";

  return (
    <div className="wb-mandate">
      <div className="wb-mandate-head">
        <div className="wb-mandate-title">
          <Icon name="key" size={15} />
          <h3>Delegated authority</h3>
        </div>
        <StatusBadge tone={statusTone}>{statusText}</StatusBadge>
      </div>

      {isHuman ? (
        <p>
          Direct human payments run under the browser session. Agent and script
          payments require a signed spending mandate.
        </p>
      ) : (
        <>
          <p>
            {mandate
              ? `${mandate.claims.payee_ids.map(payeeName).join(", ")} · up to ${money(mandate.claims.max_amount_minor)} per payment.`
              : "Approve the local agent to pay Aster Utilities, up to ₹5,000.00 per payment."}
          </p>
          <div className="wb-mandate-actions">
            <button
              type="button"
              className="al-btn al-btn-secondary al-btn-sm"
              onClick={onApproveMandate}
              disabled={locked}
            >
              Approve demo mandate
            </button>
            {mandate && !mandate.revoked && (
              <button
                type="button"
                className="al-btn al-btn-ghost al-btn-sm"
                onClick={onRevokeMandate}
                disabled={locked}
              >
                Revoke
              </button>
            )}
            <button
              type="button"
              className="al-btn al-btn-secondary al-btn-sm"
              onClick={onApproveExactTask}
              disabled={locked || !snapshot}
            >
              Approve exact task
            </button>
          </div>
          <p className="wb-mandate-note">
            Exact task approval binds the selected payee and amount for one
            transfer without expanding the mandate. Review a new payment after
            modifying authority.
          </p>
        </>
      )}
    </div>
  );
}
