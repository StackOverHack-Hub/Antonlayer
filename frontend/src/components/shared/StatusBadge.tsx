import type { ReactNode } from "react";

export type BadgeTone =
  | "neutral"
  | "allow"
  | "step_up"
  | "hold"
  | "block"
  | "good"
  | "warn"
  | "bad";

export function StatusBadge({
  tone = "neutral",
  children,
  className = "",
}: {
  tone?: BadgeTone;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span className={`al-badge ${tone} ${className}`.trim()}>{children}</span>
  );
}
