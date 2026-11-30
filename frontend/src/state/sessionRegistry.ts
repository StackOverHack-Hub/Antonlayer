import type { SessionMode, SessionSetup, Snapshot } from "../types/bank";

export const ACTIVE_SESSION_KEY = "antonlayer.session";
export const SESSION_REGISTRY_KEY = "antonlayer.sessions.v1";
const MAX_REGISTRY_ITEMS = 20;

export type KnownSessionEntry = {
  session_id: string;
  last_opened_ms: number;
  mode: SessionMode;
  setup: SessionSetup;
};

function readRawRegistry(): KnownSessionEntry[] {
  try {
    const raw = localStorage.getItem(SESSION_REGISTRY_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (item): item is KnownSessionEntry =>
        Boolean(item) &&
        typeof item === "object" &&
        typeof (item as KnownSessionEntry).session_id === "string" &&
        typeof (item as KnownSessionEntry).last_opened_ms === "number" &&
        (item as KnownSessionEntry).setup !== "observed",
    );
  } catch {
    return [];
  }
}

function writeRegistry(entries: KnownSessionEntry[]): void {
  try {
    localStorage.setItem(
      SESSION_REGISTRY_KEY,
      JSON.stringify(entries.slice(0, MAX_REGISTRY_ITEMS)),
    );
  } catch {
    // Ignore storage quota / privacy-mode errors.
  }
}

export function getActiveSessionId(): string | null {
  try {
    return localStorage.getItem(ACTIVE_SESSION_KEY);
  } catch {
    return null;
  }
}

export function setActiveSessionId(sessionId: string): void {
  try {
    localStorage.setItem(ACTIVE_SESSION_KEY, sessionId);
  } catch {
    // Ignore storage errors.
  }
}

export function clearActiveSessionId(ifMatches?: string): void {
  try {
    if (!ifMatches || localStorage.getItem(ACTIVE_SESSION_KEY) === ifMatches) {
      localStorage.removeItem(ACTIVE_SESSION_KEY);
    }
  } catch {
    // Ignore storage errors.
  }
}

export function registerKnownSession(
  snapshot: Snapshot,
  options: { collectionRequested?: boolean } = {},
): void {
  setActiveSessionId(snapshot.session_id);

  // Exclude participant collection sessions from the Overview registry.
  if (options.collectionRequested || snapshot.setup === "observed") {
    return;
  }

  const existing = readRawRegistry().filter(
    (entry) => entry.session_id !== snapshot.session_id,
  );
  const next: KnownSessionEntry = {
    session_id: snapshot.session_id,
    last_opened_ms: Date.now(),
    mode: snapshot.mode,
    setup: snapshot.setup,
  };
  writeRegistry([next, ...existing]);
}

export function listKnownSessionIds(): KnownSessionEntry[] {
  const entries = readRawRegistry();
  const active = getActiveSessionId();
  if (
    active &&
    !entries.some((entry) => entry.session_id === active) &&
    typeof window !== "undefined" &&
    new URLSearchParams(window.location.search).get("collection") !== "1"
  ) {
    return [
      {
        session_id: active,
        last_opened_ms: Date.now(),
        mode: "human",
        setup: "demo",
      },
      ...entries,
    ];
  }
  return entries;
}

export function pruneKnownSession(sessionId: string): void {
  clearActiveSessionId(sessionId);
  const filtered = readRawRegistry().filter(
    (entry) => entry.session_id !== sessionId,
  );
  writeRegistry(filtered);
}
