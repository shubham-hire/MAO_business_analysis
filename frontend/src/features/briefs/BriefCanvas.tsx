import { useMemo } from "react";
import { Icon } from "../../components/Icon";
import { StatusBadge } from "../../components/runs/StatusBadge";
import { BriefTrace } from "./BriefTrace";
import { BriefReport } from "./BriefReport";
import type { CompetitorObservation, MarketDefinitionProposal, RunDetail, RunEvent, RunSummary } from "../runs/models";
import type { TabId } from "./briefsTypes";

type BriefCanvasProps = {
  detail: RunDetail;
  events: RunEvent[];
  activeTab: TabId;
  onTabChange: (tab: TabId) => void;
  onBack: () => void;
  onOpenBriefs: () => void;
  confirming: boolean;
  confirmError: string;
  onConfirmDefinition: (definition: MarketDefinitionProposal) => void;
  refinementText: string;
  onRefinementTextChange: (value: string) => void;
  onRefine: (message: string) => void;
  refining: boolean;
  refinementError: string;
  retryable: boolean;
  actionBusy: boolean;
  actionError: string;
  onRetry: () => void;
  onExport: () => void;
  runs: RunSummary[];
};

const tabs: Array<{ id: TabId; label: string }> = [
  { id: "market", label: "Market definition" },
  { id: "report", label: "Report" },
  { id: "demand", label: "Demand" },
  { id: "competitors", label: "Competitors" },
  { id: "evidence", label: "Evidence" },
  { id: "risks", label: "Risks" },
];

