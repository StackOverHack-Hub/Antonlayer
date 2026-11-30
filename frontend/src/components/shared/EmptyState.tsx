import type { ReactNode } from "react";

export type EmptyIllustration =
  "decision" | "sessions" | "events" | "data" | "runs" | "jobs";

function Illustration({ kind }: { kind: EmptyIllustration }) {
  if (kind === "decision") {
    return (
      <svg
        width="72"
        height="72"
        viewBox="0 0 72 72"
        fill="none"
        aria-hidden="true"
      >
        <circle
          cx="36"
          cy="36"
          r="31"
          stroke="currentColor"
          strokeOpacity="0.2"
          strokeDasharray="3 4"
        />
        <circle
          cx="36"
          cy="36"
          r="22"
          fill="currentColor"
          fillOpacity="0.06"
          stroke="currentColor"
          strokeOpacity="0.32"
        />
        <path
          d="M36 22l11 4.2v8.2c0 7.1-11 12.6-11 12.6s-11-5.5-11-12.6v-8.2L36 22Z"
          stroke="currentColor"
          strokeWidth="1.7"
          strokeLinejoin="round"
        />
        <path
          d="M31.5 34.5 34.8 37.8 41 31.2"
          stroke="currentColor"
          strokeWidth="1.7"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  }
  if (kind === "sessions") {
    return (
      <svg
        width="72"
        height="72"
        viewBox="0 0 72 72"
        fill="none"
        aria-hidden="true"
      >
        <rect
          x="12"
          y="18"
          width="48"
          height="36"
          rx="6"
          fill="currentColor"
          fillOpacity="0.05"
          stroke="currentColor"
          strokeOpacity="0.28"
        />
        <path d="M12 29h48" stroke="currentColor" strokeOpacity="0.24" />
        <circle
          cx="22"
          cy="23.5"
          r="1.5"
          fill="currentColor"
          fillOpacity="0.5"
        />
        <circle
          cx="28"
          cy="23.5"
          r="1.5"
          fill="currentColor"
          fillOpacity="0.35"
        />
        <path
          d="M22 38h18M22 44h28"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeOpacity="0.55"
        />
      </svg>
    );
  }
  if (kind === "runs") {
    return (
      <svg
        width="72"
        height="72"
        viewBox="0 0 72 72"
        fill="none"
        aria-hidden="true"
      >
        <path
          d="M16 52V20M16 52h40"
          stroke="currentColor"
          strokeOpacity="0.3"
          strokeWidth="1.5"
          strokeLinecap="round"
        />
        <path
          d="M22 44l10-10 8 6 14-16"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle
          cx="54"
          cy="24"
          r="3"
          fill="currentColor"
          fillOpacity="0.25"
          stroke="currentColor"
          strokeWidth="1.5"
        />
      </svg>
    );
  }
  return (
    <svg
      width="72"
      height="72"
      viewBox="0 0 72 72"
      fill="none"
      aria-hidden="true"
    >
      <rect
        x="14"
        y="16"
        width="44"
        height="40"
        rx="7"
        fill="currentColor"
        fillOpacity="0.05"
        stroke="currentColor"
        strokeOpacity="0.25"
      />
      <path
        d="M24 29h24M24 37h16M24 45h20"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeOpacity="0.55"
      />
    </svg>
  );
}

export function EmptyState({
  illustration = "data",
  title,
  description,
  checks,
  action,
}: {
  illustration?: EmptyIllustration;
  title: string;
  description: string;
  checks?: string[];
  action?: ReactNode;
}) {
  return (
    <div className="al-empty">
      <div className="al-empty-art">
        <Illustration kind={illustration} />
      </div>
      <h3>{title}</h3>
      <p>{description}</p>
      {checks && checks.length > 0 && (
        <div className="al-empty-checks">
          {checks.map((item) => (
            <span key={item}>{item}</span>
          ))}
        </div>
      )}
      {action}
    </div>
  );
}
