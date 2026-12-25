import { useEffect, useState } from "react";
import { AdminPage } from "../features/admin/AdminPage";
import { BriefsWorkspace } from "../features/briefs/BriefsWorkspace";
import { LandingPage } from "../features/landing/LandingPage";
import { AuthPage } from "../features/auth/AuthPage";
import {
  authApi,
  authEnabled,
  clearSession,
  getApprovalStatus,
  getToken,
  getUserEmail,
  getUserRole,
  type ApprovalStatus,
  type UserRole,
} from "../features/auth/auth";
import { WorkspacePage } from "../features/workspace/WorkspacePage";

type View = "landing" | "auth" | "briefs" | "brief-workspace" | "workspace" | "admin";

export function App() {
  const [view, setView] = useState<View>(() => initialView());
  const [runId, setRunId] = useState<string | undefined>(() => initialRunId());
  const [projectId, setProjectId] = useState<string | undefined>(() => initialProjectId());
  const [userEmail, setUserEmail] = useState<string | undefined>(() => getUserEmail());
  const [userRole, setUserRole] = useState<UserRole>(() => getUserRole());
  const [approvalStatus, setApprovalStatus] = useState<ApprovalStatus>(() => getApprovalStatus());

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
    const nextRunId = id ?? (["landing", "auth", "briefs", "admin"].includes(nextView) ? undefined : runId);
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
    setUserRole(getUserRole());
    setApprovalStatus(getApprovalStatus());
    if (view === "auth" || view === "landing") {
      const path = currentPath();
      if (path === "/admin") {
        navigate("admin");
      } else if (path === "/briefs" || path.startsWith("/briefs/") || path === "/runs" || path.startsWith("/runs/")) {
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
    setUserRole("user");
    setApprovalStatus("approved");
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

  if (authEnabled && approvalStatus !== "approved") {
    return (
      <main className="auth-page">
        <section className="intake-surface" aria-labelledby="approval-title">
          <div className="section-marker section-marker-dark">ACCOUNT</div>
          <h1 id="approval-title">
            {approvalStatus === "pending" ? "Account pending approval" : "Account access denied"}
          </h1>
          <div className="detail-empty detail-provider-warning" role="alert">
            <span aria-hidden="true">!</span>
            <p>
              {approvalStatus === "pending"
                ? `Your account (${userEmail || "user"}) is waiting for administrator approval.`
                : `Your account (${userEmail || "user"}) has been rejected by an administrator.`}
            </p>
          </div>
          <button className="button button-dark" type="button" onClick={handleLogout}>
            Sign out
          </button>
        </section>
      </main>
    );
  }

  if (view === "admin") {
    return (
      <AdminPage
        userEmail={userEmail}
        userRole={userRole}
        onOpenWorkspace={() => openWorkspace()}
        onLogout={handleLogout}
      />
    );
  }

  if (view === "workspace") {
    return (
      <WorkspacePage
        projectId={projectId}
        userEmail={userEmail}
        userRole={userRole}
        onNavigateProject={(nextProjectId, options) => openWorkspace(nextProjectId, options)}
        onLogout={handleLogout}
        onOpenBriefs={() => navigate("briefs")}
        onOpenAdmin={() => navigate("admin")}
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
  if (view === "admin") return "/admin";
  if (view === "workspace") return id ? `/workspace/${encodeURIComponent(id)}` : "/workspace";
  if (view === "brief-workspace" && id) return `/briefs/${id}`;
  return "/briefs";
}

function initialView(): View {
  const path = currentPath();
  if (path === "/auth") return "auth";
  if (path === "/admin") return "admin";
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
