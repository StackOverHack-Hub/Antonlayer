import type { Job } from "../types/lab";

const inrFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const rupeesFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 2,
});

export function money(minor: number): string {
  return inrFormatter.format(minor / 100);
}

export function rupees(amount: number): string {
  return rupeesFormatter.format(amount);
}

export function amountInPaise(value: string): number | null {
  if (!/^\d+(\.\d{1,2})?$/.test(value)) return null;
  const [whole, fraction = ""] = value.split(".");
  const minor = Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
  return Number.isSafeInteger(minor) && minor > 0 && minor <= 100_000_000
    ? minor
    : null;
}

export function label(value: string): string {
  return value.replaceAll("_", " ");
}

export function decimal(
  n: number | null | undefined,
  places = 3,
): string {
  return n === undefined || n === null ? "—" : n.toFixed(places);
}

export function percent(n: number | null | undefined): string {
  return n === undefined || n === null ? "—" : `${(n * 100).toFixed(1)}%`;
}

export function stamp(): string {
  return Date.now().toString(36);
}

export function activeJob(job: Job): boolean {
  return job.status === "queued" || job.status === "running";
}

export function formatTime(ms: number): string {
  return new Date(ms).toLocaleTimeString("en-IN", { hour12: false });
}

export function formatDateTime(ms: number): string {
  return new Date(ms).toLocaleString("en-IN", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

export function formatRelativeTime(ms: number, now = Date.now()): string {
  const diffSec = Math.max(0, Math.floor((now - ms) / 1000));
  if (diffSec < 60) return `${diffSec}s ago`;
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.floor(diffHr / 24);
  return `${diffDay}d ago`;
}
