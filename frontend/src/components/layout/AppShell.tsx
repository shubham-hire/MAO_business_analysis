import type { ReactNode } from "react";
import { getUserInitials } from "../../features/auth/auth";
import { Icon } from "../Icon";

type AppShellProps = {
  children: ReactNode;
  currentView?: "run-detail" | "run-market" | "run-competitors" | "run-history";
  onNavigateBriefs?: () => void;
  onNavigateOverview?: () => void;
  onNavigateMarket?: () => void;
  onNavigateCompetitors?: () => void;
  onNavigateHistory?: () => void;
  userEmail?: string;
  onLogout?: () => void;
};

export function AppShell({
  children,
  currentView = "run-detail",
  onNavigateBriefs,
  onNavigateOverview,
  onNavigateMarket,
  onNavigateCompetitors,
  onNavigateHistory,
  userEmail,
  onLogout,
}: AppShellProps) {
  const initials = getUserInitials(userEmail);
  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="Tracer landing page">
          <span className="brand-mark" aria-hidden="true">TR</span>
          <span>Tracer<br /><em>Market evidence</em></span>
        </a>
        <nav className="main-nav" aria-label="Main navigation">
          <a className="nav-link" href="/briefs" onClick={(event) => { event.preventDefault(); onNavigateBriefs?.(); }}>Briefs</a>
          <a className={`nav-link ${currentView === "run-detail" ? "nav-link-active" : ""}`} href="#overview" onClick={(event) => { event.preventDefault(); onNavigateOverview?.(); }}>Overview</a>
          <a className={`nav-link ${currentView === "run-market" ? "nav-link-active" : ""}`} href="#market" onClick={(event) => { event.preventDefault(); onNavigateMarket?.(); }}>Market</a>
          <a className={`nav-link ${currentView === "run-competitors" ? "nav-link-active" : ""}`} href="#competitors" onClick={(event) => { event.preventDefault(); onNavigateCompetitors?.(); }}>Competitors</a>
          <a className={`nav-link ${currentView === "run-history" ? "nav-link-active" : ""}`} href="#history" onClick={(event) => { event.preventDefault(); onNavigateHistory?.(); }}>History</a>
        </nav>
        <button className="account-button" type="button" aria-label={userEmail ? "Sign out" : "Open account menu"} title={userEmail ? `Sign out ${userEmail}` : undefined} onClick={onLogout}>
          <span className="avatar" aria-hidden="true">{initials}</span>
          <span className="account-name">{userEmail ? "Sign out" : "Account"}</span>
          <Icon name="chevronDown" />
        </button>
      </header>
      {children}
    </div>
  );
}
