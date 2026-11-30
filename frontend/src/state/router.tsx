import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

export type LabTab = "collect" | "data" | "runs" | "jobs";

export type Route =
  | { page: "overview" }
  | { page: "workbench"; section?: "payment" | "evidence" | "events" }
  | { page: "lab"; tab: LabTab };

function parseHash(hash: string): Route | null {
  const clean = hash.replace(/^#/, "");
  if (clean === "/overview") return { page: "overview" };
  if (clean === "/workbench") return { page: "workbench" };
  if (clean === "payment" || clean === "evidence" || clean === "events") {
    return { page: "workbench", section: clean };
  }
  if (clean === "lab" || clean === "/lab" || clean === "/lab/collect") {
    return { page: "lab", tab: "collect" };
  }
  if (clean === "/lab/data") return { page: "lab", tab: "data" };
  if (clean === "/lab/runs") return { page: "lab", tab: "runs" };
  if (clean === "/lab/jobs") return { page: "lab", tab: "jobs" };
  return null;
}

export function routeToHash(route: Route): string {
  if (route.page === "overview") return "#/overview";
  if (route.page === "workbench") return "#/workbench";
  return `#/lab/${route.tab}`;
}

function resolveRouteFromLocation(): Route {
  const params = new URLSearchParams(window.location.search);
  const collectionRequested = params.get("collection") === "1";
  if (collectionRequested) {
    return { page: "workbench" };
  }
  const fromHash = parseHash(window.location.hash);
  if (fromHash) return fromHash;
  if (params.get("session")) {
    return { page: "workbench" };
  }
  return { page: "overview" };
}

type RouterContextValue = {
  route: Route;
  collectionRequested: boolean;
  requestedSessionId: string | null;
  clearRequestedSession: () => void;
  navigate: (route: Route) => void;
};

const RouterContext = createContext<RouterContextValue | null>(null);

export function RouterProvider({ children }: { children: ReactNode }) {
  const [route, setRoute] = useState<Route>(resolveRouteFromLocation);
  const [requestedSessionId, setRequestedSessionId] = useState<string | null>(
    () => new URLSearchParams(window.location.search).get("session"),
  );

  const collectionRequested = useMemo(
    () => new URLSearchParams(window.location.search).get("collection") === "1",
    [],
  );

  const clearRequestedSession = useCallback(() => {
    if (collectionRequested) return;
    setRequestedSessionId(null);
    const params = new URLSearchParams(window.location.search);
    if (params.has("session")) {
      params.delete("session");
      const query = params.toString();
      const nextUrl = `${window.location.pathname}${query ? `?${query}` : ""}${window.location.hash}`;
      window.history.replaceState(null, "", nextUrl);
    }
  }, [collectionRequested]);

  useEffect(() => {
    const onHashChange = () => {
      setRoute(resolveRouteFromLocation());
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    if (route.page === "workbench" && route.section) {
      const target = document.getElementById(route.section);
      if (target) target.scrollIntoView();
    } else {
      window.scrollTo(0, 0);
    }
  }, [route]);

  const navigate = useCallback(
    (next: Route) => {
      if (collectionRequested && next.page !== "workbench") {
        return;
      }
      const nextHash = routeToHash(next);
      if (window.location.hash !== nextHash) {
        window.location.hash = nextHash;
      } else {
        setRoute(next);
      }
    },
    [collectionRequested],
  );

  return (
    <RouterContext.Provider
      value={{
        route,
        collectionRequested,
        requestedSessionId,
        clearRequestedSession,
        navigate,
      }}
    >
      {children}
    </RouterContext.Provider>
  );
}

export function useRouter(): RouterContextValue {
  const ctx = useContext(RouterContext);
  if (!ctx) throw new Error("useRouter must be used inside RouterProvider");
  return ctx;
}
