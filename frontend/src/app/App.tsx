import { useEffect, useState } from "react";
import { AppShell } from "../components/layout/AppShell";
import { RunsDashboard } from "../features/runs/dashboard";
import { NewRun } from "../features/runs/newRun";
import { RunDetailPage } from "../features/runs/RunDetailPage";
import type { RunSummary } from "../features/runs/models";
import { LandingPage } from "../features/landing/LandingPage";
import { AuthPage } from "../features/auth/AuthPage";
import { authEnabled, clearSession, getToken, getUserEmail } from "../features/auth/auth";
import "../features/landing/landing.css";

type View = "landing" | "auth" | "runs" | "new-run" | "run-detail";

export function App() {
  const [view, setView] = useState<View>(() => initialView());
  const [runId, setRunId] = useState<string | undefined>(() => initialRunId());
  const [userEmail, setUserEmail] = useState<string | undefined>(() => getUserEmail());

  useEffect(() => {
    const handlePopState = () => { setView(initialView()); setRunId(initialRunId()); };
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  function navigate(nextView: View, run?: RunSummary) {
    setRunId(run?.id || (nextView === "run-detail" ? runId : undefined));
    setView(nextView);
    const path = nextView === "landing" ? "/" : nextView === "auth" ? "/auth" : nextView === "new-run" ? "/runs/new" : nextView === "run-detail" && run ? `/runs/${run.id}` : "/runs";
    window.history.pushState({}, "", path);
  }

  function openApp() {
    navigate(getToken() ? "runs" : "auth");
  }

  if (view === "landing") return <LandingPage onOpenApp={openApp} />;

  if (view === "auth") {
    return <AuthPage onAuthenticated={(email) => { setUserEmail(email); navigate("runs"); }} onBack={() => navigate("landing")} />;
  }

  // Workspace views require a signed-in session when the real API is configured.
  if (authEnabled && !getToken()) {
    return <AuthPage onAuthenticated={(email) => { setUserEmail(email); navigate("runs"); }} onBack={() => navigate("landing")} />;
  }

  return <AppShell currentView={view} userEmail={userEmail} onLogout={() => { clearSession(); setUserEmail(undefined); navigate("landing"); }} onNavigateRuns={() => navigate("runs")} onNavigateNewRun={() => navigate("new-run")}>
    {view === "new-run" ? <NewRun onBackToRuns={() => navigate("runs")} /> : view === "run-detail" && runId ? <RunDetailPage runId={runId} onBack={() => navigate("runs")} /> : <RunsDashboard onStartNewRun={() => navigate("new-run")} onOpenRun={(run) => navigate("run-detail", run)} />}
  </AppShell>;
}

function initialView(): View {
  if (window.location.pathname === "/auth") return "auth";
  if (window.location.pathname === "/runs" || window.location.pathname === "/runs/") return "runs";
  if (window.location.pathname === "/runs/new") return "new-run";
  if (window.location.pathname.startsWith("/runs/")) return "run-detail";
  return "landing";
}

function initialRunId(): string | undefined {
  const match = window.location.pathname.match(/^\/runs\/([^/]+)$/);
  return match?.[1];
}
