import { useCallback, useEffect, useState, type FormEvent } from "react";
import type { ApprovalStatus, UserRole } from "../auth/auth";
import {
  adminApi,
  type AdminApi,
  type AdminHealth,
  type AdminUser,
  type AuditRecord,
  type ReadyzResponse,
  type UsageSummary,
} from "./api";
import "./admin.css";

type AdminPageProps = {
  userEmail?: string;
  userRole: UserRole;
  onOpenWorkspace: () => void;
  onLogout: () => void;
  apiProp?: AdminApi;
};

type AdminTab = "users" | "audit" | "health";

function msg(caught: unknown, fallback: string): string {
  return caught instanceof Error && caught.message ? caught.message : fallback;
}

export function AdminPage({
  userEmail,
  userRole,
  onOpenWorkspace,
  onLogout,
  apiProp = adminApi,
}: AdminPageProps) {
  const [tab, setTab] = useState<AdminTab>("users");
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [statusFilter, setStatusFilter] = useState<"" | ApprovalStatus>("");
  const [auditLogs, setAuditLogs] = useState<AuditRecord[]>([]);
  const [actionFilter, setActionFilter] = useState("");
  const [outcomeFilter, setOutcomeFilter] = useState("");
  const [projectFilter, setProjectFilter] = useState("");
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [health, setHealth] = useState<AdminHealth | null>(null);
  const [readyz, setReadyz] = useState<ReadyzResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<string | undefined>();
  const [error, setError] = useState("");

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setUsers(await apiProp.listUsers(statusFilter || undefined));
    } catch (caught) {
      setError(msg(caught, "Could not load users."));
    } finally {
      setLoading(false);
    }
  }, [apiProp, statusFilter]);

  const loadAudit = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setAuditLogs(
        await apiProp.listAuditLogs({
          action: actionFilter.trim() || undefined,
          outcome: outcomeFilter || undefined,
          projectId: projectFilter.trim() || undefined,
          limit: 100,
        }),
      );
    } catch (caught) {
      setError(msg(caught, "Could not load audit logs."));
    } finally {
      setLoading(false);
    }
  }, [apiProp, actionFilter, outcomeFilter, projectFilter]);

  const loadHealth = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [u, h, r] = await Promise.all([
        apiProp.getUsage(),
        apiProp.getHealth(),
        apiProp.getReadyz(),
      ]);
      setUsage(u);
      setHealth(h);
      setReadyz(r);
    } catch (caught) {
      setError(msg(caught, "Could not load platform health."));
    } finally {
      setLoading(false);
    }
  }, [apiProp]);

  useEffect(() => {
    if (userRole !== "admin") return;
    let cancelled = false;
    const run = async () => {
      try {
        if (tab === "users") {
          const data = await apiProp.listUsers(statusFilter || undefined);
          if (!cancelled) {
            setUsers(data);
            setError("");
          }
        } else if (tab === "audit") {
          const data = await apiProp.listAuditLogs({
            action: actionFilter.trim() || undefined,
            outcome: outcomeFilter || undefined,
            projectId: projectFilter.trim() || undefined,
            limit: 100,
          });
          if (!cancelled) {
            setAuditLogs(data);
            setError("");
          }
        } else {
          const [u, h, r] = await Promise.all([
            apiProp.getUsage(),
            apiProp.getHealth(),
            apiProp.getReadyz(),
          ]);
          if (!cancelled) {
            setUsage(u);
            setHealth(h);
            setReadyz(r);
            setError("");
          }
        }
      } catch (caught) {
        if (!cancelled) setError(msg(caught, "Could not load admin data."));
      }
    };
    void run();
    return () => {
      cancelled = true;
    };
  }, [tab, userRole, apiProp, statusFilter, actionFilter, outcomeFilter, projectFilter]);

  async function handleApproval(userId: string, nextStatus: ApprovalStatus) {
    setBusyId(userId);
    setError("");
    try {
      const updated = await apiProp.setUserApproval(userId, nextStatus);
      setUsers((current) => current.map((item) => (item.id === updated.id ? updated : item)));
    } catch (caught) {
      setError(msg(caught, "Could not update approval status."));
    } finally {
      setBusyId(undefined);
    }
  }

  function handleAuditSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void loadAudit();
  }

  if (userRole !== "admin") {
    return (
      <main className="adm-shell">
        <section className="adm-card adm-denied" role="alert">
          <span className="adm-eyebrow">Governance</span>
          <h1>Administrator access required</h1>
          <p>Your account ({userEmail || "user"}) does not have permission to view admin controls.</p>
          <div className="adm-actions">
            <button type="button" className="adm-btn adm-btn-primary" onClick={onOpenWorkspace}>
              Back to workspace
            </button>
            <button type="button" className="adm-btn" onClick={onLogout}>
              Sign out
            </button>
          </div>
        </section>
      </main>
    );
  }

  return (
    <main className="adm-shell">
      <header className="adm-header">
        <div>
          <span className="adm-eyebrow">Admin console</span>
          <h1>Governance &amp; operations</h1>
          <p className="adm-muted">Signed in as {userEmail || "admin"}</p>
        </div>
        <div className="adm-actions">
          <button type="button" className="adm-btn" onClick={onOpenWorkspace}>
            Product workspace
          </button>
          <button type="button" className="adm-btn" onClick={onLogout}>
            Sign out
          </button>
        </div>
      </header>

      <nav className="adm-tabs" aria-label="Admin sections">
        <button
          type="button"
          className={`adm-tab${tab === "users" ? " is-active" : ""}`}
          aria-current={tab === "users" ? "page" : undefined}
          onClick={() => setTab("users")}
        >
          Users &amp; approvals
        </button>
        <button
          type="button"
          className={`adm-tab${tab === "audit" ? " is-active" : ""}`}
          aria-current={tab === "audit" ? "page" : undefined}
          onClick={() => setTab("audit")}
        >
          Audit logs
        </button>
        <button
          type="button"
          className={`adm-tab${tab === "health" ? " is-active" : ""}`}
          aria-current={tab === "health" ? "page" : undefined}
          onClick={() => setTab("health")}
        >
          Usage &amp; health
        </button>
      </nav>

      {error ? <div className="adm-error" role="alert">{error}</div> : null}

      {tab === "users" ? (
        <section className="adm-card" aria-label="Users and approvals">
          <div className="adm-toolbar">
            <label>
              <span>Filter status </span>
              <select
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value as "" | ApprovalStatus)}
              >
                <option value="">All accounts</option>
                <option value="pending">Pending</option>
                <option value="approved">Approved</option>
                <option value="rejected">Rejected</option>
              </select>
            </label>
            <button type="button" className="adm-btn" onClick={() => void loadUsers()} disabled={loading}>
              Refresh
            </button>
          </div>
          {loading ? (
            <p className="adm-muted">Loading users…</p>
          ) : users.length === 0 ? (
            <p className="adm-muted">No accounts matched this filter.</p>
          ) : (
            <div className="adm-table-wrap">
              <table className="adm-table">
                <thead>
                  <tr>
                    <th>Email</th>
                    <th>Role</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((user) => (
                    <tr key={user.id}>
                      <td>{user.email}</td>
                      <td>{user.role}</td>
                      <td><span className={`adm-badge adm-status-${user.approvalStatus}`}>{user.approvalStatus}</span></td>
                      <td className="adm-row-actions">
                        {user.approvalStatus !== "approved" ? (
                          <button
                            type="button"
                            className="adm-btn adm-btn-primary"
                            disabled={busyId === user.id}
                            onClick={() => void handleApproval(user.id, "approved")}
                          >
                            Approve
                          </button>
                        ) : null}
                        {user.approvalStatus !== "rejected" && user.role !== "admin" ? (
                          <button
                            type="button"
                            className="adm-btn adm-btn-danger"
                            disabled={busyId === user.id}
                            onClick={() => void handleApproval(user.id, "rejected")}
                          >
                            Reject
                          </button>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : null}

      {tab === "audit" ? (
        <section className="adm-card" aria-label="Audit log explorer">
          <form className="adm-toolbar" onSubmit={handleAuditSubmit}>
            <input
              type="text"
              placeholder="Action (e.g. run.created)"
              aria-label="Filter by action"
              value={actionFilter}
              onChange={(event) => setActionFilter(event.target.value)}
            />
            <input
              type="text"
              placeholder="Project ID"
              aria-label="Filter by project ID"
              value={projectFilter}
              onChange={(event) => setProjectFilter(event.target.value)}
            />
            <select
              aria-label="Filter by outcome"
              value={outcomeFilter}
              onChange={(event) => setOutcomeFilter(event.target.value)}
            >
              <option value="">All outcomes</option>
              <option value="success">Success</option>
              <option value="denied">Denied</option>
              <option value="failure">Failure</option>
            </select>
            <button type="submit" className="adm-btn adm-btn-primary" disabled={loading}>
              Apply filters
            </button>
          </form>
          {loading ? (
            <p className="adm-muted">Loading audit logs…</p>
          ) : auditLogs.length === 0 ? (
            <p className="adm-muted">No audit events matched these filters.</p>
          ) : (
            <div className="adm-table-wrap">
              <table className="adm-table">
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Action</th>
                    <th>Outcome</th>
                    <th>Actor</th>
                    <th>Target</th>
                  </tr>
                </thead>
                <tbody>
                  {auditLogs.map((entry) => (
                    <tr key={entry.id}>
                      <td>{new Date(entry.timestamp).toLocaleString()}</td>
                      <td><code>{entry.action}</code></td>
                      <td><span className={`adm-badge adm-outcome-${entry.outcome}`}>{entry.outcome}</span></td>
                      <td>{entry.actorUserId || entry.actorRole}</td>
                      <td>{entry.targetType}{entry.targetId ? `:${entry.targetId}` : ""}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : null}

      {tab === "health" ? (
        <section className="adm-health-grid" aria-label="Usage and system health">
          <div className="adm-card">
            <div className="adm-toolbar">
              <h2>Usage summary</h2>
              <button type="button" className="adm-btn" onClick={() => void loadHealth()} disabled={loading}>
                Refresh
              </button>
            </div>
            {usage ? (
              <dl className="adm-metrics">
                <div><dt>Registered users</dt><dd>{usage.registeredUsers}</dd></div>
                <div><dt>Pending approvals</dt><dd>{usage.pendingUsers}</dd></div>
                <div><dt>Runs created</dt><dd>{usage.runsCreated}</dd></div>
                <div><dt>Audit events</dt><dd>{usage.auditEvents}</dd></div>
              </dl>
            ) : (
              <p className="adm-muted">{loading ? "Loading…" : "No usage summary loaded."}</p>
            )}
          </div>
          <div className="adm-card">
            <h2>Dependencies</h2>
            {health ? (
              <dl className="adm-kv">
                <div><dt>API status</dt><dd>{health.status}</dd></div>
                <div><dt>Database</dt><dd>{health.database}</dd></div>
                <div><dt>Audit store</dt><dd>{health.auditStore}</dd></div>
                <div><dt>Worker mode</dt><dd>{health.workerMode}</dd></div>
              </dl>
            ) : null}
            {readyz ? (
              <div className="adm-readyz">
                <h3>Readiness (/readyz): {readyz.status}</h3>
                <ul>
                  {Object.entries(readyz.checks).map(([key, value]) => (
                    <li key={key}><span>{key}</span>: <strong>{value}</strong></li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
        </section>
      ) : null}
    </main>
  );
}
