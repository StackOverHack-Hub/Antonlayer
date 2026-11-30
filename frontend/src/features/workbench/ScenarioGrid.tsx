import type { Scenario } from "../../types/bank";

export type ScenarioConfig = {
  id: Scenario;
  number: string;
  name: string;
  description: string;
  tag: string;
};

export const SCENARIOS: ScenarioConfig[] = [
  {
    id: "human",
    number: "01",
    name: "Human payment",
    description: "Direct browser session paying a known utility.",
    tag: "Browser · Direct",
  },
  {
    id: "legitimate-agent",
    number: "02",
    name: "Authorized agent",
    description: "Signed agent request within mandate scope.",
    tag: "Mandate · Scoped",
  },
  {
    id: "malicious-agent",
    number: "03",
    name: "Compromised agent",
    description: "Verified agent redirects funds to an unapproved payee.",
    tag: "Redirect · Blocked",
  },
];

function ScenarioIllustration({ id }: { id: Scenario }) {
  if (id === "human") {
    return (
      <svg
        width="56"
        height="36"
        viewBox="0 0 56 36"
        fill="none"
        aria-hidden="true"
      >
        <path
          d="M4 25c6 0 7-13 12-13s6 15 11 15 6-18 11-18 7 14 14 14"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
        />
        <circle cx="38" cy="9" r="2.5" fill="currentColor" />
      </svg>
    );
  }
  if (id === "legitimate-agent") {
    return (
      <svg
        width="56"
        height="36"
        viewBox="0 0 56 36"
        fill="none"
        aria-hidden="true"
      >
        <circle
          cx="28"
          cy="18"
          r="13"
          stroke="currentColor"
          strokeOpacity="0.28"
          strokeDasharray="3 3"
        />
        <path
          d="m28 8 8 3v5.5c0 5-8 8.8-8 8.8s-8-3.8-8-8.8V11l8-3Z"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinejoin="round"
        />
        <path
          d="m24.8 16.8 2.2 2.2 4.3-4.3"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  }
  return (
    <svg
      width="56"
      height="36"
      viewBox="0 0 56 36"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M8 25h17l7-14h16"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M25 25h18"
        stroke="currentColor"
        strokeOpacity="0.3"
        strokeWidth="1.4"
        strokeDasharray="3 3"
        strokeLinecap="round"
      />
      <circle cx="48" cy="11" r="3" fill="currentColor" />
    </svg>
  );
}

export function ScenarioGrid({
  selected,
  disabled,
  onSelect,
}: {
  selected: Scenario | null;
  disabled: boolean;
  onSelect: (id: Scenario) => void;
}) {
  return (
    <section aria-labelledby="scenario-heading">
      <div className="al-section-band" style={{ marginBottom: "14px" }}>
        <h2 id="scenario-heading">Explore a scenario</h2>
        <span className="al-eyebrow">Synthetic demo fixtures</span>
      </div>
      <div className="wb-scenario-grid">
        {SCENARIOS.map((item) => {
          const isSelected = selected === item.id;
          return (
            <button
              key={item.id}
              type="button"
              className={`wb-scenario-card ${isSelected ? "selected" : ""} ${item.id === "malicious-agent" ? "malicious" : ""}`}
              onClick={() => onSelect(item.id)}
              disabled={disabled}
              aria-pressed={isSelected}
            >
              <div className="wb-scenario-visual">
                <span className="wb-scenario-num">{item.number}</span>
                <ScenarioIllustration id={item.id} />
                <span className="wb-scenario-tag">{item.tag}</span>
              </div>
              <div className="wb-scenario-copy">
                <strong>{item.name}</strong>
                <small>{item.description}</small>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}
