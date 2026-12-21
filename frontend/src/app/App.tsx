import { useEffect, useState } from "react";
import { BriefsWorkspace } from "../features/briefs/BriefsWorkspace";
import { LandingPage } from "../features/landing/LandingPage";
import { AuthPage } from "../features/auth/AuthPage";
import { authApi, authEnabled, clearSession, getToken, getUserEmail } from "../features/auth/auth";
import { WorkspacePage } from "../features/workspace/WorkspacePage";

type View = "landing" | "auth" | "briefs" | "brief-workspace" | "workspace";

export function App() {
  const [view, setView] = useState<View>(() => initialView());
  const [runId, setRunId] = useState<string | undefined>(() => initialRunId());
  const [projectId, setProjectId] = useState<string | undefined>(() => initialProjectId());
  const [userEmail, setUserEmail] = useState<string | undefined>(() => getUserEmail());

  useEffect(() => {
    canonicalizeLegacyUrl();
    const handlePopState = () => {
      canonicalizeLegacyUrl();
      setView(initialView());
      setRunId(initialRunId());
      setProjectId(initialProjectId());
    };
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  function navigate(nextView: Exclude<View, "workspace">, id?: string) {
    const nextRunId = id ?? (["landing", "auth", "briefs"].includes(nextView) ? undefined : runId);
    setRunId(nextRunId);
    setProjectId(undefined);
    setView(nextView);
    window.history.pushState({}, "", pathFor(nextView, nextRunId));
  }

  function openWorkspace(nextProjectId?: string, options?: { replace?: boolean }) {
    setProjectId(nextProjectId);
    setView("workspace");
    const url = pathFor("workspace", nextProjectId);
    if (options?.replace) {
      window.history.replaceState({}, "", url);
    } else {
      window.history.pushState({}, "", url);
    }
  }

  function handleAuthenticated(email: string) {
    setUserEmail(email);
    if (view === "auth" || view === "landing") {
      const path = currentPath();
      if (path === "/briefs" || path.startsWith("/briefs/") || path === "/runs" || path.startsWith("/runs/")) {
        const nextRunId = initialRunId();
        if (nextRunId && path !== "/runs/new") navigate("brief-workspace", nextRunId);
        else navigate("briefs");
      } else {
        openWorkspace(initialProjectId());
      }
    }
  }

  function handleLogout() {
    clearSession();
    setUserEmail(undefined);
    navigate("landing");
  }

  if (view === "landing") return <LandingPage onOpenApp={() => openWorkspace()} />;

  if (view === "auth") {
    return <AuthPage api={authApi} onAuthenticated={handleAuthenticated} onBack={() => navigate("landing")} />;
  }

  // Workspace views require a signed-in session when the real API is configured.
  if (authEnabled && !getToken()) {
    return <AuthPage api={authApi} onAuthenticated={handleAuthenticated} onBack={() => navigate("landing")} />;
  }

  if (view === "workspace") {
    return (
      <WorkspacePage
        projectId={projectId}
        userEmail={userEmail}
        onNavigateProject={(nextProjectId, options) => openWorkspace(nextProjectId, options)}
        onLogout={handleLogout}
        onOpenBriefs={() => navigate("briefs")}
      />
    );
  }

  return (
    <BriefsWorkspace
      runId={view === "brief-workspace" ? runId : undefined}
      userEmail={userEmail}
      onLogout={handleLogout}
      onOpenBriefs={() => navigate("briefs")}
      onOpenBrief={(id) => navigate("brief-workspace", id)}
      onOpenWorkspace={() => openWorkspace()}
    />
  );
}

function pathFor(view: View, id?: string) {
  if (view === "landing") return "/";
  if (view === "auth") return "/auth";
  if (view === "workspace") return id ? `/workspace/${encodeURIComponent(id)}` : "/workspace";
  if (view === "brief-workspace" && id) return `/briefs/${id}`;
  return "/briefs";
}

function initialView(): View {
  const path = currentPath();
  if (path === "/auth") return "auth";
  if (path === "/workspace" || /^\/workspace\/[^/]+$/.test(path)) return "workspace";
  if (path === "/briefs" || path === "/runs" || path === "/runs/new") return "briefs";
  if (/^\/briefs\/[^/]+$/.test(path)) return "brief-workspace";
  if (path.startsWith("/runs/")) return "brief-workspace";
  return "landing";
}

function initialRunId(): string | undefined {
  const briefMatch = window.location.pathname.match(/^\/briefs\/([^/]+)$/);
  if (briefMatch) return briefMatch[1];
  const runMatch = window.location.pathname.match(/^\/runs\/([^/]+)(?:\/.*)?$/);
  if (runMatch?.[1] === "new") return undefined;
  return runMatch?.[1];
}

function initialProjectId(): string | undefined {
  const match = window.location.pathname.match(/^\/workspace\/([^/]+)$/);
  if (!match) return undefined;
  try {
    return decodeURIComponent(match[1]);
  } catch {
    return match[1];
  }
}

function currentPath() {
  return window.location.pathname.replace(/\/+$/, "") || "/";
}

function canonicalizeLegacyUrl() {
  const path = currentPath();
  if (path === "/runs" || path === "/runs/new") {
    window.history.replaceState({}, "", "/briefs");
    return;
  }
  const match = path.match(/^\/runs\/([^/]+)/);
  if (match && match[1] !== "new") {
    window.history.replaceState({}, "", `/briefs/${match[1]}`);
  }
}
