import type { RunSummary } from "../runs/models";
import { briefExamples, statusLabel, type BriefExample } from "./briefsTypes";

type BriefRailProps = {
  runs: RunSummary[];
  selectedRunId?: string;
  search: string;
  onSearchChange: (value: string) => void;
  onOpenBrief: (runId: string) => void;
  onOpenBriefs: () => void;
  onOpenRuns: () => void;
  onOpenExample: (example: BriefExample) => void;
  loading: boolean;
  error: string;
  onRetry: () => void;
};

export function BriefRail({
  runs,
  selectedRunId,
  search,
  onSearchChange,
  onOpenBrief,
  onOpenBriefs,
  onOpenRuns,
  onOpenExample,
  loading,
  error,
  onRetry,
}: BriefRailProps) {
  const query = search.trim().toLowerCase();
  const visibleRuns = runs.filter((run) => {
    if (!query) return true;
    return [run.productName, run.region, run.marketDefinition].some((value) => value.toLowerCase().includes(query));
  });

  return (
    <aside className="brief-rail" aria-label="Brief library">
      <div className="brief-rail-actions">
        <button className="brief-new-button" type="button" onClick={onOpenBriefs}>
          <span aria-hidden="true">+</span> New brief
        </button>
        <button className="brief-rail-icon" type="button" onClick={onOpenRuns} aria-label="Open research runs">
          <svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M3 6.5 10 3l7 3.5v7L10 17l-7-3.5v-7Z" stroke="currentColor" strokeWidth="1.4" /><path d="M3 6.5 10 10l7-3.5M10 10v7" stroke="currentColor" strokeWidth="1.4" /></svg>
        </button>
      </div>

      <label className="brief-search">
        <span aria-hidden="true">⌕</span>
        <input value={search} onChange={(event) => onSearchChange(event.target.value)} placeholder="Search briefs" />
      </label>

      <div className="brief-rail-section">
        <div className="brief-rail-label">Your briefs</div>
        {loading ? <div className="brief-rail-loading">Loading briefs…</div> : null}
        {!loading && error ? <button className="brief-rail-retry" type="button" onClick={onRetry}>Could not load · Retry</button> : null}
        {!loading && !error && visibleRuns.length === 0 ? <p className="brief-rail-empty">No briefs yet. Start one to the left.</p> : null}
        <div className="brief-item-list">
          {visibleRuns.map((run) => (
            <button
              key={run.id}
              className={`brief-item ${run.id === selectedRunId ? "is-active" : ""}`}
              type="button"
              onClick={() => onOpenBrief(run.id)}
            >
              <span className="brief-item-top">
                <strong>{run.productName}</strong>
                <span className={`brief-item-dot brief-item-${run.status}`} aria-hidden="true" />
              </span>
              <span className="brief-item-meta">{run.region} · {formatDate(run.updatedAt)} · {run.evidenceCount} evidence</span>
              <span className="brief-item-status">{statusLabel(run.status)}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="brief-rail-section">
        <div className="brief-rail-label">Examples</div>
        <div className="brief-example-list">
          {briefExamples.slice(0, 3).map((example) => (
            <button key={example.id} className="brief-example-link" type="button" onClick={() => onOpenExample(example)}>
              <span>{example.title}</span>
              <small>{example.kind === "sample" ? "Sample run" : example.category}</small>
            </button>
          ))}
        </div>
      </div>

      <div className="brief-rail-foot">
        <span aria-hidden="true">○</span>
        <p>Offline slice · No research providers configured</p>
        <button type="button" onClick={onOpenBriefs}>All briefs</button>
      </div>
    </aside>
  );
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat("en", { day: "numeric", month: "short" }).format(new Date(value));
}