import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { RunDetail } from "./RunDetail";
import type { RunDetail as RunDetailModel } from "./models";

const run: RunDetailModel = {
  id: "run-001",
  productName: "Sustainable packaging subscription",
  region: "India",
  marketDefinition: "B2B recurring packaging for small food businesses",
  createdAt: "2026-10-12T09:30:00Z",
  updatedAt: "2026-10-15T15:45:00Z",
  status: "completed",
  evidenceCount: 1,
  reportAvailable: true,
  warnings: [],
  sourceCount: 2,
  claimCount: 3,
  verifiedClaimCount: 2,
  stages: [
    { name: "market_statistics", state: "completed" as const, attempt: 1, sourceIds: ["source-1"], claimIds: [], evidenceIds: [], sourceCount: 1, claimCount: 0, evidenceCount: 0, iterations: 2, queryCount: 2, modelCallCount: 2, coverage: { summary: "Coverage reviewed.", coveredDimensions: ["market_size"], missingDimensions: ["market_growth"] } },
    { name: "competitor_research", state: "completed" as const, attempt: 1, sourceIds: ["source-2"], claimIds: [], evidenceIds: [], sourceCount: 1, claimCount: 0, evidenceCount: 0 },
    { name: "customer_voice", state: "skipped" as const, attempt: 1, sourceIds: [], claimIds: [], evidenceIds: [], sourceCount: 0, claimCount: 0, evidenceCount: 0 },
    { name: "claim_extraction", state: "completed" as const, attempt: 1, sourceIds: [], claimIds: ["claim-1"], evidenceIds: [], sourceCount: 0, claimCount: 1, evidenceCount: 0 },
    { name: "evidence_verification", state: "completed" as const, attempt: 1, sourceIds: [], claimIds: [], evidenceIds: ["evidence-1"], sourceCount: 0, claimCount: 0, evidenceCount: 1 },
    { name: "assessment", state: "completed" as const, attempt: 1, sourceIds: [], claimIds: ["claim-1"], evidenceIds: ["evidence-1"], sourceCount: 0, claimCount: 1, evidenceCount: 1 },
    { name: "report_generation", state: "completed" as const, attempt: 1, sourceIds: [], claimIds: [], evidenceIds: [], sourceCount: 0, claimCount: 0, evidenceCount: 0 },
  ],
  intake: { productDescription: "Sustainable packaging", targetCustomer: "Food businesses", region: "India", priceRange: { minimum: 10, maximum: 20, currency: "INR" } },
  sources: [{ id: "source-1", title: "Market note", url: "https://example.com/market", publisher: "Example Press", retrievalDate: "2026-10-14T10:00:00Z", contentHash: "abc", origin: "offline_fixture", provider: "offline" }],
  claims: [{ id: "claim-1", stableKey: "source:claim-1", text: "Repeat demand grew among retailers.", subject: "Sustainable packaging subscription", attribute: "demand_signal", region: "India", claimType: "source_reported_fact", sourceIds: ["source-1"], evidenceIds: ["evidence-1"], verificationStatus: "verified" as const, evidenceGrade: "C" as const }],
  evidence: [{ id: "evidence-1", claimId: "claim-1", sourceId: "source-1", excerpt: "Repeat demand grew among retailers.", relation: "supports" as const, excerptMatch: "exact" as const }],
  competitorObservations: [{ competitorName: "Known Co", sourceType: "user_listed", identity: "Known Co marketplace", targetCustomer: "Independent retailers", features: ["delivery"], positioning: "For local retailers", publishedPricing: "INR 999/month", pricingStatus: "published", billingPeriod: "monthly", currency: "INR", regionalAvailability: "India", sourceIds: ["source-1"], verificationStatus: "unchecked" }],
  voiceThemes: [{ theme: "pricing concerns", summary: "Price is a recurring complaint.", mentionCount: 2, sampleSize: 3, excerpts: [], sourceIds: ["source-1"], sentiment: "negative" as const }],
  assessment: {
    overallRating: "mixed" as const,
    summary: "Two dimensions scored.",
    recommendation: "Proceed with caution.",
    items: [
      { dimension: "customer_demand" as const, rating: "favourable" as const, explanation: "One supporting verified claim.", supportingClaimIds: ["claim-1"], contradictingClaimIds: [], dataGaps: [], confidenceNote: "1 verified claim." },
      { dimension: "competitive_intensity" as const, rating: "insufficient_evidence" as const, explanation: "No verified claims.", supportingClaimIds: [], contradictingClaimIds: [], dataGaps: ["Collect competitor research."], confidenceNote: "" },
    ],
    generatedAt: "2026-10-15T15:45:00Z",
  },
  report: {
    title: "Sustainable packaging subscription market feasibility report",
    executiveSummary: "Assessment used one verified claim.",
    overallRating: "mixed" as const,
    recommendation: "Proceed with caution.",
    marketSummary: "B2B recurring packaging for small food businesses",
    sections: [
      { dimension: "customer_demand" as const, rating: "favourable" as const, explanation: "One supporting verified claim.", citations: [{ claimId: "claim-1", evidenceId: "evidence-1", sourceId: "source-1", sourceTitle: "Market note", url: "https://example.com/market", excerpt: "Repeat demand grew among retailers.", relation: "supports" as const, evidenceGrade: "C" as const }], dataGaps: [] },
      { dimension: "competitive_intensity" as const, rating: "insufficient_evidence" as const, explanation: "No verified claims.", citations: [], dataGaps: ["Collect competitor research."] },
    ],
    warnings: [],
    dataGaps: ["Collect competitor research."],
    isPartial: false,
    disclaimer: "This report covers market feasibility only. It is decision support, not a decision.",
    generatedAt: "2026-10-15T15:45:00Z",
  },
};

