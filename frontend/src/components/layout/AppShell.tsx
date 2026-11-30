import { useState, type ReactNode } from "react";
import { CommandPalette } from "./CommandPalette";
import { Sidebar } from "./Sidebar";
import { StatusBar } from "./StatusBar";
import { Topbar } from "./Topbar";
import { ComputeConnectionBanner } from "./ComputeConnection";

const SIDEBAR_STORAGE_KEY = "antonlayer.sidebarCollapsed";

function readSidebarPreference(): boolean {
  try {
    return localStorage.getItem(SIDEBAR_STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

export function AppShell({ children }: { children: ReactNode }) {
  const [collapsed, setCollapsed] = useState(readSidebarPreference);

  function toggleCollapsed() {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(SIDEBAR_STORAGE_KEY, next ? "1" : "0");
      } catch {
        // Ignore storage errors.
      }
      return next;
    });
  }

  return (
    <div className={`al-shell ${collapsed ? "collapsed" : ""}`}>
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>
      <Sidebar collapsed={collapsed} onToggleCollapse={toggleCollapsed} />
      <div className="al-main-column">
        <Topbar />
        <main id="main-content" className="al-main-content">
          <ComputeConnectionBanner />
          {children}
        </main>
        <StatusBar />
      </div>
      <CommandPalette
        sidebarCollapsed={collapsed}
        onToggleSidebar={toggleCollapsed}
      />
    </div>
  );
}
