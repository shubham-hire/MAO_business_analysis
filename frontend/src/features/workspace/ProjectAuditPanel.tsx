import type { AuditRecord } from "../admin/api";

type ProjectAuditPanelProps = {
  records: AuditRecord[];
  loading: boolean;
  error: string;
  onRefresh: () => void;
};

export function ProjectAuditPanel({
  records,
  loading,
  error,
  onRefresh,
}: ProjectAuditPanelProps) {
  return (
    <section className="ws-research" aria-labelledby="ws-audit-heading">
      <header className="ws-overview-header">
        <div>
          <span className="ws-eyebrow">Audit history</span>
          <h1 id="ws-audit-heading" className="ws-overview-title">Project activity log</h1>
          <p className="ws-create-lead">
            Append-only, secret-redacted trail of research runs, dashboard versions, agent edits, and executions for this project.
          </p>
        </div>
        <button type="button" className="ws-button ws-button-small" onClick={onRefresh} disabled={loading}>
          Refresh
        </button>
      </header>

      {error ? <div className="ws-chat-error" role="alert">{error}</div> : null}

      <div className="ws-card">
        {loading ? (
          <p className="ws-research-meta" role="status">Loading audit history…</p>
        ) : records.length === 0 ? (
          <p className="ws-research-meta">No audit events have been recorded for this project yet.</p>
        ) : (
          <div className="ws-table-scroll">
            <table className="ws-diff-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Action</th>
                  <th>Outcome</th>
                  <th>Target</th>
                </tr>
              </thead>
              <tbody>
                {records.map((entry) => (
                  <tr key={entry.id}>
                    <td>{new Date(entry.timestamp).toLocaleString()}</td>
                    <td><code>{entry.action}</code></td>
                    <td><span className="ws-badge">{entry.outcome}</span></td>
                    <td>{entry.targetType}{entry.targetId ? `:${entry.targetId}` : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
