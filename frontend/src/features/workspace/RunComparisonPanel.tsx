import { useState } from "react";
import type { ClaimDiffItem, ResearchRunSummary, RunComparison } from "./api";
import { formatComparisonMarkdown } from "./comparisonMarkdown";

type RunComparisonPanelProps = {
  runs: ResearchRunSummary[];
  comparison: RunComparison | null;
  loading: boolean;
  pinning?: boolean;
  error: string;
  onCompare: (baseRunId: string, targetRunId: string) => void;
  onPin?: (baseRunId: string, targetRunId: string) => void;
};

type DiffFilter = "all" | "changed" | "added" | "removed";

function formatFigure(
  value: number | null,
  unit: string | null,
  currency: string | null,
  year: number | null,
): string {
  if (value === null) return "—";
  const parts = [currency, String(value), unit].filter(Boolean);
  if (year !== null) parts.push(`(${year})`);
  return parts.join(" ");
}

function ClaimCard({ item }: { item: ClaimDiffItem }) {
  return (
    <article className={`ws-diff-item ws-diff-${item.status}`}>
      <div className="ws-diff-item-head">
        <strong>{item.subject} · {item.attribute}</strong>
        <span className="ws-badge">{item.status}</span>
        {item.numericConflict ? <span className="ws-badge ws-badge-warn">numeric delta</span> : null}
      </div>
      {item.baseText ? (
        <p className="ws-diff-text">
          <span className="ws-diff-label">Base{item.baseGrade ? ` (${item.baseGrade})` : ""}:</span>{" "}
          {item.baseText}
          {item.baseValue !== null ? ` [${formatFigure(item.baseValue, item.baseUnit, item.baseCurrency, item.baseYear)}]` : ""}
          {item.baseSourceUrl ? (
            <> {" "}<a href={item.baseSourceUrl} target="_blank" rel="noreferrer">source</a></>
          ) : null}
        </p>
      ) : null}
      {item.targetText ? (
        <p className="ws-diff-text">
          <span className="ws-diff-label">Target{item.targetGrade ? ` (${item.targetGrade})` : ""}:</span>{" "}
          {item.targetText}
          {item.targetValue !== null ? ` [${formatFigure(item.targetValue, item.targetUnit, item.targetCurrency, item.targetYear)}]` : ""}
          {item.targetSourceUrl ? (
            <> {" "}<a href={item.targetSourceUrl} target="_blank" rel="noreferrer">source</a></>
          ) : null}
        </p>
      ) : null}
    </article>
  );
}

