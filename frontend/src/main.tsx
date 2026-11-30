import { createRoot } from "react-dom/client";
import "@fontsource/dm-sans/300.css";
import "@fontsource/dm-sans/400.css";
import "@fontsource/dm-sans/500.css";
import "@fontsource/dm-sans/600.css";
import "@fontsource/dm-sans/700.css";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-mono/500.css";
import "./styles/tokens.css";
import "./styles/themes.css";
import "./styles/global.css";
import "./styles/layout.css";
import "./styles/workbench.css";
import "./styles/overview.css";
import "./styles/lab.css";
import "./styles/preserved-tools.css";
import { AppShell } from "./components/layout/AppShell";
import { ResearchLabPage } from "./features/lab/ResearchLabPage";
import { OverviewPage } from "./features/overview/OverviewPage";
import { WorkbenchPage } from "./features/workbench/WorkbenchPage";
import { HealthProvider } from "./state/health";
import { RouterProvider, useRouter } from "./state/router";
import { ShellProvider } from "./state/shell";
import { ThemeProvider } from "./state/theme";

function Workspace() {
  const { route, navigate } = useRouter();
  return (
    <AppShell>
      {route.page === "overview" ? (
        <OverviewPage />
      ) : route.page === "workbench" ? (
        <WorkbenchPage />
      ) : (
        <ResearchLabPage
          activeTab={route.tab}
          onNavigateTab={(tab) => navigate({ page: "lab", tab })}
        />
      )}
    </AppShell>
  );
}

createRoot(document.getElementById("root")!).render(
  <ThemeProvider>
    <RouterProvider>
      <HealthProvider>
        <ShellProvider>
          <Workspace />
        </ShellProvider>
      </HealthProvider>
    </RouterProvider>
  </ThemeProvider>,
);
