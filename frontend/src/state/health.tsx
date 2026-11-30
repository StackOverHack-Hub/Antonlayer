import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  useRef,
  type ReactNode,
} from "react";
import { workbenchApi } from "../api/workbench";
import type { ComputeStatus, DataScope, HealthStatus } from "../types/bank";
import { requestJson } from "../api/client";

export type ConnectionState = "connecting" | "online" | "offline";

type HealthContextValue = {
  health: HealthStatus | null;
  connection: ConnectionState;
  healthError: string;
  compute: ComputeStatus | null;
  refreshHealth: () => Promise<HealthStatus | null>;
  modelLabel: (scope?: DataScope) => string;
};

const HealthContext = createContext<HealthContextValue | null>(null);

export function HealthProvider({ children }: { children: ReactNode }) {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [connection, setConnection] = useState<ConnectionState>("connecting");
  const [healthError, setHealthError] = useState("");
  const [compute, setCompute] = useState<ComputeStatus | null>(null);
  const refreshing = useRef(false);

  const refreshHealth = useCallback(async () => {
    if (refreshing.current) return null;
    refreshing.current = true;
    try {
      const [healthResult, computeResult] = await Promise.allSettled([
        workbenchApi.getHealth(),
        requestJson<ComputeStatus>("/v1/connection"),
      ]);
      if (computeResult.status === "fulfilled") setCompute(computeResult.value);
      if (healthResult.status === "rejected") throw healthResult.reason;
      const result = healthResult.value;
      setHealth(result);
      setConnection("online");
      setHealthError("");
      return result;
    } catch (cause) {
      setConnection("offline");
      setHealthError(
        cause instanceof Error ? cause.message : "Local API unavailable.",
      );
      return null;
    } finally {
      refreshing.current = false;
    }
  }, []);

  useEffect(() => {
    void refreshHealth();
    const timer = window.setInterval(() => void refreshHealth(), 15000);
    return () => window.clearInterval(timer);
  }, [refreshHealth]);

  const modelLabel = useCallback(
    (scope?: DataScope) => {
      const effective = scope ?? health?.data_scope ?? "rules";
      if (effective === "rules") return "Rules baseline";
      if (effective === "development_mixed") return "Development models";
      return "Observed-data models";
    },
    [health?.data_scope],
  );

  return (
    <HealthContext.Provider
      value={{
        health,
        connection,
        healthError,
        compute,
        refreshHealth,
        modelLabel,
      }}
    >
      {children}
    </HealthContext.Provider>
  );
}

export function useHealth(): HealthContextValue {
  const ctx = useContext(HealthContext);
  if (!ctx) throw new Error("useHealth must be used inside HealthProvider");
  return ctx;
}
