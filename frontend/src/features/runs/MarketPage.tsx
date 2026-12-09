import { useCallback, useEffect, useState } from "react";
import { Icon } from "../../components/Icon";
import { StatusBadge } from "../../components/runs/StatusBadge";
import { runDetailApi } from "./api";
import type { RunDetailApi } from "./api";
import type { RunDetail as RunDetailModel } from "./models";
import { SectionEmpty, SectionError, SectionLoading } from "./RunSectionState";

type MarketPageProps = {
  runId: string;
  onBack: () => void;
  onCompetitors: () => void;
  onHistory: () => void;
  api?: RunDetailApi;
};

export function MarketPage({ runId, onBack, onCompetitors, onHistory, api = runDetailApi }: MarketPageProps) {
  const [detail, setDetail] = useState<RunDetailModel>();
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const next = await api.getRun(runId);
      setDetail(next);
      setError("");
    } catch {
      setError("We could not load this run's market definition.");
    }
  }, [api, runId]);

  useEffect(() => {
    let active = true;
    api.getRun(runId).then((next) => {
      if (!active) return;
      setDetail(next);
      setError("");
    }).catch(() => {
      if (active) setError("We could not load this run's market definition.");
    });
    return () => {
      active = false;
    };
  }, [api, runId]);

  if (error && !detail) return <main className="run-section-page"><SectionError message={error} onRetry={() => void load()} /></main>;
  if (!detail) return <main className="run-section-page"><SectionLoading label="Loading market definition…" /></main>;

  const definition = detail.confirmedMarketDefinition ?? detail.proposedMarketDefinition;
  const marketStage = detail.stages.find((stage) => stage.name === "market_statistics");
  const covered = marketStage?.coverage?.coveredDimensions ?? [];
  const missing = marketStage?.coverage?.missingDimensions ?? [];
  const isConfirmed = Boolean(detail.confirmedMarketDefinition);

  return (
    <main className="run-section-page run-market-page">
      <button className="back-link" type="button" onClick={onBack}><Icon name="arrowLeft" /> Back to run</button>

      <header className="run-section-header">
        <div>
          <div className="section-marker section-marker-dark">004 / Market definition</div>
          <h1>{detail.productName}</h1>
          <p>{detail.marketDefinition}</p>
        </div>
        <div className="run-section-status">
          <StatusBadge status={detail.status} />
          <span>{detail.region}</span>
        </div>
      </header>

      <div className="run-section-grid">
        <section className="detail-panel" aria-labelledby="definition-title">
          <div className="detail-panel-heading">
            <div><div className="section-marker section-marker-dark">Boundaries</div><h2 id="definition-title">Market definition</h2></div>
            <span className="detail-count">{definition ? (isConfirmed ? "Confirmed" : "Proposed") : "Missing"}</span>
          </div>
          {definition ? (
            <div className="definition-body">
              <p className="definition-category">{definition.category}</p>
              <dl className="definition-list">
                <div><dt>Included</dt><dd>{definition.includedBoundaries}</dd></div>
                <div><dt>Excluded</dt><dd>{definition.excludedBoundaries || "No exclusions were specified."}</dd></div>
              </dl>
              <div className="definition-competitors">
                <div className="panel-subheading">Competitors in scope</div>
                {definition.competitors.length > 0 ? (
                  <ul className="definition-competitor-list">
                    {definition.competitors.map((name) => <li key={name}>{name}</li>)}
                  </ul>
                ) : (
                  <p className="field-help">No competitors were listed.</p>
                )}
                {definition.competitorReasons && Object.keys(definition.competitorReasons).length > 0 ? (
                  <dl className="definition-reasons">
                    {Object.entries(definition.competitorReasons).map(([name, reason]) => (
                      <div key={name}><dt>{name}</dt><dd>{reason}</dd></div>
                    ))}
                  </dl>
                ) : null}
              </div>
            </div>
          ) : (
            <SectionEmpty title="No market definition yet">This run does not have a proposed or confirmed market definition.</SectionEmpty>
          )}
        </section>

        <aside className="run-section-sidebar">
          <section className="detail-panel" aria-labelledby="context-title">
            <div className="detail-panel-heading">
              <div><div className="section-marker section-marker-dark">Run context</div><h2 id="context-title">Intake</h2></div>
            </div>
            <dl className="definition-list">
              <div><dt>Target customer</dt><dd>{detail.intake.targetCustomer}</dd></div>
              <div><dt>Region</dt><dd>{detail.intake.region}</dd></div>
              <div><dt>Price range</dt><dd>{formatPriceRange(detail.intake.priceRange)}</dd></div>
              <div><dt>Description</dt><dd>{detail.intake.productDescription}</dd></div>
            </dl>
          </section>

          <section className="detail-panel" aria-labelledby="status-title">
            <div className="detail-panel-heading">
              <div><div className="section-marker section-marker-dark">Run</div><h2 id="status-title">Status</h2></div>
            </div>
            <div className="run-section-status-row"><StatusBadge status={detail.status} /></div>
            <p>{detail.reportAvailable ? "A report artifact is available for this run." : "No report artifact exists for this run yet."}</p>
            <p className="field-help">Created {formatDate(detail.createdAt)} · Updated {formatDate(detail.updatedAt)}</p>
          </section>
        </aside>
      </div>

      <section className="detail-panel run-section-wide" aria-labelledby="stats-title">
        <div className="detail-panel-heading">
          <div><div className="section-marker section-marker-dark">Process</div><h2 id="stats-title">Market statistics</h2></div>
          <span className={`stage-state stage-${marketStage?.state ?? "pending"}`}>{marketStage?.state ?? "pending"}</span>
        </div>
        {marketStage?.coverage ? (
          <>
            <p className="panel-lede">{marketStage.coverage.summary}</p>
            <div className="coverage-grid">
              <div className="coverage-column">
                <div className="panel-subheading">Covered dimensions</div>
                {covered.length > 0 ? (
                  <ul className="dimension-list">
                    {covered.map((dimension) => <li key={dimension} className="dimension dimension-covered">{formatDimension(dimension)}</li>)}
                  </ul>
                ) : (
                  <p className="field-help">No dimensions were marked covered.</p>
                )}
              </div>
              <div className="coverage-column">
                <div className="panel-subheading">Missing dimensions</div>
                {missing.length > 0 ? (
                  <ul className="dimension-list">
                    {missing.map((dimension) => <li key={dimension} className="dimension dimension-missing">{formatDimension(dimension)}</li>)}
                  </ul>
                ) : (
                  <p className="field-help">No gaps were reported.</p>
                )}
              </div>
            </div>
          </>
        ) : (
          <SectionEmpty title="No coverage snapshot yet">Market statistics have not produced a coverage report for this run.</SectionEmpty>
        )}
        <div className="stage-facts">
          <span>{marketStage?.queryCount ?? 0} queries</span>
          <span>{marketStage?.modelCallCount ?? 0} model calls</span>
          <span>{marketStage?.iterations ?? 0} {marketStage?.iterations === 1 ? "round" : "rounds"}</span>
        </div>
        {marketStage?.warning ? <div className="run-warning"><Icon name="alertTriangle" /><p>{marketStage.warning}</p></div> : null}
        {detail.warnings.length > 0 ? (
          <div className="run-warning"><Icon name="alertTriangle" /><p>{detail.warnings.map((warning) => warning.message).join(" ")}</p></div>
        ) : null}
      </section>

      <div className="run-section-actions">
        <button className="button button-dark" type="button" onClick={onCompetitors}>Competitor research <Icon name="arrowUpRight" /></button>
        <button className="button button-light" type="button" onClick={onHistory}>View run history</button>
      </div>
    </main>
  );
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