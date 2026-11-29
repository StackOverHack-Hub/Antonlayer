import { Icon } from "../../components/shared/Icon";
import type { Snapshot } from "../../types/bank";
import { money } from "../../utils/format";

export function AccountCard({ snapshot }: { snapshot: Snapshot | null }) {
  return (
    <div className="wb-account-card">
      <svg
        className="wb-account-grid-art"
        viewBox="0 0 320 140"
        preserveAspectRatio="none"
        fill="none"
        aria-hidden="true"
      >
        <defs>
          <pattern
            id="wb-card-grid"
            width="24"
            height="24"
            patternUnits="userSpaceOnUse"
          >
            <path
              d="M24 0H0V24"
              stroke="rgba(216,237,170,0.045)"
              strokeWidth="1"
            />
          </pattern>
        </defs>
        <rect width="320" height="140" fill="url(#wb-card-grid)" />
        <polygon
          points="210,0 320,0 320,140 165,140"
          fill="rgba(7, 20, 16, 0.42)"
        />
        <circle
          cx="278"
          cy="24"
          r="72"
          stroke="rgba(216,237,170,0.1)"
          strokeDasharray="3 4"
        />
        <circle cx="278" cy="24" r="46" stroke="rgba(216,237,170,0.16)" />
        <circle cx="278" cy="24" r="22" stroke="rgba(216,237,170,0.12)" />
        <circle cx="278" cy="24" r="2.5" fill="rgba(216,237,170,0.34)" />
        <path
          d="M0 112H320"
          stroke="rgba(216,237,170,0.1)"
          strokeDasharray="2 4"
        />
      </svg>

      <div className="wb-account-top">
        <div>
          <span className="wb-account-label">SANDBOX CURRENT ACCOUNT</span>
          <span className="wb-account-num">
            AX ···· 0428
            <span className="wb-account-currency">INR</span>
          </span>
        </div>

        <div className="wb-account-chip" aria-hidden="true">
          <svg width="28" height="20" viewBox="0 0 28 20" fill="none">
            <rect
              x="0.75"
              y="0.75"
              width="26.5"
              height="18.5"
              rx="3.25"
              stroke="rgba(216, 237, 170, 0.45)"
              strokeWidth="1.2"
            />
            <path
              d="M9.5 1v18M18.5 1v18M1 10h8.5M18.5 10H27"
              stroke="rgba(216, 237, 170, 0.28)"
            />
          </svg>
        </div>
      </div>

      <div className="wb-account-balance-row">
        <div>
          <span>Available balance</span>
          <strong data-testid="balance" className="tabular">
            {snapshot ? money(snapshot.balance_minor) : "Connecting…"}
          </strong>
        </div>
        {snapshot && (
          <div className="wb-account-meta">
            <Icon name="shield" size={14} />
            <span>
              {snapshot.setup === "observed" ? "OBSERVED" : "DEMO"} · v
              {snapshot.version}
            </span>
          </div>
        )}
      </div>
    </div>
  );
}