describe("RunDetail", () => {
  it("shows concrete run state and verified claim count", () => {
    render(<RunDetail run={run} onBack={vi.fn()} onMarket={vi.fn()} onCompetitors={vi.fn()} onHistory={vi.fn()} />);

    expect(screen.getByRole("heading", { name: run.productName })).toBeInTheDocument();
    expect(screen.getByText("Verified claims")).toBeInTheDocument();
    expect(screen.getByText(/Report available/)).toBeInTheDocument();
    expect(screen.getByTestId("market_statistics-progress")).toHaveTextContent("2 queries · 2 model calls");
    expect(screen.getByTestId("market_statistics-coverage-gap")).toHaveTextContent("Missing: market growth");
    expect(screen.getByText("Known Co")).toBeInTheDocument();
    expect(screen.getByText("INR 999/month")).toBeInTheDocument();
    expect(screen.getByText("Customer voice themes")).toBeInTheDocument();
    expect(screen.getByTestId("voice-theme")).toHaveTextContent("pricing concerns");
    expect(screen.getByTestId("voice-theme")).toHaveTextContent("2 / 3 sources");
  });

  it("renders the report with ratings, citations and disclaimer on the Report tab", async () => {
    render(<RunDetail run={run} onBack={vi.fn()} />);
    const report = run.report!;

    await userEvent.click(screen.getByRole("tab", { name: "Report" }));

    expect(screen.getByRole("heading", { name: report.title })).toBeInTheDocument();
    expect(screen.getByText("Proceed with caution.")).toBeInTheDocument();
    expect(screen.getByTestId("report-section-customer_demand")).toHaveTextContent("favourable");
    expect(screen.getByTestId("report-section-competitive_intensity")).toHaveTextContent("insufficient evidence");
    const citation = screen.getByRole("link", { name: "Market note" });
    expect(citation).toHaveAttribute("href", "https://example.com/market");
    expect(screen.getByText(/decision support/)).toBeInTheDocument();
  });

  it("lists claims and their evidence on the Evidence tab", async () => {
    render(<RunDetail run={run} onBack={vi.fn()} />);

    await userEvent.click(screen.getByRole("tab", { name: "Evidence" }));

    expect(screen.getByTestId("claim-claim-1")).toHaveTextContent("Repeat demand grew among retailers.");
    expect(screen.getByTestId("claim-claim-1")).toHaveTextContent("verified");
    expect(screen.getByText(/supports · exact match/i)).toBeInTheDocument();
  });

  it("keeps the Report tab disabled when the run has no report artifact", () => {
    render(<RunDetail run={{ ...run, report: undefined, claims: [] }} onBack={vi.fn()} />);

    expect(screen.getByRole("tab", { name: "Report" })).toBeDisabled();
    expect(screen.getByRole("tab", { name: "Evidence" })).toBeDisabled();
  });
});

describe("RunDetail actions", () => {
  it("shows Download PDF when a report exists and calls onExport", async () => {
    const onExport = vi.fn();
    render(<RunDetail run={run} onBack={vi.fn()} onExport={onExport} />);

    const download = screen.getByRole("button", { name: /download pdf/i });
    expect(download).toBeEnabled();
    await userEvent.click(download);
    expect(onExport).toHaveBeenCalled();
  });

  it("shows Retry research only for partial or failed runs", async () => {
    const onRetry = vi.fn();
    const { unmount } = render(<RunDetail run={{ ...run, status: "partial" }} onBack={vi.fn()} retryable onRetry={onRetry} />);

    await userEvent.click(screen.getByRole("button", { name: /retry research/i }));
    expect(onRetry).toHaveBeenCalled();
    unmount();

    render(<RunDetail run={run} onBack={vi.fn()} retryable={false} onRetry={onRetry} />);
    expect(screen.queryByRole("button", { name: /retry research/i })).not.toBeInTheDocument();
  });

  it("disables actions while busy and surfaces action errors", () => {
    render(
      <RunDetail run={{ ...run, status: "failed" }} onBack={vi.fn()} retryable actionBusy actionError="The run could not be retried." onRetry={vi.fn()} onExport={vi.fn()} />
    );

    expect(screen.getByRole("button", { name: /retrying…/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /exporting…/i })).toBeDisabled();
    expect(screen.getByRole("alert")).toHaveTextContent(/could not be retried/i);
  });
});
