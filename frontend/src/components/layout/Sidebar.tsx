import { useRouter, type Route } from "../../state/router";
import { useShell } from "../../state/shell";
import { BrandMark } from "../shared/BrandMark";
import { Icon, type IconName } from "../shared/Icon";

type NavItem = {
  id: string;
  label: string;
  icon: IconName;
  route: Route;
  badge?: boolean;
};

function isRouteActive(current: Route, target: Route): boolean {
  if (current.page !== target.page) return false;
  if (current.page === "lab" && target.page === "lab") {
    return current.tab === target.tab;
  }
  return true;
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
}: {
  collapsed: boolean;
  onToggleCollapse: () => void;
}) {
  const { route, collectionRequested, navigate } = useRouter();
  const { activeSession, activeJobInfo } = useShell();

  const platformItems: NavItem[] = [
    {
      id: "overview",
      label: "Overview",
      icon: "overview",
      route: { page: "overview" },
    },
    {
      id: "workbench",
      label: "Payment workbench",
      icon: "workbench",
      route: { page: "workbench" },
    },
  ];

  const labItems: NavItem[] = [
    {
      id: "collect",
      label: "Collect",
      icon: "collect",
      route: { page: "lab", tab: "collect" },
    },
    {
      id: "data",
      label: "Datasets",
      icon: "data",
      route: { page: "lab", tab: "data" },
    },
    {
      id: "runs",
      label: "Experiments",
      icon: "runs",
      route: { page: "lab", tab: "runs" },
    },
    {
      id: "jobs",
      label: "Job monitor",
      icon: "jobs",
      route: { page: "lab", tab: "jobs" },
      badge: Boolean(activeJobInfo),
    },
  ];

  function renderNavGroup(title: string, items: NavItem[]) {
    return (
      <div className="al-nav-group">
        <div className="al-nav-group-label">{title}</div>
        <div className="al-nav-list">
          {items.map((item) => {
            const active = isRouteActive(route, item.route);
            const disabled =
              collectionRequested && item.route.page !== "workbench";
            return (
              <button
                key={item.id}
                type="button"
                className={`al-nav-link ${active ? "active" : ""}`}
                onClick={() => navigate(item.route)}
                disabled={disabled}
                aria-current={active ? "page" : undefined}
                aria-label={item.label}
                title={
                  disabled
                    ? `${item.label} (disabled during collection)`
                    : collapsed
                      ? item.label
                      : undefined
                }
              >
                <Icon name={item.icon} size={16} />
                <span className={collapsed ? "sr-only" : "al-nav-label"}>
                  {item.label}
                </span>
                {item.badge && !collapsed && (
                  <span
                    className="al-nav-badge"
                    aria-label="Active background job"
                  />
                )}
              </button>
            );
          })}
        </div>
      </div>
    );
  }

  return (
    <aside className="al-sidebar" aria-label="Primary navigation">
      <div className="al-sidebar-top">
        <a
          href={collectionRequested ? "#/workbench" : "#/overview"}
          onClick={(e) => {
            e.preventDefault();
            navigate(
              collectionRequested
                ? { page: "workbench" }
                : { page: "overview" },
            );
          }}
          aria-label="Antonlayer home"
        >
          <BrandMark collapsed={collapsed} />
        </a>
        <button
          type="button"
          className="al-collapse-btn"
          onClick={onToggleCollapse}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-expanded={!collapsed}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          <Icon name="sidebar" size={14} />
        </button>
      </div>

      {!collapsed && (
        <div className="al-workspace-label">
          <span className="al-workspace-symbol">
            <Icon name="shield" size={15} />
          </span>
          <div>
            <strong>Trust workspace</strong>
            <small>Local research environment</small>
          </div>
        </div>
      )}

      <nav className="al-sidebar-nav" aria-label="Workspace routes">
        {renderNavGroup("Operations", platformItems)}
        {renderNavGroup("Research lab", labItems)}
      </nav>

      {!collapsed && (
        <div className="al-sidebar-footer">
          {activeSession ? (
            <div className="al-sidebar-session">
              <div className="al-sidebar-session-label">
                <span>
                  {activeSession.setup === "observed"
                    ? "OBSERVED"
                    : activeSession.mode.toUpperCase()}
                </span>
                <span>LOCAL BANK</span>
              </div>
              <div
                className="al-sidebar-session-id"
                title={activeSession.sessionId}
              >
                {activeSession.sessionId}
              </div>
            </div>
          ) : (
            <div className="al-sidebar-session">
              <div className="al-sidebar-session-label">
                <span>MOCK BANK</span>
                <span>v0.1</span>
              </div>
              <div className="al-sidebar-session-id">
                Fictional funds · local CPU
              </div>
            </div>
          )}
        </div>
      )}
    </aside>
  );
}
