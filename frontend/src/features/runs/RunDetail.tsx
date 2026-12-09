import { useState } from "react";
import type { CompetitorObservation, CustomerVoiceTheme, ReportSection, RunDetail as RunDetailModel, StageResult } from "./models";
import { Icon } from "../../components/Icon";
import { StatusBadge } from "../../components/runs/StatusBadge";

type RunDetailProps = {
  run: RunDetailModel;
  onBack: () => void;
  retryable?: boolean;
  actionBusy?: boolean;
  actionError?: string;
  onRetry?: () => void;
  onExport?: () => void;
  onMarket?: () => void;
  onCompetitors?: () => void;
  onHistory?: () => void;
};

type TabKey = "summary" | "report" | "evidence" | "market" | "competitors" | "history";

export function RunDetail({ run, onBack, retryable = false, actionBusy = false, actionError, onRetry, onExport, onMarket, onCompetitors, onHistory }: RunDetailProps) {
  const competitors = run.competitorObservations ?? [];
  const [activeTab, setActiveTab] = useState<TabKey>("summary");
  const tabs: { key: TabKey; label: string; enabled: boolean }[] = [
      { key: "summary", label: "Summary", enabled: true },
      { key: "report", label: "Report", enabled: Boolean(run.report) },
      { key: "evidence", label: "Evidence", enabled: run.claims.length > 0 },
      { key: "market", label: "Market", enabled: Boolean(onMarket) },
      { key: "competitors", label: "Competitors", enabled: Boolean(onCompetitors) },
      { key: "history", label: "History", enabled: Boolean(onHistory) },
    ];
  return (
    <main className="run-detail-page">
      <button className="back-link" type="button" onClick={onBack}><Icon name="arrowLeft" /> Back to runs</button>
      <section className="run-detail-header">
<div><div className="section-marker section-marker-dark">003 / Run overview</div><h1>{run.productName}</h1><p>{run.marketDefinition}</p></div>
        <div className="run-detail-status">
          <StatusBadge status={run.status} /><span>{run.region}</span>
          {run.report ? (
            <button className="button button-dark" type="button" onClick={onExport} disabled={actionBusy}>
              {actionBusy ? "Exporting…" : "Download PDF"}
            </button>
          ) : null}
          {retryable && onRetry ? (
            <button className="button button-light" type="button" onClick={onRetry} disabled={actionBusy}>
              {actionBusy ? "Retrying…" : "Retry research"}
            </button>
          ) : null}
        </div>
      </section>
      {actionError ? <div className="detail-empty detail-provider-warning" role="alert"><Icon name="alertTriangle" /><p>{actionError}</p></div> : null}

      <div className="run-detail-tabs" role="tablist" aria-label="Run sections">
              {tabs.map((tab) => (
          <button
            key={tab.key}
            className={activeTab === tab.key ? "run-tab run-tab-active" : "run-tab"}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.key}
            disabled={!tab.enabled}
            onClick={() => {
              if (tab.key === "market" && onMarket) return onMarket();
              if (tab.key === "competitors" && onCompetitors) return onCompetitors();
              if (tab.key === "history" && onHistory) return onHistory();
              if (tab.enabled) setActiveTab(tab.key);
            }}
          >
            {tab.label}
          </button>
        ))}
        <span className="run-tab-note">Sections unlock as data is collected.</span>
      </div>

{activeTab === "summary" ? (
        <div className="run-detail-grid">
          <section className="detail-panel detail-progress" aria-labelledby="run-progress-title">
            <div className="detail-panel-heading"><div><div className="section-marker section-marker-dark">Process</div><h2 id="run-progress-title">Research stages</h2></div><span className="detail-count">{stageCountLabel(run.stages)}</span></div>
            <div className="stage-list">{run.stages.map((stage) => <StageRow key={stage.name} stage={stage} />)}</div>
          </section>

          <section className="detail-panel detail-evidence" aria-labelledby="evidence-title">
            <div className="detail-panel-heading"><div><div className="section-marker section-marker-dark">Artifacts</div><h2 id="evidence-title">What exists</h2></div><span className="evidence-total">{run.verifiedClaimCount ?? 0}</span></div>
            <div className="artifact-counts"><ArtifactCount label="Sources" value={run.sourceCount ?? run.sources.length} /><ArtifactCount label="Claims" value={run.claimCount ?? run.claims.length} /><ArtifactCount label="Evidence records" value={run.evidenceCount ?? run.evidence.length} /><ArtifactCount label="Verified claims" value={run.verifiedClaimCount ?? run.claims.filter((claim) => claim.verificationStatus === "verified").length} /><ArtifactCount label="Competitors" value={competitors.length} /></div>
            {competitors.length > 0 ? <CompetitorSummary observations={competitors} /> : null}
                        {run.voiceThemes && run.voiceThemes.length > 0 ? <VoiceThemeSummary themes={run.voiceThemes} /> : null}
                        {run.warnings.length > 0 ? <div className="detail-empty detail-provider-warning"><Icon name="alertTriangle" /><p>{run.warnings[0].message}</p></div> : run.sources.length === 0 ? <div className="detail-empty"><Icon name="search" /><p>No external evidence has been collected for this run yet.</p></div> : <div className="evidence-summary"><strong>{run.sources.length} source snapshots retained</strong><p>Source material is stored with the run so later verification can be replayed.</p></div>}
          </section>
        </div>
      ) : null}

      {activeTab === "report" && run.report ? <ReportView report={run.report} /> : null}
      {activeTab === "evidence" ? <EvidenceView run={run} /> : null}

      <footer className="run-detail-footer"><span>Created {formatDate(run.createdAt)}</span><span>Updated {formatDate(run.updatedAt)}</span><span>{run.reportAvailable ? "Report available · snapshot ready" : "Report not available"}</span></footer>
    </main>
  );
}

