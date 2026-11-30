import type { ReactNode } from "react";
import { StatusBadge } from "../../components/shared/StatusBadge";

export function Tag({
  children,
  tone = "",
}: {
  children: ReactNode;
  tone?: string;
}) {
  const status =
    tone === "good" || tone === "warn" || tone === "bad" ? tone : "neutral";
  return <StatusBadge tone={status}>{children}</StatusBadge>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="al-empty">{children}</div>;
}
