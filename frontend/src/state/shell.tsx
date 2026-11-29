import {
  createContext,
  useCallback,
  useContext,
  useState,
  type ReactNode,
} from "react";
import type { Scenario, SessionMode, SessionSetup } from "../types/bank";

export type ActiveSessionStatus = {
  sessionId: string;
  mode: SessionMode;
  setup: SessionSetup;
};

export type ActiveJobStatus = {
  id: string;
  name: string;
  stage: string;
};

export type WorkbenchPaletteActions = {
  canMutate: boolean;
  onNewSession?: () => void;
  onRunScenario?: (scenario: Scenario) => void;
  onExportEvents?: () => void;
};

type ShellContextValue = {
  activeSession: ActiveSessionStatus | null;
  setActiveSession: (session: ActiveSessionStatus | null) => void;
  activeJobInfo: ActiveJobStatus | null;
  setActiveJobInfo: (job: ActiveJobStatus | null) => void;
  workbenchActions: WorkbenchPaletteActions;
  setWorkbenchActions: (actions: WorkbenchPaletteActions) => void;
  topbarAction: ReactNode;
  setTopbarAction: (node: ReactNode) => void;
  paletteOpen: boolean;
  openPalette: () => void;
  closePalette: () => void;
};

const ShellContext = createContext<ShellContextValue | null>(null);

export function ShellProvider({ children }: { children: ReactNode }) {
  const [activeSession, setActiveSession] =
    useState<ActiveSessionStatus | null>(null);
  const [activeJobInfo, setActiveJobInfo] = useState<ActiveJobStatus | null>(
    null,
  );
  const [workbenchActions, setWorkbenchActions] =
    useState<WorkbenchPaletteActions>({ canMutate: false });
  const [topbarAction, setTopbarAction] = useState<ReactNode>(null);
  const [paletteOpen, setPaletteOpen] = useState(false);

  const openPalette = useCallback(() => setPaletteOpen(true), []);
  const closePalette = useCallback(() => setPaletteOpen(false), []);

  return (
    <ShellContext.Provider
      value={{
        activeSession,
        setActiveSession,
        activeJobInfo,
        setActiveJobInfo,
        workbenchActions,
        setWorkbenchActions,
        topbarAction,
        setTopbarAction,
        paletteOpen,
        openPalette,
        closePalette,
      }}
    >
      {children}
    </ShellContext.Provider>
  );
}

export function useShell(): ShellContextValue {
  const ctx = useContext(ShellContext);
  if (!ctx) throw new Error("useShell must be used inside ShellProvider");
  return ctx;
}