export function RunComparisonPanel({
  runs,
  comparison,
  loading,
  pinning = false,
  error,
  onCompare,
  onPin,
}: RunComparisonPanelProps) {
  const [baseRunId, setBaseRunId] = useState<string>(() => runs[1]?.id ?? runs[0]?.id ?? "");
  const [targetRunId, setTargetRunId] = useState<string>(() => runs[0]?.id ?? "");
  const [filter, setFilter] = useState<DiffFilter>("all");

  function handleExportMarkdown() {
    if (!comparison) return;
    const blob = new Blob([formatComparisonMarkdown(comparison)], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `comparison-${comparison.baseRunId}-vs-${comparison.targetRunId}.md`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  const resolvedBase = runs.some((run) => run.id === baseRunId) ? baseRunId : (runs[1]?.id ?? runs[0]?.id ?? "");
  const resolvedTarget = runs.some((run) => run.id === targetRunId) ? targetRunId : (runs[0]?.id ?? "");
  const sameRun = Boolean(resolvedBase && resolvedTarget && resolvedBase === resolvedTarget);

  const visibleClaims: ClaimDiffItem[] = comparison
    ? [
        ...(filter === "all" || filter === "changed" ? comparison.changedClaims : []),
        ...(filter === "all" || filter === "added" ? comparison.addedClaims : []),
        ...(filter === "all" || filter === "removed" ? comparison.removedClaims : []),
      ]
    : [];

  return (
    <section className="ws-compare" aria-labelledby="ws-compare-heading">
      <header className="ws-overview-header">
        <div>
          <span className="ws-eyebrow">Comparison (FR-16)</span>
          <h1 id="ws-compare-heading" className="ws-overview-title">Compare research snapshots</h1>
          <p className="ws-create-lead">
            Inspect verified-claim changes, numeric shifts, and feasibility rating transitions between two runs in this project.
          </p>
        </div>
      </header>

      {runs.length < 2 ? (
        <div className="ws-card ws-research-empty">
          <p>Create at least two research runs in this project to compare snapshots.</p>
        </div>
      ) : (
        <div className="ws-card ws-compare-controls">
          <label className="ws-field-label">
            <span>Base run</span>
            <select
              className="ws-input"
              aria-label="Base run"
              value={resolvedBase}
              onChange={(event) => setBaseRunId(event.target.value)}
              disabled={loading}
            >
              {runs.map((run) => (
                <option key={run.id} value={run.id}>
                  {run.productName} — {run.status} ({run.id.slice(0, 10)})
                </option>
              ))}
            </select>
          </label>
          <label className="ws-field-label">
            <span>Target run</span>
            <select
              className="ws-input"
              aria-label="Target run"
              value={resolvedTarget}
              onChange={(event) => setTargetRunId(event.target.value)}
              disabled={loading}
            >
              {runs.map((run) => (
                <option key={run.id} value={run.id}>
                  {run.productName} — {run.status} ({run.id.slice(0, 10)})
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className="ws-button ws-button-primary"
            disabled={loading || sameRun || !resolvedBase || !resolvedTarget}
            onClick={() => onCompare(resolvedBase, resolvedTarget)}
          >
            {loading ? "Comparing…" : "Compare runs"}
          </button>
          {sameRun ? <p className="ws-compare-hint">Pick two different runs to compare.</p> : null}
        </div>
      )}

      {error ? <div className="ws-chat-error" role="alert">{error}</div> : null}

      {comparison ? (
        <div className="ws-compare-results">
          <div className="ws-card">
            <div className="ws-diff-filter-bar">
              <h2>Summary</h2>
              <div className="ws-diff-filters">
                {onPin ? (
                  <button
                    type="button"
                    className="ws-button ws-button-small ws-button-primary"
                    disabled={pinning}
                    onClick={() => onPin(comparison.baseRunId, comparison.targetRunId)}
                  >
                    {pinning ? "Pinning…" : "Pin to dashboard"}
                  </button>
                ) : null}
                <button
                  type="button"
                  className="ws-button ws-button-small"
                  onClick={handleExportMarkdown}
                >
                  Export Markdown
                </button>
              </div>
            </div>
            <p>{comparison.summary}</p>
            <p className="ws-research-meta">
              Overall rating: <strong>{comparison.baseOverallRating ?? "none"}</strong> →{" "}
              <strong>{comparison.targetOverallRating ?? "none"}</strong>
            </p>
            {comparison.warnings.length > 0 ? (
              <ul className="ws-diff-warnings">
                {comparison.warnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            ) : null}
          </div>

          {comparison.dimensionDiffs.length > 0 ? (
            <div className="ws-card">
              <h2>Feasibility dimensions</h2>
              <div className="ws-table-scroll">
                <table className="ws-diff-table">
                  <thead>
                    <tr>
                      <th>Dimension</th>
                      <th>Base</th>
                      <th>Target</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparison.dimensionDiffs.map((item) => (
                      <tr key={item.dimension} className={item.changed ? "ws-diff-row-changed" : ""}>
                        <td>{item.dimension.replace(/_/g, " ")}</td>
                        <td>{item.baseRating ?? "—"}</td>
                        <td>{item.targetRating ?? "—"}</td>
                        <td>{item.changed ? "changed" : "unchanged"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}

          <div className="ws-card">
            <div className="ws-diff-filter-bar">
              <h2>Verified claim differences</h2>
              <div role="group" aria-label="Filter claim differences" className="ws-diff-filters">
                {(["all", "changed", "added", "removed"] as const).map((kind) => (
                  <button
                    key={kind}
                    type="button"
                    className={`ws-button ws-button-small${filter === kind ? " ws-button-primary" : ""}`}
                    onClick={() => setFilter(kind)}
                  >
                    {kind}
                  </button>
                ))}
              </div>
            </div>
            {visibleClaims.length === 0 ? (
              <p className="ws-research-meta">No claim differences match this filter ({comparison.unchangedClaimCount} unchanged).</p>
            ) : (
              <div className="ws-diff-list">
                {visibleClaims.map((item) => (
                  <ClaimCard key={`${item.status}:${item.matchKey}`} item={item} />
                ))}
              </div>
            )}
          </div>
        </div>
      ) : null}
    </section>
  );
}
