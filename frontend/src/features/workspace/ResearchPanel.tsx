import { useState, type FormEvent } from "react";
import type {
  ResearchEvent,
  ResearchRunDetail,
  ResearchRunSummary,
} from "./api";

type ResearchPanelProps = {
  runs: ResearchRunSummary[];
  selectedRunId?: string;
  detail: ResearchRunDetail | null;
  events: ResearchEvent[];
  loading: boolean;
  busy: boolean;
  error: string;
  onSelectRun: (runId: string) => void;
  onCreateDraft: (objective: string) => void;
  onConfirm: (runId: string) => void;
  onCancel: (runId: string) => void;
  onRetry: (runId: string) => void;
  onRefresh: () => void;
};

export function ResearchPanel({
  runs,
  selectedRunId,
  detail,
  events,
  loading,
  busy,
  error,
  onSelectRun,
  onCreateDraft,
  onConfirm,
  onCancel,
  onRetry,
  onRefresh,
}: ResearchPanelProps) {
  const [objective, setObjective] = useState("");

  function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    onCreateDraft(objective.trim());
    setObjective("");
  }

  const active = detail ?? runs.find((run) => run.id === selectedRunId) ?? null;
  const activeStatus = active?.status ?? "";

  return (
    <section className="ws-research" aria-labelledby="ws-research-heading">
      <header className="ws-overview-header">
        <div>
          <span className="ws-eyebrow">Research</span>
          <h1 id="ws-research-heading" className="ws-overview-title">Multi-agent research runs</h1>
          <p className="ws-create-lead">
            Drafts wait for market-definition confirmation before any external research starts. Progress,
            evidence and partial results are saved with the project.
          </p>
        </div>
        <button type="button" className="ws-button ws-button-small" onClick={onRefresh} disabled={busy}>
          Refresh
        </button>
      </header>

      {error ? <div className="ws-chat-error" role="alert">{error}</div> : null}

      <form className="ws-card ws-research-create" onSubmit={handleCreate}>
        <label htmlFor="ws-research-objective" className="ws-field-label">New research objective (optional)</label>
        <textarea
          id="ws-research-objective"
          className="ws-input"
          rows={2}
          maxLength={2000}
          value={objective}
          placeholder="Assess pricing and competition in India"
          disabled={busy}
          onChange={(event) => setObjective(event.target.value)}
        />
        <button type="submit" className="ws-button ws-button-primary" disabled={busy}>
          {busy ? "Working…" : "Create draft"}
        </button>
      </form>

      {loading ? (
        <div className="ws-state" role="status"><p>Loading research runs…</p></div>
      ) : runs.length === 0 ? (
        <div className="ws-card ws-research-empty">
          <p>No research runs are linked to this project yet. Create a draft above or ask the assistant to research your product.</p>
        </div>
      ) : (
        <div className="ws-research-grid">
          <div className="ws-card ws-research-list" aria-label="Research runs">
            {runs.map((run) => (
              <button
                key={run.id}
                type="button"
                className={`ws-research-item ${run.id === selectedRunId ? "ws-research-item-active" : ""}`}
                onClick={() => onSelectRun(run.id)}
              >
                <span className="ws-research-item-top">
                  <strong>{run.productName}</strong>
                  <span className="ws-badge">{run.status}</span>
                </span>
                <span className="ws-research-item-meta">{run.marketDefinition}</span>
                <span className="ws-research-item-meta">
                  {run.researchRequest?.objective ?? "Project research"} · {run.evidenceCount} verified evidence
                </span>
              </button>
            ))}
          </div>

          {active ? (
            <div className="ws-card ws-research-detail" aria-label="Selected research run">
              <h2>{active.productName} — {activeStatus}</h2>
              <p className="ws-research-meta">
                {active.researchRequest?.objective ?? "Project research"} · {active.region}
              </p>
              <div className="ws-research-actions">
                {activeStatus === "awaiting_market_confirmation" ? (
                  <button type="button" className="ws-button ws-button-primary" disabled={busy} onClick={() => onConfirm(active.id)}>
                    Confirm &amp; start
                  </button>
                ) : null}
                {["awaiting_market_confirmation", "queued", "running"].includes(activeStatus) ? (
                  <button type="button" className="ws-button" disabled={busy} onClick={() => onCancel(active.id)}>
                    Cancel
                  </button>
                ) : null}
                {["partial", "failed"].includes(activeStatus) ? (
                  <button type="button" className="ws-button" disabled={busy} onClick={() => onRetry(active.id)}>
                    Retry
                  </button>
                ) : null}
              </div>

              {active.researchPlan ? (
                <div className="ws-research-section">
                  <h3>Plan ({active.researchPlan.tasks.length} tasks)</h3>
                  {active.researchPlan.warnings.length > 0 ? (
                    <p>{active.researchPlan.warnings.join(" ")}</p>
                  ) : null}
                  <ul className="ws-research-list-plain">
                    {active.researchTasks.map((task) => (
                      <li key={task.taskId}>
                        <span className="ws-badge">{task.status}</span>{" "}
                        {active.researchPlan?.tasks.find((spec) => spec.id === task.taskId)?.title ?? task.taskId}
                        {task.warning ? ` — ${task.warning}` : ""}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {detail?.report ? (
                <div className="ws-research-section">
                  <h3>Report: {detail.report.title}</h3>
                  <p><strong>Overall rating:</strong> {detail.report.overallRating}{detail.report.isPartial ? " (partial)" : ""}</p>
                  <p>{detail.report.executiveSummary}</p>
                  <p><strong>Recommendation:</strong> {detail.report.recommendation}</p>
                  {detail.report.dataGaps.length > 0 ? (
                    <p><strong>Data gaps:</strong> {detail.report.dataGaps.join("; ")}</p>
                  ) : null}
                </div>
              ) : null}

              {active.warnings.length > 0 ? (
                <div className="ws-research-section">
                  <h3>Warnings</h3>
                  <ul className="ws-research-list-plain">
                    {active.warnings.map((warning, index) => (
                      <li key={`${warning.message}-${index}`}>{warning.message}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              <div className="ws-research-section">
                <h3>Run events ({events.length})</h3>
                {events.length === 0 ? (
                  <p className="ws-research-meta">No events recorded yet.</p>
                ) : (
                  <ul className="ws-research-events">
                    {events.map((event) => (
                      <li key={event.id}>
                        <span className="ws-research-item-meta">{event.type} · {event.status}</span>
                        <span>{event.message}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          ) : null}
        </div>
      )}
    </section>
  );
}
