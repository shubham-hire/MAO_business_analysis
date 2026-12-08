import { useEffect, useState } from "react";
import { AppShell } from "../components/layout/AppShell";
import { CompetitorsPage } from "../features/runs/CompetitorsPage";
import { HistoryPage } from "../features/runs/HistoryPage";
import { MarketPage } from "../features/runs/MarketPage";
import { RunsDashboard } from "../features/runs/dashboard";
import { NewRun } from "../features/runs/newRun";
import { RunDetailPage } from "../features/runs/RunDetailPage";
import { LandingPage } from "../features/landing/LandingPage";
import { AuthPage } from "../features/auth/AuthPage";
import { authEnabled, clearSession, getToken, getUserEmail } from "../features/auth/auth";
import "../features/landing/landing.css";

type View = "landing" | "auth" | "runs" | "new-run" | "run-detail" | "run-market" | "run-competitors" | "run-history";

export function App() {
  const [view, setView] = useState<View>(() => initialView());
  const [runId, setRunId] = useState<string | undefined>(() => initialRunId());
  const [userEmail, setUserEmail] = useState<string | undefined>(() => getUserEmail());

  useEffect(() => {
    const handlePopState = () => {
      setView(initialView());
      setRunId(initialRunId());
    };
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

function navigate(nextView: View, id?: string) {
    const nextRunId = id ?? (nextView === "runs" || nextView === "new-run" || nextView === "landing" || nextView === "auth" ? undefined : runId);
    setRunId(nextRunId);
    setView(nextView);
    window.history.pushState({}, "", pathFor(nextView, nextRunId));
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

  return (
    <AppShell currentView={view} userEmail={userEmail} onLogout={() => { clearSession(); setUserEmail(undefined); navigate("landing"); }} onNavigateRuns={() => navigate("runs")} onNavigateNewRun={() => navigate("new-run")}>
      {view === "new-run" ? (
        <NewRun onBackToRuns={() => navigate("runs")} />
      ) : view === "run-detail" && runId ? (
        <RunDetailPage
          runId={runId}
          onBack={() => navigate("runs")}
          onMarket={() => navigate("run-market", runId)}
          onCompetitors={() => navigate("run-competitors", runId)}
          onHistory={() => navigate("run-history", runId)}
        />
      ) : view === "run-market" && runId ? (
        <MarketPage
          runId={runId}
          onBack={() => navigate("run-detail", runId)}
          onCompetitors={() => navigate("run-competitors", runId)}
          onHistory={() => navigate("run-history", runId)}
        />
      ) : view === "run-competitors" && runId ? (
        <CompetitorsPage
          runId={runId}
          onBack={() => navigate("run-detail", runId)}
          onMarket={() => navigate("run-market", runId)}
          onHistory={() => navigate("run-history", runId)}
        />
      ) : view === "run-history" && runId ? (
        <HistoryPage
          runId={runId}
          onBack={() => navigate("run-detail", runId)}
          onMarket={() => navigate("run-market", runId)}
          onCompetitors={() => navigate("run-competitors", runId)}
        />
      ) : (
        <RunsDashboard onStartNewRun={() => navigate("new-run")} onOpenRun={(run) => navigate("run-detail", run.id)} />
      )}
    </AppShell>
  );
}

function pathFor(view: View, runId?: string) {
  if (view === "landing") return "/";
  if (view === "auth") return "/auth";
  if (view === "runs") return "/runs";
  if (view === "new-run") return "/runs/new";
  if (!runId) return "/runs";
  if (view === "run-detail") return `/runs/${runId}`;
  if (view === "run-market") return `/runs/${runId}/market`;
  if (view === "run-competitors") return `/runs/${runId}/competitors`;
  return `/runs/${runId}/history`;
}

function initialView(): View {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  if (path === "/auth") return "auth";
  if (path === "/runs") return "runs";
  if (path === "/runs/new") return "new-run";
  const match = path.match(/^\/runs\/([^/]+)(?:\/([^/]+))?$/);
  if (match) {
    if (match[2] === "market") return "run-market";
    if (match[2] === "competitors") return "run-competitors";
    if (match[2] === "history") return "run-history";
    return "run-detail";
  }
  return "landing";
}

function initialRunId(): string | undefined {
  const match = window.location.pathname.match(/^\/runs\/([^/]+)(?:\/.*)?$/);
  return match?.[1];
}
