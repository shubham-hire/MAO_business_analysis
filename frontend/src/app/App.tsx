import { useEffect, useState } from "react";
import { BriefsWorkspace } from "../features/briefs/BriefsWorkspace";
import { LandingPage } from "../features/landing/LandingPage";
import { AuthPage } from "../features/auth/AuthPage";
import { authApi, authEnabled, clearSession, getToken, getUserEmail } from "../features/auth/auth";

type View = "landing" | "auth" | "briefs" | "brief-workspace";

export function App() {
  const [view, setView] = useState<View>(() => initialView());
  const [runId, setRunId] = useState<string | undefined>(() => initialRunId());
  const [userEmail, setUserEmail] = useState<string | undefined>(() => getUserEmail());

  useEffect(() => {
    canonicalizeLegacyUrl();
    const handlePopState = () => {
      canonicalizeLegacyUrl();
      setView(initialView());
      setRunId(initialRunId());
    };
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  function navigate(nextView: View, id?: string) {
    const nextRunId = id ?? (["landing", "auth", "briefs"].includes(nextView) ? undefined : runId);
    setRunId(nextRunId);
    setView(nextView);
    window.history.pushState({}, "", pathFor(nextView, nextRunId));
  }

  function handleAuthenticated(email: string) {
    setUserEmail(email);
    if (view === "auth" || view === "landing") {
      navigate("briefs");
    }
  }

  function handleLogout() {
    clearSession();
    setUserEmail(undefined);
    navigate("landing");
  }

  if (view === "landing") return <LandingPage onOpenApp={() => navigate("briefs")} />;

  if (view === "auth") {
    return <AuthPage api={authApi} onAuthenticated={handleAuthenticated} onBack={() => navigate("landing")} />;
  }

  // Workspace views require a signed-in session when the real API is configured.
  if (authEnabled && !getToken()) {
    return <AuthPage api={authApi} onAuthenticated={handleAuthenticated} onBack={() => navigate("landing")} />;
  }

  return (
    <BriefsWorkspace
      runId={view === "brief-workspace" ? runId : undefined}
      userEmail={userEmail}
      onLogout={handleLogout}
      onOpenBriefs={() => navigate("briefs")}
      onOpenBrief={(id) => navigate("brief-workspace", id)}
    />
  );
}

function pathFor(view: View, runId?: string) {
  if (view === "landing") return "/";
  if (view === "auth") return "/auth";
  if (view === "brief-workspace" && runId) return `/briefs/${runId}`;
  return "/briefs";
}

function initialView(): View {
  const path = currentPath();
  if (path === "/auth") return "auth";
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
