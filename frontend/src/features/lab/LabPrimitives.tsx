import type { ReactNode } from "react";

export function Field({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <label className="lab-field">
      <span>{title}</span>
      {children}
    </label>
  );
}

export function Metric({
  title,
  value,
  note,
}: {
  title: string;
  value: ReactNode;
  note?: ReactNode;
}) {
  return (
    <div className="al-metric-cell">
      <span className="al-eyebrow">{title}</span>
      <strong className="al-metric-figure tabular">{value}</strong>
      {note && <small className="al-metric-note">{note}</small>}
    </div>
  );
}
