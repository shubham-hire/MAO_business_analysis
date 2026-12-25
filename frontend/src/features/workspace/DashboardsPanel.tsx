import type { DashboardCitation, DashboardDetail, DashboardViewWidget } from "./api";

type DashboardsPanelProps = {
  dashboard: DashboardDetail | null;
  loading: boolean;
  busy: boolean;
  error: string;
  onCreate: () => void;
  onRollback: (versionNumber: number) => void;
  onRefresh: () => void;
};

function Citation({ citation }: { citation: DashboardCitation }) {
  return (
    <div className="ws-dashboard-citation">
      <a href={citation.url} target="_blank" rel="noreferrer">
        {citation.sourceTitle}
      </a>{" "}
      <span className="ws-research-meta">
        · {citation.publisher} · grade {citation.evidenceGrade ?? "ungraded"} · {citation.relation}
      </span>
      <p className="ws-research-meta">{citation.excerpt}</p>
    </div>
  );
}

function WidgetBody({ widget }: { widget: DashboardViewWidget }) {
  switch (widget.kind) {
    case "note":
      return (
        <div className="ws-dashboard-note">
          <span className="ws-badge">{widget.attribution ?? "user"} note</span>
          <p>{widget.noteText}</p>
        </div>
      );
    case "rating_overview":
      return (
        <ul className="ws-research-list-plain">
          {(widget.ratings ?? []).map((item) => (
            <li key={item.dimension}>
              <strong>{item.dimension.replaceAll("_", " ")}</strong>:{" "}
              <span className="ws-badge">{item.rating.replaceAll("_", " ")}</span>
              <p className="ws-research-meta">{item.explanation}</p>
              {item.dataGaps.length > 0 ? (
                <p className="ws-research-meta">Gaps: {item.dataGaps.join("; ")}</p>
              ) : null}
            </li>
          ))}
        </ul>
      );
    case "metric_card": {
      const metric = widget.metric;
      if (!metric) return <p className="ws-research-meta">No verified metric is bound to this card.</p>;
      return (
        <div className="ws-dashboard-metric">
          <p className="ws-dashboard-metric-value">
            {metric.value} {metric.unit}
            {metric.currency ? ` (${metric.currency})` : ""}
          </p>
          <p className="ws-research-meta">
            {metric.year ?? metric.period ?? "period not stated"} · {metric.region ?? "region not stated"}
          </p>
          <p>{metric.claimText}</p>
          <Citation citation={metric.citation} />
        </div>
      );
    }
    case "claim_list":
      return (
        <ul className="ws-research-list-plain">
          {(widget.claims ?? []).map((claim) => (
            <li key={claim.id}>
              <p>{claim.text}</p>
              <span className="ws-research-meta">
                {claim.claimType.replaceAll("_", " ")} · grade {claim.evidenceGrade ?? "ungraded"}
              </span>
              {claim.citations.map((citation) => (
                <Citation key={citation.evidenceId} citation={citation} />
              ))}
            </li>
          ))}
        </ul>
      );
    case "evidence_table":
      return (
        <ul className="ws-research-list-plain">
          {(widget.evidence ?? []).map((row, index) => (
            <li key={`${row.citation.evidenceId}-${index}`}>
              <p className="ws-research-meta">Claim: {row.claimText}</p>
              <Citation citation={row.citation} />
            </li>
          ))}
        </ul>
      );
    case "competitor_table":
      return (widget.competitors ?? []).length === 0 ? (
        <p className="ws-research-meta">No competitor observations were recorded in this run.</p>
      ) : (
        <div className="ws-dashboard-table-wrap">
          <table className="ws-dashboard-table">
            <thead>
              <tr>
                <th>Competitor</th>
                <th>Published pricing</th>
                <th>Positioning</th>
              </tr>
            </thead>
            <tbody>
              {(widget.competitors ?? []).map((item, index) => (
                <tr key={`${item.competitorName}-${index}`}>
                  <td>{item.competitorName}</td>
                  <td>{item.publishedPricing}</td>
                  <td>{item.positioning}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    case "voice_themes":
      return (widget.themes ?? []).length === 0 ? (
        <p className="ws-research-meta">No customer-voice themes met the sample threshold in this run.</p>
      ) : (
        <ul className="ws-research-list-plain">
          {(widget.themes ?? []).map((theme) => (
            <li key={theme.theme}>
              <strong>{theme.theme}</strong> · {theme.mentionCount}/{theme.sampleSize} sources · {theme.sentiment}
            </li>
          ))}
        </ul>
      );
    case "gap_list":
      return (
        <div>
          {widget.isPartial ? <p className="ws-badge">partial evidence</p> : null}
          {(widget.gaps ?? []).length > 0 ? (
            <ul className="ws-research-list-plain">
              {(widget.gaps ?? []).map((gap, index) => (
                <li key={`gap-${index}`}>{gap}</li>
              ))}
            </ul>
          ) : (
            <p className="ws-research-meta">No structured data gaps were reported.</p>
          )}
          {(widget.warnings ?? []).length > 0 ? (
            <ul className="ws-research-list-plain">
              {(widget.warnings ?? []).map((warning, index) => (
                <li key={`warning-${index}`}>Warning: {warning}</li>
              ))}
            </ul>
          ) : null}
        </div>
      );
    case "run_comparison": {
      const comparison = widget.comparison;
      if (!comparison) return <p className="ws-research-meta">No comparison snapshot is bound to this widget.</p>;
      return (
        <div className="ws-dashboard-comparison">
          <p>{comparison.summary}</p>
          <p className="ws-research-meta">
            {comparison.baseRunId} ({comparison.baseOverallRating ?? "none"}) →{" "}
            {comparison.targetRunId} ({comparison.targetOverallRating ?? "none"})
          </p>
          {comparison.dimensionDiffs.filter((item) => item.changed).length > 0 ? (
            <ul className="ws-research-list-plain">
              {comparison.dimensionDiffs.filter((item) => item.changed).map((item) => (
                <li key={item.dimension}>
                  <strong>{item.dimension.replaceAll("_", " ")}</strong>:{" "}
                  {item.baseRating ?? "—"} → {item.targetRating ?? "—"}
                </li>
              ))}
            </ul>
          ) : null}
          {comparison.warnings.length > 0 ? (
            <ul className="ws-research-list-plain">
              {comparison.warnings.map((warning, index) => (
                <li key={`cmp-warn-${index}`}>Warning: {warning}</li>
              ))}
            </ul>
          ) : null}
        </div>
      );
    }
    default:
      return <p className="ws-research-meta">Unsupported widget kind.</p>;
  }
}

export function DashboardsPanel({
  dashboard,
  loading,
  busy,
  error,
  onCreate,
  onRollback,
  onRefresh,
}: DashboardsPanelProps) {
  const view = dashboard?.currentVersion.view ?? null;

  return (
    <section className="ws-research" aria-labelledby="ws-dashboard-heading">
      <header className="ws-overview-header">
        <div>
          <span className="ws-eyebrow">Dashboard</span>
          <h1 id="ws-dashboard-heading" className="ws-overview-title">Evidence-backed project view</h1>
          <p className="ws-create-lead">
            Structured widgets rendered from validated research evidence. Ask the assistant to add notes,
            rename, refresh or restore a version — no generated frontend code is ever executed.
          </p>
        </div>
        <button type="button" className="ws-button ws-button-small" onClick={onRefresh} disabled={busy}>
          Refresh
        </button>
      </header>

      {error ? <div className="ws-chat-error" role="alert">{error}</div> : null}

      {loading ? (
        <div className="ws-state" role="status"><p>Loading dashboard…</p></div>
      ) : !dashboard || !view ? (
        <div className="ws-card ws-research-empty">
          <p>
            No dashboard is linked to this project yet. Create one from your latest completed or partial
            research run, or ask the assistant to "Create a dashboard".
          </p>
          <button type="button" className="ws-button ws-button-primary" disabled={busy} onClick={onCreate}>
            {busy ? "Working…" : "Create from latest research"}
          </button>
        </div>
      ) : (
        <>
          <div className="ws-card ws-research-detail" aria-label="Current dashboard">
            <h2>{view.title}</h2>
            <p className="ws-research-meta">
              Version {dashboard.currentVersionNumber} · source runs: {view.sourceRunIds.join(", ") || "none"}
            </p>
            {view.sections.map((section) => (
              <div className="ws-research-section" key={section.id}>
                <h3>{section.title}</h3>
                <div className="ws-dashboard-widgets">
                  {section.widgets.map((widget) => (
                    <div className="ws-dashboard-widget" key={widget.id}>
                      <h4>{widget.title}</h4>
                      <WidgetBody widget={widget} />
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>

          <div className="ws-card ws-research-section" aria-label="Dashboard versions">
            <h3>Version history</h3>
            <ul className="ws-research-list-plain">
              {dashboard.versions.map((version) => (
                <li key={version.versionNumber}>
                  <span className="ws-badge">v{version.versionNumber}</span> {version.summary}
                  {version.versionNumber < dashboard.currentVersionNumber ? (
                    <button
                      type="button"
                      className="ws-button ws-button-small"
                      disabled={busy}
                      onClick={() => onRollback(version.versionNumber)}
                    >
                      Restore v{version.versionNumber}
                    </button>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>
        </>
      )}
    </section>
  );
}