function ReportView({ report }: { report: NonNullable<RunDetailModel["report"]> }) {
  return (
    <section className="report-view" aria-label="Feasibility report">
      <header className="report-header">
        <div>
          <div className="section-marker section-marker-dark">REPORT</div>
          <h2>{report.title}</h2>
        </div>
        <span className={`report-rating rating-${report.overallRating}`}>{formatDimension(report.overallRating)}</span>
      </header>
      {report.isPartial ? <div className="detail-empty detail-provider-warning"><span aria-hidden="true">!</span><p>This report is partial: some research stages finished with warnings.</p></div> : null}
      <div className="detail-panel report-summary-panel">
        <h3>Executive summary</h3>
        <p>{report.executiveSummary}</p>
        <h3>Recommendation</h3>
        <p>{report.recommendation}</p>
        <h3>Market definition</h3>
        <p>{report.marketSummary}</p>
      </div>
      <div className="report-sections">
        {report.sections.map((section) => <ReportSectionView key={section.dimension} section={section} />)}
      </div>
      {report.voiceThemes && report.voiceThemes.length > 0 ? (
        <div className="detail-panel report-gaps">
          <h3>Customer voice</h3>
          <ul>{report.voiceThemes.map((theme) => <li key={theme.theme}>{theme.theme} — {theme.mentionCount} of {theme.sampleSize} sources{theme.sentiment !== "unknown" ? ` (${theme.sentiment})` : ""}</li>)}</ul>
        </div>
      ) : null}
      {report.dataGaps.length > 0 ? (
        <div className="detail-panel report-gaps">
          <h3>Data gaps</h3>
          <ul>{report.dataGaps.map((gap) => <li key={gap}>{gap}</li>)}</ul>
        </div>
      ) : null}
      <p className="report-disclaimer">{report.disclaimer}</p>
    </section>
  );
}

function ReportSectionView({ section }: { section: ReportSection }) {
  return (
    <article className="detail-panel report-section" data-testid={`report-section-${section.dimension}`}>
      <header className="report-section-header">
        <h3>{formatDimension(section.dimension)}</h3>
        <span className={`report-rating rating-${section.rating}`}>{formatDimension(section.rating)}</span>
      </header>
      <p>{section.explanation}</p>
      {section.citations.length > 0 ? (
        <ul className="report-citations">
          {section.citations.map((citation) => (
            <li key={citation.evidenceId}>
              <a href={citation.url} target="_blank" rel="noreferrer">{citation.sourceTitle}</a>
              <span className="citation-meta">{citation.relation}{citation.evidenceGrade ? ` · grade ${citation.evidenceGrade}` : ""}</span>
              <blockquote>{citation.excerpt}</blockquote>
            </li>
          ))}
        </ul>
      ) : null}
      {section.dataGaps.length > 0 ? <span className="stage-gap">Missing: {section.dataGaps.map((gap) => gap).join(" ")}</span> : null}
    </article>
  );
}

