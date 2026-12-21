import type { DimensionRating, ReportArtifact, ReportSection } from "../runs/models";

export function BriefReport({ report }: { report?: ReportArtifact }) {
  if (!report) {
    return (
      <div className="brief-panel-stack">
        <section className="brief-card">
          <div className="brief-card-head">
            <div><div className="brief-eyebrow">Feasibility report</div><h2>Report not ready yet</h2></div>
            <span className="brief-pill is-proposed">Pending</span>
          </div>
          <p className="brief-empty">The feasibility report appears here once the research stages finish and report generation completes.</p>
        </section>
      </div>
    );
  }

  return (
    <div className="brief-panel-stack">
      <section className="brief-card" aria-label="Feasibility report">
        <div className="brief-card-head">
          <div>
            <div className="brief-eyebrow">Feasibility report</div>
            <h2>{report.title}</h2>
          </div>
          <RatingBadge rating={report.overallRating} />
        </div>
        {report.isPartial ? (
          <div className="brief-warning">
            <span aria-hidden="true">!</span>
            <p>This report is partial: some research stages finished with warnings.</p>
          </div>
        ) : null}
        <dl className="brief-def-list brief-report-summary">
          <div><dt>Executive summary</dt><dd>{report.executiveSummary}</dd></div>
          <div><dt>Recommendation</dt><dd>{report.recommendation}</dd></div>
          <div><dt>Market definition</dt><dd>{report.marketSummary}</dd></div>
        </dl>
      </section>

      {report.sections.length > 0 ? (
        <section className="brief-card" aria-labelledby="report-dimensions-title">
          <div className="brief-card-head">
            <div><div className="brief-eyebrow">Assessment</div><h2 id="report-dimensions-title">Dimensions</h2></div>
            <span className="brief-count">{report.sections.length.toString().padStart(2, "0")}</span>
          </div>
          <div className="brief-report-sections">
            {report.sections.map((section) => <ReportSectionCard key={section.dimension} section={section} />)}
          </div>
        </section>
      ) : null}

      {report.voiceThemes && report.voiceThemes.length > 0 ? (
        <section className="brief-card" aria-labelledby="report-voice-title">
          <div className="brief-card-head">
            <div><div className="brief-eyebrow">Customer voice</div><h2 id="report-voice-title">What customers say</h2></div>
            <span className="brief-count">{report.voiceThemes.length.toString().padStart(2, "0")}</span>
          </div>
          <div className="brief-report-list">
            {report.voiceThemes.map((theme) => (
              <article className="brief-report-item" key={theme.theme}>
                <div className="brief-claim-top">
                  <p><strong>{theme.theme}</strong></p>
                  <span className="brief-claim-meta">{theme.mentionCount} of {theme.sampleSize} sources{theme.sentiment !== "unknown" ? ` · ${theme.sentiment}` : ""}</span>
                </div>
                <p className="brief-report-text">{theme.summary}</p>
              </article>
            ))}
          </div>
        </section>
      ) : null}

      {report.dataGaps.length > 0 ? (
        <section className="brief-card" aria-labelledby="report-gaps-title">
          <div className="brief-card-head">
            <div><div className="brief-eyebrow">Open questions</div><h2 id="report-gaps-title">Data gaps</h2></div>
            <span className="brief-count">{report.dataGaps.length.toString().padStart(2, "0")}</span>
          </div>
          <ul className="brief-report-gaps">
            {report.dataGaps.map((gap) => <li key={gap}>{gap}</li>)}
          </ul>
        </section>
      ) : null}

      <p className="brief-report-disclaimer">{report.disclaimer}</p>
    </div>
  );
}

function ReportSectionCard({ section }: { section: ReportSection }) {
  return (
    <article className="brief-report-section" data-testid={`report-section-${section.dimension}`}>
      <header className="brief-report-section-head">
        <h3>{formatDimension(section.dimension)}</h3>
        <RatingBadge rating={section.rating} />
      </header>
      <p className="brief-report-text">{section.explanation}</p>
      {section.citations.length > 0 ? (
        <ul className="brief-report-citations">
          {section.citations.map((citation) => (
            <li key={citation.evidenceId}>
              <a href={citation.url} target="_blank" rel="noreferrer">{citation.sourceTitle}</a>
              <span className="brief-claim-meta">{citation.relation}{citation.evidenceGrade ? ` · grade ${citation.evidenceGrade}` : ""}</span>
              <blockquote>{citation.excerpt}</blockquote>
            </li>
          ))}
        </ul>
      ) : null}
      {section.dataGaps.length > 0 ? <p className="brief-report-gap">Missing: {section.dataGaps.join(" ")}</p> : null}
    </article>
  );
}

function RatingBadge({ rating }: { rating: DimensionRating }) {
  return <span className={`brief-report-rating brief-report-rating-${rating}`}>{formatDimension(rating)}</span>;
}

function formatDimension(value: string) {
  return value.replaceAll("_", " ");
}
