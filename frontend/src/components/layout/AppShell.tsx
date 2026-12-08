import type { ReactNode } from "react";

type AppShellProps = {
  children: ReactNode;
  currentView?: "runs" | "new-run" | "run-detail" | "run-market" | "run-competitors" | "run-history" | "briefs" | "brief-workspace";
  onNavigateRuns?: () => void;
  onNavigateNewRun?: () => void;
  onNavigateBriefs?: () => void;
  userEmail?: string;
  onLogout?: () => void;
};

export function AppShell({ children, currentView = "runs", onNavigateRuns, onNavigateNewRun, onNavigateBriefs, userEmail, onLogout }: AppShellProps) {
  const initials = (userEmail || "Demo user")
    .split("@")[0]
    .split(/[.\-_]/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("") || "DU";
  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="Tracer landing page">
          <span className="brand-mark" aria-hidden="true">TR</span>
          <span>Tracer<br /><em>Market evidence</em></span>
        </a>
        <nav className="main-nav" aria-label="Main navigation">
                  <a className={`nav-link ${currentView === "briefs" || currentView === "brief-workspace" ? "nav-link-active" : ""}`} href="/briefs" onClick={(event) => { event.preventDefault(); onNavigateBriefs?.(); }}>Briefs</a>
                  <a className={`nav-link ${currentView !== "new-run" ? "nav-link-active" : ""}`} href="/runs" onClick={(event) => { event.preventDefault(); onNavigateRuns?.(); }}>Runs</a>
          <a className={`nav-link ${currentView === "new-run" ? "nav-link-active" : ""}`} href="/runs/new" onClick={(event) => { event.preventDefault(); onNavigateNewRun?.(); }}>New run</a>
        </nav>
        <button className="account-button" type="button" aria-label={userEmail ? "Sign out" : "Open account menu"} title={userEmail ? `Sign out ${userEmail}` : undefined} onClick={onLogout}>
          <span className="avatar" aria-hidden="true">{initials}</span>
          <span className="account-name">{userEmail ? "Sign out" : "Account"}</span>
          <span className="chevron" aria-hidden="true">⌄</span>
        </button>
      </header>
      {children}
    </div>
  );
}