function EvidenceView({ run }: { run: RunDetailModel }) {
  const sourceById = new Map(run.sources.map((source) => [source.id, source]));
  return (
    <section className="evidence-view" aria-label="Claims and evidence">
      {run.claims.map((claim) => {
        const records = run.evidence.filter((record) => record.claimId === claim.id);
        return (
          <article className="detail-panel evidence-claim" key={claim.id} data-testid={`claim-${claim.id}`}>
            <header className="report-section-header">
              <h3>{claim.text}</h3>
              <span className={`report-rating rating-${claim.verificationStatus === "verified" ? "favourable" : "unfavourable"}`}>{claim.verificationStatus}</span>
            </header>
            <p className="citation-meta">{claim.attribute}{claim.region ? ` · ${claim.region}` : ""}{claim.year ? ` · ${claim.year}` : ""}{claim.evidenceGrade ? ` · grade ${claim.evidenceGrade}` : ""}</p>
            {records.length > 0 ? (
              <ul className="report-citations">
                {records.map((record) => {
                  const source = sourceById.get(record.sourceId);
                  return (
                    <li key={record.id}>
                      {source ? <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a> : <span>{record.sourceId}</span>}
                      <span className="citation-meta">{record.relation} · {record.excerptMatch} match</span>
                      <blockquote>{record.excerpt}</blockquote>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <div className="detail-empty"><span aria-hidden="true">—</span><p>No evidence record matched this claim against stored source text.</p></div>
            )}
          </article>
        );
      })}
    </section>
  );
}

function CompetitorSummary({ observations }: { observations: CompetitorObservation[] }) {
  return <div className="competitor-summary"><strong>Competitor observations</strong>{observations.map((observation) => <div className="competitor-observation" key={observation.competitorName}><span>{observation.competitorName}</span><span>{observation.pricingStatus === "published" ? observation.publishedPricing : "Price not published"}</span></div>)}</div>;
}

function VoiceThemeSummary({ themes }: { themes: CustomerVoiceTheme[] }) {
  return (
    <div className="competitor-summary" aria-label="Customer voice themes">
      <strong>Customer voice themes</strong>
      {themes.map((theme) => (
        <div className="competitor-observation" key={theme.theme} data-testid="voice-theme">
          <span>{theme.theme}</span>
          <span>{theme.mentionCount} / {theme.sampleSize} sources</span>
        </div>
      ))}
    </div>
  );
}

function StageRow({ stage }: { stage: StageResult }) {
  const labels: Record<string, string> = { market_statistics: "Market statistics", competitor_research: "Competitor research", customer_voice: "Customer voice", claim_extraction: "Claim extraction", evidence_verification: "Evidence verification", assessment: "Feasibility assessment", report_generation: "Report generation" };
  const descriptions: Record<string, string> = { market_statistics: "Figures with year, region and market definition.", competitor_research: "Products, features and published pricing.", customer_voice: "Optional permitted public feedback.", claim_extraction: "Source material turned into stable claims.", evidence_verification: "Excerpts checked against stored source text.", assessment: "Seven dimensions using verified claims.", report_generation: "Decision-support report artifact." };
  const hasMetadata = stage.queryCount !== undefined || stage.modelCallCount !== undefined || stage.iterations !== undefined;
  const missing = stage.coverage?.missingDimensions ?? [];
  return <div className="detail-stage"><span className={`stage-marker stage-${stage.state}`}>{stage.state === "completed" ? <Icon name="check" /> : stage.state === "skipped" ? "–" : stage.name.slice(0, 2).toUpperCase()}</span><div><strong>{labels[stage.name] || stage.name}</strong><p>{stage.warning || descriptions[stage.name] || "Stage status from the orchestration service."}</p>{hasMetadata ? <span className="stage-meta" data-testid={`${stage.name}-progress`}>{stage.queryCount ?? 0} queries · {stage.modelCallCount ?? 0} model calls{stage.iterations ? ` · ${stage.iterations} rounds` : ""}</span> : null}{missing.length > 0 ? <span className="stage-gap" data-testid={`${stage.name}-coverage-gap`}>Missing: {missing.map(formatDimension).join(", ")}</span> : null}</div><span className="stage-state">{stage.state}</span></div>;
}

function formatDimension(value: string) {
  return value.replaceAll("_", " ");
}

function ArtifactCount({ label, value }: { label: string; value: number }) {
  return <div><span>{label}</span><strong>{value.toString().padStart(2, "0")}</strong></div>;
}

function stageCountLabel(stages: StageResult[]) {
  const terminal = stages.filter((stage) => ["completed", "partial", "failed", "skipped"].includes(stage.state)).length;
  return `${terminal} / ${stages.length}`;
}

function formatDate(date: string) {
  return new Intl.DateTimeFormat("en", { day: "numeric", month: "short", year: "numeric" }).format(new Date(date));
}
