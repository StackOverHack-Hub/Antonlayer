import { docsOrigin } from "../../api/client";
import { requestJson } from "../../api/client";
import { useHealth } from "../../state/health";
import { useRouter } from "../../state/router";
import { useShell } from "../../state/shell";
import { Icon } from "../shared/Icon";
import { StatusBadge } from "../shared/StatusBadge";
import { ThemeToggle } from "./ThemeToggle";
import { ComputeConnection } from "./ComputeConnection";

const labTitles = {
  collect: "Collect sessions",
  data: "Datasets & splits",
  runs: "Experiments & results",
  jobs: "Job monitor",
};

export function Topbar() {
  const { route, collectionRequested } = useRouter();
  const { health, modelLabel, compute } = useHealth();
  const { openPalette, topbarAction } = useShell();
  const exitLabel = compute?.access_mode === "demo" ? "Exit demo" : "Sign out";

  const isMac =
    typeof navigator !== "undefined" &&
    /mac/i.test(navigator.platform || navigator.userAgent);

  const section =
    route.page === "overview"
      ? { area: "Platform", title: "Overview" }
      : route.page === "workbench"
        ? {
            area: collectionRequested ? "Collection" : "Operations",
            title: "Payment workbench",
          }
        : {
            area: "Research lab",
            title: labTitles[route.tab],
          };

  return (
    <header className="al-topbar">
      <div className="al-breadcrumb">
        <span>{section.area}</span>
        <span className="al-breadcrumb-sep">/</span>
        <strong>{section.title}</strong>
      </div>

      <div className="al-topbar-actions">
        <ComputeConnection />
        {topbarAction}
        <span className="al-topbar-model">
          <StatusBadge tone="neutral">
            {health ? modelLabel(health.data_scope) : "Connecting…"}
          </StatusBadge>
        </span>
        <button
          type="button"
          className="al-cmd-trigger"
          onClick={openPalette}
          aria-label="Open command palette"
          title={`Command palette (${isMac ? "⌘K" : "Ctrl+K"})`}
        >
          <Icon name="search" size={13} />
          <span className="al-cmd-label">Commands</span>
          <kbd className="al-kbd">{isMac ? "⌘K" : "Ctrl+K"}</kbd>
        </button>
        <ThemeToggle />
        {compute?.mode === "local_connector" && (
          <button
            type="button"
            className="al-theme-btn"
            aria-label={exitLabel}
            title={exitLabel}
            onClick={() => {
              void requestJson("/logout", {}).then(() =>
                window.location.assign("/login"),
              );
            }}
          >
            <Icon name="lock" size={14} />
          </button>
        )}
        <a
          className="al-docs-link"
          aria-label="API reference"
          href={`${docsOrigin()}/docs`}
          target="_blank"
          rel="noreferrer"
        >
          <span>API reference</span>
          <Icon name="external" size={13} />
        </a>
      </div>
    </header>
  );
}
