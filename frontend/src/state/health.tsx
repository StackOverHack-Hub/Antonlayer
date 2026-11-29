import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { workbenchApi } from "../api/workbench";
import type { DataScope, HealthStatus } from "../types/bank";

export type ConnectionState = "connecting" | "online" | "offline";

type HealthContextValue = {
  health: HealthStatus | null;
  connection: ConnectionState;
  healthError: string;
  refreshHealth: () => Promise<HealthStatus | null>;
  modelLabel: (scope?: DataScope) => string;
};

const HealthContext = createContext<HealthContextValue | null>(null);

export function HealthProvider({ children }: { children: ReactNode }) {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [connection, setConnection] = useState<ConnectionState>("connecting");
  const [healthError, setHealthError] = useState("");

  const refreshHealth = useCallback(async () => {
    try {
      const result = await workbenchApi.getHealth();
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
    }
  }, []);

  useEffect(() => {
    void refreshHealth();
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
