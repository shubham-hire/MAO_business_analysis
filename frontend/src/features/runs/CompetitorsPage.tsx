import { useCallback, useEffect, useState } from "react";
import { Icon } from "../../components/Icon";
import { runDetailApi } from "./api";
import type { RunDetailApi } from "./api";
import type { CompetitorObservation, RunDetail as RunDetailModel } from "./models";
import { SectionEmpty, SectionError, SectionLoading } from "./RunSectionState";

type CompetitorsPageProps = {
  runId: string;
  onBack: () => void;
  onMarket: () => void;
  onHistory: () => void;
  api?: RunDetailApi;
};

export function CompetitorsPage({ runId, onBack, onMarket, onHistory, api = runDetailApi }: CompetitorsPageProps) {
  const [detail, setDetail] = useState<RunDetailModel>();
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const next = await api.getRun(runId);
      setDetail(next);
      setError("");
    } catch {
      setError("We could not load this run's competitor research.");
    }
  }, [api, runId]);

  useEffect(() => {
    let active = true;
    api.getRun(runId).then((next) => {
      if (!active) return;
      setDetail(next);
      setError("");
    }).catch(() => {
      if (active) setError("We could not load this run's competitor research.");
    });
    return () => {
      active = false;
    };
  }, [api, runId]);

  if (error && !detail) return <main className="run-section-page"><SectionError message={error} onRetry={() => void load()} /></main>;
  if (!detail) return <main className="run-section-page"><SectionLoading label="Loading competitor research…" /></main>;

  const competitors = detail.competitorObservations ?? [];
  const userListed = competitors.filter((competitor) => competitor.sourceType === "user_listed").length;
  const discovered = competitors.length - userListed;
  const publishedPricing = competitors.filter((competitor) => competitor.pricingStatus === "published").length;
  const unverified = competitors.filter((competitor) => competitor.verificationStatus !== "verified").length;

  return (
    <main className="run-section-page run-competitors-page">
      <button className="back-link" type="button" onClick={onBack}><Icon name="arrowLeft" /> Back to run</button>

      <header className="run-section-header">
        <div>
          <div className="section-marker section-marker-dark">005 / Competitor research</div>
          <h1>{detail.productName}</h1>
          <p>Competitive observations, pricing status and verification state.</p>
        </div>
        <div className="run-section-status">
          <span className="detail-count">{competitors.length.toString().padStart(2, "0")} observations</span>
        </div>
      </header>

      <div className="run-section-metrics" aria-label="Competitor summary">
        <Metric label="Total" value={competitors.length.toString().padStart(2, "0")} />
        <Metric label="User-listed" value={userListed.toString().padStart(2, "0")} />
        <Metric label="Discovered" value={discovered.toString().padStart(2, "0")} />
        <Metric label="Published pricing" value={publishedPricing.toString().padStart(2, "0")} />
        <Metric label="Unverified" value={unverified.toString().padStart(2, "0")} />
      </div>

      {competitors.length === 0 ? (
        <SectionEmpty title="No competitor observations yet">
          This run has not retained any competitor observations. When research providers are configured, pricing, features and positioning will appear here with their verification state.
        </SectionEmpty>
      ) : (
        <>
          <div className="run-warning">
            <Icon name="alertTriangle" />
            <p>
              {competitors.length} observation{competitors.length === 1 ? "" : "s"} retained before verification.{" "}
              {publishedPricing === 0
                ? "No published pricing was found for this run."
                : `${publishedPricing} observation${publishedPricing === 1 ? "" : "s"} have published pricing.`}{" "}
              Unknown values are shown as unavailable; they are not estimates.
            </p>
          </div>

          <div className="table-wrap">
            <table className="competitor-table">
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
                {competitors.map((competitor) => (
                  <tr key={`${competitor.competitorName}-${competitor.sourceType}`}>
                    <td className="competitor-cell">
                      <strong>{competitor.competitorName}</strong>
                      <span className={`source-pill source-${competitor.sourceType}`}>
                        {competitor.sourceType === "user_listed" ? "User-listed" : "Discovered"}
                      </span>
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

          <div className="run-section-actions">
            <button className="button button-dark" type="button" onClick={onMarket}>Market definition <Icon name="arrowUpRight" /></button>
            <button className="button button-light" type="button" onClick={onHistory}>View run history</button>
          </div>
        </>
      )}
    </main>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="run-section-metric">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function PricingCell({ competitor }: { competitor: CompetitorObservation }) {
  if (competitor.pricingStatus === "published") {
    return (
      <>
        <span className="price-value">{competitor.publishedPricing}</span>
        <span className="field-help">{competitor.billingPeriod} · {competitor.currency}</span>
      </>
    );
  }
  return <span className="value-unknown">{competitor.pricingStatus === "not_found" ? "Not found" : "Not available"}</span>;
}

function FeaturesCell({ features }: { features: string[] }) {
  if (features.length === 0) return <span className="value-unknown">None recorded</span>;
  return <ul className="feature-list">{features.map((feature) => <li key={feature}>{feature}</li>)}</ul>;
}

function VerificationBadge({ status }: { status: CompetitorObservation["verificationStatus"] }) {
  const label = status === "verified" ? "Verified" : status === "unsupported" ? "Unsupported" : "Unchecked";
  return <span className={`verification-pill verification-${status}`}>{label}</span>;
}

function textOrUnknown(value: string) {
  return value && value !== "unknown" ? value : <span className="value-unknown">Not available</span>;
}