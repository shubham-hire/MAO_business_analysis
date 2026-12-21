import { useEffect, useState } from "react";
import { AppShell } from "../components/layout/AppShell";
import { BriefsWorkspace } from "../features/briefs/BriefsWorkspace";
import { CompetitorsPage } from "../features/runs/CompetitorsPage";
import { HistoryPage } from "../features/runs/HistoryPage";
import { MarketPage } from "../features/runs/MarketPage";
import { RunDetailPage } from "../features/runs/RunDetailPage";
import { LandingPage } from "../features/landing/LandingPage";
import { AuthPage } from "../features/auth/AuthPage";
import { authApi, authEnabled, clearSession, getToken, getUserEmail } from "../features/auth/auth";

type View =
  | "landing"
  | "auth"
  | "briefs"
  | "brief-workspace"
  | "run-detail"
  | "run-market"
  | "run-competitors"
  | "run-history";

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

  if (view === "briefs" || view === "brief-workspace" || !runId) {
    return (
      <BriefsWorkspace
        runId={view === "brief-workspace" ? runId : undefined}
        userEmail={userEmail}
        onLogout={handleLogout}
        onOpenBriefs={() => navigate("briefs")}
        onOpenBrief={(id) => navigate("brief-workspace", id)}
        onOpenExistingRun={(id) => navigate("run-detail", id)}
        onOpenRunHistory={(id) => navigate("run-history", id)}
      />
    );
  }

  return (
    <AppShell
      currentView={view}
      userEmail={userEmail}
      onLogout={handleLogout}
      onNavigateBriefs={() => navigate("briefs")}
      onNavigateOverview={() => navigate("run-detail", runId)}
      onNavigateMarket={() => navigate("run-market", runId)}
      onNavigateCompetitors={() => navigate("run-competitors", runId)}
      onNavigateHistory={() => navigate("run-history", runId)}
    >
      {view === "run-market" ? (
        <MarketPage
          runId={runId}
          onBack={() => navigate("run-detail", runId)}
          onCompetitors={() => navigate("run-competitors", runId)}
          onHistory={() => navigate("run-history", runId)}
        />
      ) : view === "run-competitors" ? (
        <CompetitorsPage
          runId={runId}
          onBack={() => navigate("run-detail", runId)}
          onMarket={() => navigate("run-market", runId)}
          onHistory={() => navigate("run-history", runId)}
        />
      ) : view === "run-history" ? (
        <HistoryPage
          runId={runId}
          onBack={() => navigate("run-detail", runId)}
          onMarket={() => navigate("run-market", runId)}
          onCompetitors={() => navigate("run-competitors", runId)}
        />
      ) : (
        <RunDetailPage
          runId={runId}
          onBack={() => navigate("brief-workspace", runId)}
          onMarket={() => navigate("run-market", runId)}
          onCompetitors={() => navigate("run-competitors", runId)}
          onHistory={() => navigate("run-history", runId)}
        />
      )}
    </AppShell>
  );
}

function pathFor(view: View, runId?: string) {
  if (view === "landing") return "/";
  if (view === "auth") return "/auth";
  if (view === "briefs") return "/briefs";
  if (view === "brief-workspace" && runId) return `/briefs/${runId}`;
  if (!runId) return "/briefs";
  if (view === "run-detail") return `/runs/${runId}`;
  if (view === "run-market") return `/runs/${runId}/market`;
  if (view === "run-competitors") return `/runs/${runId}/competitors`;
  return `/runs/${runId}/history`;
}

function initialView(): View {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  if (path === "/auth") return "auth";
  if (path === "/briefs" || path === "/runs" || path === "/runs/new") return "briefs";
  const briefMatch = path.match(/^\/briefs\/([^/]+)$/);
  if (briefMatch) return "brief-workspace";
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
  const briefMatch = window.location.pathname.match(/^\/briefs\/([^/]+)$/);
  if (briefMatch) return briefMatch[1];
  const match = window.location.pathname.match(/^\/runs\/([^/]+)(?:\/.*)?$/);
  if (match?.[1] === "new") return undefined;
  return match?.[1];
}
