import { useHealth } from "../../state/health";
import { Icon } from "../shared/Icon";

export function ComputeConnection() {
  const { compute, connection, healthError, refreshHealth } = useHealth();
  const online = connection === "online";
  return (
    <details className="al-compute">
      <summary aria-label={`Local compute ${online ? "online" : "offline"}`}>
        <span className={`al-status-dot ${online ? "online" : "offline"}`} />
        <span>Local compute</span>
        <Icon name="chevron-down" size={11} />
      </summary>
      <div className="al-compute-popover">
        <span className="al-eyebrow">COMPUTE CONNECTION</span>
        <h3>{compute?.worker_label ?? "Local research workstation"}</h3>
        <p>
          {online
            ? "Connected. Collection, training, evaluation, and model inference run on your local machine."
            : "Waiting for your workstation. The connector reconnects automatically when the machine is available."}
        </p>
        <dl>
          <div>
            <dt>Execution</dt>
            <dd>Local machine</dd>
          </div>
          <div>
            <dt>Application</dt>
            <dd>Full functionality</dd>
          </div>
          <div>
            <dt>Connection</dt>
            <dd>{online ? "Online" : "Offline"}</dd>
          </div>
        </dl>
        {!online && healthError && (
          <p className="al-compute-error">{healthError}</p>
        )}
        <button
          className="al-btn al-btn-secondary al-btn-sm"
          onClick={() => void refreshHealth()}
        >
          <Icon name="refresh" size={12} />
          Check connection
        </button>
      </div>
    </details>
  );
}

export function ComputeConnectionBanner() {
  const { compute, connection } = useHealth();
  if (compute?.mode !== "local_connector" || connection === "online")
    return null;
  return (
    <div className="wb-notice" role="status" style={{ marginBottom: 24 }}>
      <Icon name="alert" size={16} />
      <span>
        <strong>Local compute is offline.</strong> Keep your workstation and
        connector running to use the application. Collection, training,
        datasets, and model inference stay on that machine.
      </span>
    </div>
  );
}
