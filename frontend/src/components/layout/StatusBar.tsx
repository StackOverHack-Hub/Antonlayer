import { useHealth } from "../../state/health";
import { useRouter } from "../../state/router";
import { useShell } from "../../state/shell";

export function StatusBar() {
  const { health, connection } = useHealth();
  const { collectionRequested } = useRouter();
  const { activeSession, activeJobInfo } = useShell();

  const statusText =
    connection === "online"
      ? "Local compute connected"
      : connection === "connecting"
        ? "Connecting to local API"
        : "Local API unavailable";

  return (
    <footer className="al-statusbar" aria-label="System status">
      <div className="al-statusbar-group">
        <span className="al-statusbar-item">
          <span className={`al-status-dot ${connection}`} aria-hidden="true" />
          {statusText}
        </span>
        {health && (
          <span className="al-statusbar-item">
            Model: {health.model_version} · {health.data_scope}
          </span>
        )}
        {collectionRequested && (
          <span className="al-statusbar-item">Collection mode active</span>
        )}
      </div>

      <div className="al-statusbar-group">
        {activeJobInfo && (
          <span className="al-statusbar-item">
            Job running: {activeJobInfo.name} ({activeJobInfo.stage})
          </span>
        )}
        {activeSession && (
          <span className="al-statusbar-item">
            Session {activeSession.sessionId.slice(0, 14)}… ·{" "}
            {activeSession.mode} ({activeSession.setup})
          </span>
        )}
        <span className="al-statusbar-item">Mock bank · fictional funds</span>
      </div>
    </footer>
  );
}