export function BriefCanvas({
  detail,
  events,
  activeTab,
  onTabChange,
  onBack,
  onOpenBriefs,
  confirming,
  confirmError,
  onConfirmDefinition,
  refinementText,
  onRefinementTextChange,
  onRefine,
  refining,
  refinementError,
  retryable,
  actionBusy,
  actionError,
  onRetry,
  onExport,
  runs,
}: BriefCanvasProps) {
  const definition = detail.confirmedMarketDefinition ?? detail.proposedMarketDefinition;
  const isConfirmed = Boolean(detail.confirmedMarketDefinition);
  const marketStage = detail.stages.find((stage) => stage.name === "market_statistics");
  const covered = marketStage?.coverage?.coveredDimensions ?? [];
  const missing = marketStage?.coverage?.missingDimensions ?? [];
  const competitors = detail.competitorObservations ?? [];
  const hasEvidence = detail.sources.length > 0 || detail.claims.length > 0 || detail.evidence.length > 0;

  return (
    <div className="brief-canvas">
      <header className="brief-canvas-head">
        <div className="brief-canvas-title">
          <button className="brief-back-button" type="button" onClick={onBack}><Icon name="arrowLeft" /> Briefs</button>
          <div>
            <div className="brief-eyebrow">002 / Brief workspace</div>
            <h1>{detail.productName}</h1>
            <p>{detail.intake.priceRange ? `${detail.intake.region} · ${formatPriceRange(detail.intake.priceRange)}` : detail.marketDefinition}</p>
          </div>
        </div>
        <div className="brief-canvas-actions">
          <StatusBadge status={detail.status} />
          <span className="brief-region">{detail.region}</span>
          {retryable ? (
            <button className="brief-outline" type="button" onClick={onRetry} disabled={actionBusy}>
              {actionBusy ? "Retrying…" : "Retry research"}
            </button>
          ) : null}
          {detail.report ? (
            <button className="brief-outline" type="button" onClick={onExport} disabled={actionBusy}>
              {actionBusy ? "Exporting…" : "Download PDF"}
            </button>
          ) : null}
          <button className="brief-dark-button" type="button" onClick={onOpenBriefs}>New brief</button>
        </div>
      </header>
      {actionError ? (
        <div className="brief-warning" role="alert">
          <span aria-hidden="true">!</span>
          <p>{actionError}</p>
        </div>
      ) : null}

      <div className="brief-canvas-body">
        <div className="brief-canvas-main">
          <div className="brief-tabs" role="tablist" aria-label="Brief sections">
            {tabs.map((tab) => (
              <button
                key={tab.id}
                className={`brief-tab ${activeTab === tab.id ? "is-active" : ""}`}
                type="button"
                role="tab"
                aria-selected={activeTab === tab.id}
                onClick={() => onTabChange(tab.id)}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="brief-panel" role="tabpanel">
            {activeTab === "market" ? (
              <MarketPanel
                detail={detail}
                definition={definition}
                isConfirmed={isConfirmed}
                marketStage={marketStage}
                covered={covered}
                missing={missing}
                confirming={confirming}
                confirmError={confirmError}
                onConfirmDefinition={onConfirmDefinition}
              />
            ) : null}
            {activeTab === "report" ? <BriefReport report={detail.report} /> : null}
            {activeTab === "demand" ? <DemandPanel covered={covered} missing={missing} /> : null}
            {activeTab === "competitors" ? <CompetitorsPanel detail={detail} competitors={competitors} /> : null}
            {activeTab === "evidence" ? <EvidencePanel detail={detail} hasEvidence={hasEvidence} /> : null}
            {activeTab === "risks" ? <RisksPanel detail={detail} competitors={competitors} /> : null}
          </div>
        </div>

        <BriefTrace
          detail={detail}
          events={events}
          text={refinementText}
          onTextChange={onRefinementTextChange}
          onSubmit={(event) => {
            event.preventDefault();
            if (!refinementText.trim() || refining) return;
            onRefine(refinementText.trim());
          }}
          refining={refining}
          refinementError={refinementError}
        />
      </div>

      <div className="brief-canvas-foot">
        <span>{detail.stages.filter((stage) => ["completed", "partial", "failed", "skipped"].includes(stage.state)).length} / {detail.stages.length} stages resolved</span>
        <span>{runs.length} briefs in workspace</span>
        <span>Evidence-first research workspace</span>
      </div>
    </div>
  );
}

function MarketPanel({ detail, definition, isConfirmed, marketStage, covered, missing, confirming, confirmError, onConfirmDefinition }: {
  detail: RunDetail;
  definition: RunDetail["confirmedMarketDefinition"];
  isConfirmed: boolean;
  marketStage?: RunDetail["stages"][number];
  covered: string[];
  missing: string[];
  confirming: boolean;
  confirmError: string;
  onConfirmDefinition: (definition: MarketDefinitionProposal) => void;
}) {
  const awaitingConfirmation = detail.status === "awaiting_market_confirmation" && Boolean(detail.proposedMarketDefinition);
  return (
    <div className="brief-panel-stack">
      <div className="brief-grid two">
        <section className="brief-card" aria-labelledby="market-definition-title">
          <div className="brief-card-head">
            <div><div className="brief-eyebrow">Boundaries</div><h2 id="market-definition-title">Market definition</h2></div>
            <span className={`brief-pill ${isConfirmed ? "is-confirmed" : "is-proposed"}`}>{isConfirmed ? "Confirmed" : "Proposed"}</span>
          </div>
          {definition ? (
            <>
              <div className="brief-category">{definition.category}</div>
              <dl className="brief-def-list">
                <div><dt>Included</dt><dd>{definition.includedBoundaries}</dd></div>
                <div><dt>Excluded</dt><dd>{definition.excludedBoundaries || "No exclusions were specified."}</dd></div>
              </dl>
              <div className="brief-subhead">Competitors in scope</div>
              <div className="brief-chips">
                {definition.competitors.length > 0 ? definition.competitors.map((name) => <span className="brief-chip" key={name}>{name}</span>) : <span className="field-help">No competitors were listed.</span>}
              </div>
              {awaitingConfirmation ? (
                <div className="brief-confirm-row">
                  <p className="field-help">Research starts only after you review and confirm this proposed market definition.</p>
                  <button
                    className="brief-dark-button"
                    type="button"
                    disabled={confirming}
                    onClick={() => onConfirmDefinition(detail.proposedMarketDefinition as MarketDefinitionProposal)}
                  >
                    {confirming ? "Confirming…" : "Confirm market definition"}
                  </button>
                  {confirmError ? <p className="brief-inline-error" role="alert">{confirmError}</p> : null}
                </div>
              ) : null}
            </>
          ) : <p className="brief-empty">This run does not have a proposed or confirmed market definition.</p>}
        </section>

        <aside className="brief-card" aria-labelledby="intake-title">
          <div className="brief-card-head">
            <div><div className="brief-eyebrow">Run context</div><h2 id="intake-title">Intake</h2></div>
          </div>
          <dl className="brief-def-list">
            <div><dt>Target customer</dt><dd>{detail.intake.targetCustomer}</dd></div>
            <div><dt>Region</dt><dd>{detail.intake.region}</dd></div>
            <div><dt>Price range</dt><dd>{formatPriceRange(detail.intake.priceRange)}</dd></div>
            <div><dt>Description</dt><dd>{detail.intake.productDescription}</dd></div>
          </dl>
        </aside>
      </div>

      <section className="brief-card brief-card-wide" aria-labelledby="market-stats-title">
        <div className="brief-card-head">
          <div><div className="brief-eyebrow">Process</div><h2 id="market-stats-title">Market statistics</h2></div>
          <span className={`brief-stage brief-stage-${marketStage?.state ?? "pending"}`}>{marketStage?.state ?? "pending"}</span>
        </div>
        {marketStage?.coverage ? (
          <>
            <p className="brief-lede">{marketStage.coverage.summary}</p>
            <div className="brief-coverage">
              <div>
                <div className="brief-subhead">Covered dimensions</div>
                {covered.length > 0 ? <ul className="brief-dimension-list">{covered.map((dimension) => <li key={dimension}>{formatDimension(dimension)}</li>)}</ul> : <p className="field-help">No dimensions were marked covered.</p>}
              </div>
              <div>
                <div className="brief-subhead">Missing dimensions</div>
                {missing.length > 0 ? <ul className="brief-dimension-list">{missing.map((dimension) => <li key={dimension}>{formatDimension(dimension)}</li>)}</ul> : <p className="field-help">No gaps were reported.</p>}
              </div>
            </div>
          </>
        ) : <p className="brief-empty">Market statistics have not produced a coverage report for this run.</p>}
        <div className="brief-facts">
          <span>{marketStage?.queryCount ?? 0} queries</span>
          <span>{marketStage?.modelCallCount ?? 0} model calls</span>
          <span>{marketStage?.iterations ?? 0} {marketStage?.iterations === 1 ? "round" : "rounds"}</span>
        </div>
        {marketStage?.warning ? <div className="brief-warning"><span aria-hidden="true">!</span><p>{marketStage.warning}</p></div> : null}
        {detail.warnings.length > 0 ? <div className="brief-warning"><span aria-hidden="true">!</span><p>{detail.warnings.map((warning) => warning.message).join(" ")}</p></div> : null}
      </section>
    </div>
  );
}

function DemandPanel({ covered, missing }: { covered: string[]; missing: string[] }) {
  const coveredSet = new Set(covered);
  const missingSet = new Set(missing);
  const dimensions = ["market_size", "market_growth", "regional_relevance", "demand_signal"];

  return (
    <div className="brief-panel-stack">
      <section className="brief-card">
        <div className="brief-card-head">
          <div><div className="brief-eyebrow">Demand signals</div><h2>What the market needs</h2></div>
          <span className="brief-pill is-proposed">Not collected</span>
        </div>
        <p className="brief-lede">These dimensions are derived from the market definition and the market statistics coverage report.</p>
        <div className="brief-demand-grid">
          {dimensions.map((dimension) => {
            const state = coveredSet.has(dimension) ? "covered" : missingSet.has(dimension) ? "missing" : "unknown";
            return (
              <div className={`brief-demand-card brief-demand-${state}`} key={dimension}>
                <span className="brief-demand-dot" aria-hidden="true" />
                <div className="brief-demand-body">
                  <span className="brief-subhead">{formatDimension(dimension)}</span>
                  <strong>{state === "covered" ? "Covered by market coverage" : state === "missing" ? "Reported as missing" : "Not available"}</strong>
                  <p>{state === "covered" ? "The market statistics stage marked this dimension as covered." : state === "missing" ? "The coverage report lists this dimension as missing." : "No coverage data was returned for this dimension."}</p>
                </div>
              </div>
            );
          })}
        </div>
      </section>
      <section className="brief-card">
        <div className="brief-card-head">
          <div><div className="brief-eyebrow">Research questions</div><h2>What would answer the demand question</h2></div>
        </div>
        <ol className="brief-question-list">
          <li>How large is the addressable market for this product in the selected region?</li>
          <li>How fast is the market growing, and which segments are growing fastest?</li>
          <li>How relevant is the market to the target customer, and what demand signal exists today?</li>
        </ol>
        <p className="field-help">These questions stay visible so unresolved demand gaps are not mistaken for answers.</p>
      </section>
    </div>
  );
}

function CompetitorsPanel({ detail, competitors }: { detail: RunDetail; competitors: CompetitorObservation[] }) {
  const rows = competitors ?? [];
  const userListed = rows.filter((competitor) => competitor.sourceType === "user_listed").length;
  const discovered = rows.length - userListed;
  const publishedPricing = rows.filter((competitor) => competitor.pricingStatus === "published").length;
  const unverified = rows.filter((competitor) => competitor.verificationStatus !== "verified").length;

  return (
    <div className="brief-panel-stack">
      <section className="brief-metrics" aria-label="Competitor summary">
        <BriefMetric label="Total" value={rows.length.toString().padStart(2, "0")} />
        <BriefMetric label="User-listed" value={userListed.toString().padStart(2, "0")} />
        <BriefMetric label="Discovered" value={discovered.toString().padStart(2, "0")} />
        <BriefMetric label="Published pricing" value={publishedPricing.toString().padStart(2, "0")} />
        <BriefMetric label="Unverified" value={unverified.toString().padStart(2, "0")} />
      </section>

      {rows.length === 0 ? (
        <section className="brief-card">
          <div className="brief-card-head">
            <div><div className="brief-eyebrow">Competitor research</div><h2>No observations yet</h2></div>
          </div>
          <p className="brief-empty">This run has not retained any competitor observations. When research providers are configured, pricing, features and positioning will appear here with their verification state.</p>
        </section>
      ) : (
        <>
          <div className="brief-warning">
            <span aria-hidden="true">!</span>
            <p>{rows.length} observation{rows.length === 1 ? "" : "s"} retained before verification. {publishedPricing === 0 ? "No published pricing was found for this run." : `${publishedPricing} observation${publishedPricing === 1 ? "" : "s"} have published pricing.`} Unknown values are shown as unavailable; they are not estimates.</p>
          </div>
          <div className="brief-table-wrap">
            <table className="brief-competitor-table">
              <caption className="sr-only">Competitor observations for {detail.productName}</caption>
              <thead>
                <tr>
                  <th scope="col">Competitor</th>
                  <th scope="col">Identity</th>
                  <th scope="col">Target customer</th>
                  <th scope="col">Positioning</th>
                  <th scope="col">Pricing</th>
                  <th scope="col">Availability</th>
                  <th scope="col">Features</th>
                  <th scope="col">Verification</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((competitor) => (
                  <tr key={`${competitor.competitorName}-${competitor.sourceType}`}>
                    <td className="brief-competitor-cell">
                      <strong>{competitor.competitorName}</strong>
                      <span className={`brief-source-pill brief-source-${competitor.sourceType}`}>{competitor.sourceType === "user_listed" ? "User-listed" : "Discovered"}</span>
                    </td>
                    <td>{textOrUnknown(competitor.identity)}</td>
                    <td>{textOrUnknown(competitor.targetCustomer)}</td>
                    <td>{textOrUnknown(competitor.positioning)}</td>
                    <td><PricingCell competitor={competitor} /></td>
                    <td>{textOrUnknown(competitor.regionalAvailability)}</td>
                    <td><FeaturesCell features={competitor.features} /></td>
                    <td><VerificationBadge status={competitor.verificationStatus} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

function EvidencePanel({ detail, hasEvidence }: { detail: RunDetail; hasEvidence: boolean }) {
  const verifiedClaims = detail.claims.filter((claim) => claim.verificationStatus === "verified").length;

  return (
    <div className="brief-panel-stack">
      <section className="brief-metrics" aria-label="Evidence summary">
        <BriefMetric label="Sources" value={detail.sources.length.toString().padStart(2, "0")} />
        <BriefMetric label="Claims" value={detail.claims.length.toString().padStart(2, "0")} />
        <BriefMetric label="Evidence records" value={detail.evidence.length.toString().padStart(2, "0")} />
        <BriefMetric label="Verified claims" value={verifiedClaims.toString().padStart(2, "0")} />
      </section>

      {!hasEvidence ? (
        <section className="brief-card">
          <div className="brief-card-head">
            <div><div className="brief-eyebrow">Evidence board</div><h2>No evidence collected yet</h2></div>
          </div>
          <p className="brief-empty">This run has not retained any sources, claims or evidence records yet, so the evidence board stays visibly empty rather than filling with estimates.</p>
          {detail.warnings.length > 0 ? (
            <div className="brief-warning">
              <span aria-hidden="true">!</span>
              <p>{detail.warnings.map((warning) => warning.message).join(" ")}</p>
            </div>
          ) : null}
        </section>
      ) : (
        <>
          <section className="brief-card">
            <div className="brief-card-head">
              <div><div className="brief-eyebrow">Sources</div><h2>Sources</h2></div>
              <span className="brief-count">{detail.sources.length.toString().padStart(2, "0")}</span>
            </div>
            <div className="brief-source-list">
              {detail.sources.map((source) => (
                <article className="brief-source" key={source.id}>
                  <div className="brief-source-top"><strong>{source.title}</strong><span>{source.origin}</span></div>
                  <p>{source.publisher} · Retrieved {formatDate(source.retrievalDate)}</p>
                  {source.url ? <a href={source.url} target="_blank" rel="noreferrer">{source.url}</a> : null}
                </article>
              ))}
            </div>
          </section>

          <section className="brief-card">
            <div className="brief-card-head">
              <div><div className="brief-eyebrow">Claims</div><h2>Claims</h2></div>
              <span className="brief-count">{detail.claims.length.toString().padStart(2, "0")}</span>
            </div>
            <div className="brief-claim-list">
              {detail.claims.map((claim) => (
                <article className="brief-claim" key={claim.id}>
                  <div className="brief-claim-top">
                    <p>{claim.text}</p>
                    <span className={`brief-verification brief-verification-${claim.verificationStatus}`}>{claim.verificationStatus}</span>
                  </div>
                  <div className="brief-claim-meta">
                    <span>{claim.subject} · {claim.attribute}</span>
                    {claim.evidenceGrade ? <span>Grade {claim.evidenceGrade}</span> : null}
                    {claim.year ? <span>{claim.year}</span> : null}
                  </div>
                </article>
              ))}
            </div>
          </section>

          <section className="brief-card">
            <div className="brief-card-head">
              <div><div className="brief-eyebrow">Evidence</div><h2>Excerpts</h2></div>
              <span className="brief-count">{detail.evidence.length.toString().padStart(2, "0")}</span>
            </div>
            <div className="brief-evidence-list">
              {detail.evidence.map((record) => {
                const source = detail.sources.find((item) => item.id === record.sourceId);
                const claim = detail.claims.find((item) => item.id === record.claimId);
                return (
                  <article className="brief-evidence" key={record.id}>
                    <div className="brief-evidence-top">
                      <span>{record.relation} · {record.excerptMatch}</span>
                      <span>{source?.title ?? "Source"}</span>
                    </div>
                    <blockquote>{record.excerpt}</blockquote>
                    {claim ? <p className="field-help">Claim: {claim.text}</p> : null}
                  </article>
                );
              })}
            </div>
          </section>
        </>
      )}
    </div>
  );
}

function RisksPanel({ detail, competitors }: { detail: RunDetail; competitors: CompetitorObservation[] }) {
  const risks = useMemo(() => buildRisks(detail, competitors ?? []), [detail, competitors]);

  return (
    <div className="brief-panel-stack">
      <section className="brief-card">
        <div className="brief-card-head">
          <div><div className="brief-eyebrow">Risk register</div><h2>What could change the answer</h2></div>
          <span className="brief-pill is-proposed">{risks.length} risks</span>
        </div>
        <div className="brief-risk-summary">
          <span><strong>{risks.filter((risk) => risk.severity === "high").length}</strong> high</span>
          <span><strong>{risks.filter((risk) => risk.severity === "medium").length}</strong> medium</span>
          <span><strong>{risks.filter((risk) => risk.severity === "low").length}</strong> low</span>
          <span><strong>{detail.sources.length + detail.claims.length + detail.evidence.length}</strong> evidence items</span>
        </div>
        <div className="brief-risk-list">
          {risks.map((risk) => (
            <article className={`brief-risk brief-risk-${risk.severity}`} key={risk.id}>
              <span className="brief-risk-severity" aria-hidden="true" />
              <div className="brief-risk-body">
                <div className="brief-risk-topline">
                  <strong>{risk.title}</strong>
                  <span className="brief-risk-tag">{risk.tag}</span>
                </div>
                <p>{risk.detail}</p>
              </div>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}

function buildRisks(detail: RunDetail, competitors: CompetitorObservation[]): Array<{ id: string; title: string; detail: string; severity: "high" | "medium" | "low"; tag: string }> {
  const risks: Array<{ id: string; title: string; detail: string; severity: "high" | "medium" | "low"; tag: string }> = [];

  if (!detail.confirmedMarketDefinition) {
    risks.push({ id: "definition", title: "Market definition is proposed, not confirmed", detail: "The run is awaiting confirmation before research can be treated as bounded.", severity: "medium", tag: "Definition" });
  }
  if (detail.sources.length === 0 && detail.claims.length === 0 && detail.evidence.length === 0) {
    risks.push({ id: "evidence", title: "No evidence collected", detail: "The run has no retained sources or claims to review yet.", severity: "high", tag: "Evidence" });
  }
  if (competitors.length === 0) {
    risks.push({ id: "competitors", title: "No competitor observations", detail: "The competitor table is empty. Pricing, features and positioning are unknown, not zero.", severity: "medium", tag: "Competitors" });
  }

  for (const warning of detail.warnings) {
    risks.push({ id: `warning-${warning.message}`, title: warning.message, detail: warning.stage ? `Stage: ${formatStage(warning.stage)}` : "Run warning", severity: "medium", tag: "Run" });
  }

  for (const stage of detail.stages) {
    if (!["skipped", "failed", "partial"].includes(stage.state)) continue;
    const missing = stage.coverage?.missingDimensions ?? [];
    risks.push({
      id: `stage-${stage.name}`,
      title: `${formatStage(stage.name)} is ${stage.state}`,
      detail: [stage.warning, missing.length > 0 ? `Missing dimensions: ${missing.map(formatDimension).join(", ")}` : ""].filter(Boolean).join(" ") || "The stage did not produce a complete result.",
      severity: stage.state === "failed" ? "high" : "medium",
      tag: "Stage",
    });
  }

  return risks;
}

function BriefMetric({ label, value }: { label: string; value: string }) {
  return <div className="brief-metric"><span>{label}</span><strong>{value}</strong></div>;
}

function PricingCell({ competitor }: { competitor: CompetitorObservation }) {
  if (competitor.pricingStatus === "published") {
    return <><span className="brief-price-value">{competitor.publishedPricing}</span><span className="field-help">{competitor.billingPeriod} · {competitor.currency}</span></>;
  }
  return <span className="value-unknown">{competitor.pricingStatus === "not_found" ? "Not found" : "Not available"}</span>;
}

function FeaturesCell({ features }: { features: string[] }) {
  if (features.length === 0) return <span className="value-unknown">None recorded</span>;
  return <ul className="brief-feature-list">{features.map((feature) => <li key={feature}>{feature}</li>)}</ul>;
}

function VerificationBadge({ status }: { status: CompetitorObservation["verificationStatus"] }) {
  const label = status === "verified" ? "Verified" : status === "unsupported" ? "Unsupported" : "Unchecked";
  return <span className={`brief-verification brief-verification-${status}`}>{label}</span>;
}

function textOrUnknown(value: string) {
  return value && value !== "unknown" ? value : <span className="value-unknown">Not available</span>;
}

function formatPriceRange(price: { minimum: number; maximum: number; currency: string }) {
  return `${price.currency} ${price.minimum.toLocaleString()} – ${price.maximum.toLocaleString()}`;
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat("en", { day: "numeric", month: "short", year: "numeric" }).format(new Date(value));
}

function formatDimension(value: string) {
  return value.replaceAll("_", " ");
}

function formatStage(value: string) {
  return value.replaceAll("_", " ");
}