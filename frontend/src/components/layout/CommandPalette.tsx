import { useEffect, useMemo, useRef, useState } from "react";
import { docsOrigin } from "../../api/client";
import { useRouter } from "../../state/router";
import { useShell } from "../../state/shell";
import { useTheme } from "../../state/theme";
import { Icon, type IconName } from "../shared/Icon";

type CommandItem = {
  id: string;
  group: string;
  label: string;
  hint?: string;
  icon: IconName;
  run: () => void;
};

export function CommandPalette({
  sidebarCollapsed,
  onToggleSidebar,
}: {
  sidebarCollapsed: boolean;
  onToggleSidebar: () => void;
}) {
  const { route, collectionRequested, navigate } = useRouter();
  const { theme, toggleTheme } = useTheme();
  const { paletteOpen, openPalette, closePalette, workbenchActions } =
    useShell();
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const returnFocusRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (
        (event.metaKey || event.ctrlKey) &&
        !event.altKey &&
        event.key.toLowerCase() === "k"
      ) {
        event.preventDefault();
        if (paletteOpen) {
          closePalette();
        } else {
          returnFocusRef.current =
            document.activeElement instanceof HTMLElement
              ? document.activeElement
              : null;
          openPalette();
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [paletteOpen, openPalette, closePalette]);

  useEffect(() => {
    if (paletteOpen) {
      setQuery("");
      setSelectedIndex(0);
      requestAnimationFrame(() => inputRef.current?.focus());
    } else if (returnFocusRef.current) {
      returnFocusRef.current.focus();
      returnFocusRef.current = null;
    }
  }, [paletteOpen]);

  const commands = useMemo<CommandItem[]>(() => {
    const list: CommandItem[] = [];

    if (!collectionRequested) {
      list.push(
        {
          id: "nav-overview",
          group: "Navigation",
          label: "Go to Overview",
          hint: "#/overview",
          icon: "overview",
          run: () => navigate({ page: "overview" }),
        },
        {
          id: "nav-workbench",
          group: "Navigation",
          label: "Open Payment Workbench",
          hint: "#/workbench",
          icon: "workbench",
          run: () => navigate({ page: "workbench" }),
        },
        {
          id: "nav-collect",
          group: "Research Lab",
          label: "Open Collect",
          hint: "#/lab/collect",
          icon: "collect",
          run: () => navigate({ page: "lab", tab: "collect" }),
        },
        {
          id: "nav-data",
          group: "Research Lab",
          label: "Open Datasets",
          hint: "#/lab/data",
          icon: "data",
          run: () => navigate({ page: "lab", tab: "data" }),
        },
        {
          id: "nav-runs",
          group: "Research Lab",
          label: "Open Experiments",
          hint: "#/lab/runs",
          icon: "runs",
          run: () => navigate({ page: "lab", tab: "runs" }),
        },
        {
          id: "nav-jobs",
          group: "Research Lab",
          label: "Open Job Monitor",
          hint: "#/lab/jobs",
          icon: "jobs",
          run: () => navigate({ page: "lab", tab: "jobs" }),
        },
      );
    }

    if (
      !collectionRequested &&
      route.page === "workbench" &&
      workbenchActions.canMutate
    ) {
      if (workbenchActions.onNewSession) {
        list.push({
          id: "wb-new-session",
          group: "Workbench",
          label: "Start a new manual session",
          icon: "plus",
          run: workbenchActions.onNewSession,
        });
      }
      if (workbenchActions.onRunScenario) {
        const runScenario = workbenchActions.onRunScenario;
        list.push(
          {
            id: "wb-human",
            group: "Scenarios",
            label: "Load Human payment scenario",
            icon: "user",
            run: () => runScenario("human"),
          },
          {
            id: "wb-legit-agent",
            group: "Scenarios",
            label: "Load Authorized agent scenario",
            icon: "shield",
            run: () => runScenario("legitimate-agent"),
          },
          {
            id: "wb-malicious-agent",
            group: "Scenarios",
            label: "Load Compromised agent scenario",
            icon: "alert",
            run: () => runScenario("malicious-agent"),
          },
        );
      }
    }

    if (route.page === "workbench" && workbenchActions.onExportEvents) {
      list.push({
        id: "wb-export",
        group: "Workbench",
        label: "Export session events JSON",
        icon: "download",
        run: workbenchActions.onExportEvents,
      });
    }

    list.push(
      {
        id: "pref-theme",
        group: "Workspace",
        label: `Switch to ${theme === "light" ? "dark" : "light"} theme`,
        icon: theme === "light" ? "moon" : "sun",
        run: toggleTheme,
      },
      {
        id: "pref-sidebar",
        group: "Workspace",
        label: sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar",
        icon: "sidebar",
        run: onToggleSidebar,
      },
      {
        id: "ext-docs",
        group: "Reference",
        label: "Open FastAPI reference",
        hint: "/docs",
        icon: "external",
        run: () => window.open(`${docsOrigin()}/docs`, "_blank", "noreferrer"),
      },
    );

    return list;
  }, [
    collectionRequested,
    route.page,
    workbenchActions,
    theme,
    toggleTheme,
    sidebarCollapsed,
    onToggleSidebar,
    navigate,
  ]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return commands;
    return commands.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.group.toLowerCase().includes(q) ||
        (item.hint?.toLowerCase().includes(q) ?? false),
    );
  }, [commands, query]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  if (!paletteOpen) return null;

  function executeCommand(item: CommandItem) {
    closePalette();
    item.run();
  }

  return (
    <div
      className="al-palette-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) closePalette();
      }}
    >
      <div
        className="al-palette"
        role="dialog"
        aria-modal="true"
        aria-label="Command palette"
        onKeyDown={(event) => {
          if (event.key === "Escape") {
            event.preventDefault();
            closePalette();
          } else if (event.key === "ArrowDown") {
            event.preventDefault();
            setSelectedIndex((idx) =>
              filtered.length ? (idx + 1) % filtered.length : 0,
            );
          } else if (event.key === "ArrowUp") {
            event.preventDefault();
            setSelectedIndex((idx) =>
              filtered.length
                ? (idx - 1 + filtered.length) % filtered.length
                : 0,
            );
          } else if (event.key === "Enter" && filtered[selectedIndex]) {
            event.preventDefault();
            executeCommand(filtered[selectedIndex]);
          }
        }}
      >
        <div className="al-palette-input-wrap">
          <Icon name="search" size={16} />
          <input
            ref={inputRef}
            className="al-palette-input"
            placeholder="Type a command or destination…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Search commands"
          />
          <button
            type="button"
            className="al-btn al-btn-ghost al-btn-sm"
            onClick={closePalette}
          >
            Esc
          </button>
        </div>

        <div className="al-palette-list" role="listbox">
          {filtered.length === 0 ? (
            <div className="al-empty">
              <p>No matching commands.</p>
            </div>
          ) : (
            filtered.map((item, idx) => {
              const showGroup =
                idx === 0 || filtered[idx - 1].group !== item.group;
              return (
                <div key={item.id}>
                  {showGroup && (
                    <div className="al-palette-group">{item.group}</div>
                  )}
                  <button
                    type="button"
                    role="option"
                    aria-selected={idx === selectedIndex}
                    className={`al-palette-item ${idx === selectedIndex ? "selected" : ""}`}
                    onMouseEnter={() => setSelectedIndex(idx)}
                    onClick={() => executeCommand(item)}
                  >
                    <span className="al-palette-item-left">
                      <Icon name={item.icon} size={15} />
                      <span>{item.label}</span>
                    </span>
                    {item.hint && (
                      <span className="mono" style={{ fontSize: "11px" }}>
                        {item.hint}
                      </span>
                    )}
                  </button>
                </div>
              );
            })
          )}
        </div>

        <div className="al-palette-footer">
          <span>↑↓ Navigate · ↵ Run</span>
          <span>Esc Close</span>
        </div>
      </div>
    </div>
  );
}
