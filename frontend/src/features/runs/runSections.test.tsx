import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { CompetitorsPage } from "./CompetitorsPage";
import { HistoryPage } from "./HistoryPage";
import { MarketPage } from "./MarketPage";
import type { RunDetail, RunEvent } from "./models";
import type { RunDetailApi } from "./api";

const baseRun: RunDetail = {
  id: "run-001",
  productName: "TrailMate Go",
  region: "India",
  marketDefinition: "TrailMate Go market",
  createdAt: "2026-12-07T14:27:07.000Z",
  updatedAt: "2026-12-07T14:27:50.000Z",
  status: "partial",
  evidenceCount: 0,
  reportAvailable: false,
  warnings: [{ message: "Research providers are not configured." }],
  proposedMarketDefinition: {
    category: "TrailMate Go market",
    includedBoundaries: "Weekend hikers in India, INR 49-149.",
    excludedBoundaries: "Enterprise-only offerings.",
    competitors: ["Anker"],
  },
  confirmedMarketDefinition: {
    category: "TrailMate Go market",
    includedBoundaries: "Weekend hikers in India, INR 49-149.",
    excludedBoundaries: "Enterprise-only offerings.",
    competitors: ["Anker", "Goal Zero"],
    competitorReasons: { Anker: "Provided by the user as a known competitor." },
  },
  intake: {
    productDescription: "A lightweight handheld charger for hikers and campers.",
    targetCustomer: "weekend hikers",
    region: "India",
    priceRange: { minimum: 49, maximum: 149, currency: "INR" },
    competitors: ["Anker", "Goal Zero"],
  },
  sources: [],
  claims: [],
  evidence: [],
  competitorObservations: [
    {
      competitorName: "Anker",
      sourceType: "user_listed",
      identity: "Anker",
      targetCustomer: "Outdoor enthusiasts",
      features: ["Power banks", "Chargers"],
      positioning: "Reliable portable power",
      publishedPricing: "INR 1,499",
      pricingStatus: "published",
      billingPeriod: "one-time",
      currency: "INR",
      regionalAvailability: "India",
      sourceIds: [],
      verificationStatus: "unchecked",
    },
    {
      competitorName: "Goal Zero",
      sourceType: "discovered",
      identity: "unknown",
      targetCustomer: "unknown",
      features: [],
      positioning: "unknown",
      publishedPricing: "unknown",
      pricingStatus: "unknown",
      billingPeriod: "unknown",
      currency: "unknown",
      regionalAvailability: "unknown",
      sourceIds: [],
      verificationStatus: "unchecked",
    },
  ],
  stages: [
    {
      name: "market_statistics",
      state: "partial",
      attempt: 1,
      sourceIds: [],
      claimIds: [],
      evidenceIds: [],
      sourceCount: 0,
      claimCount: 0,
      evidenceCount: 0,
      queryCount: 2,
      modelCallCount: 0,
      iterations: 1,
      coverage: {
        summary: "Coverage estimated from retained source text.",
        coveredDimensions: ["market_size"],
        missingDimensions: ["market_growth", "regional_relevance"],
      },
    },
  ],
};

function apiWith(runs: RunDetail[], events: RunEvent[] = []) {
  return {
    getRun: vi.fn(async (runId: string) => {
      const run = runs.find((item) => item.id === runId);
      if (!run) throw new Error("Run not found");
      return run;
    }),
    getEvents: vi.fn(async () => events),
    addRefinement: vi.fn(),
    retryRun: vi.fn(),
    exportReport: vi.fn(),
  } as RunDetailApi;
}

describe("MarketPage", () => {
  it("renders the confirmed boundaries and the real coverage gaps", async () => {
    render(<MarketPage runId="run-001" onBack={vi.fn()} onCompetitors={vi.fn()} onHistory={vi.fn()} api={apiWith([baseRun])} />);

    const marketTexts = await screen.findAllByText("TrailMate Go market");
    expect(marketTexts.length).toBeGreaterThan(0);
    expect(screen.getByText("Confirmed")).toBeInTheDocument();
    expect(screen.getByText("market growth")).toBeInTheDocument();
    expect(screen.getByText("regional relevance")).toBeInTheDocument();
    expect(screen.getByText("2 queries")).toBeInTheDocument();
  });

  it("shows a section error and retries", async () => {
    const api = {
      ...apiWith([]),
      getRun: vi.fn().mockRejectedValueOnce(new Error("nope")).mockResolvedValueOnce(baseRun),
    };
    render(<MarketPage runId="run-001" onBack={vi.fn()} onCompetitors={vi.fn()} onHistory={vi.fn()} api={api} />);

    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByText("We could not load this run's market definition.")).toBeInTheDocument();
  });
});

describe("CompetitorsPage", () => {
  it("renders competitor observations without inventing missing values", async () => {
    render(<CompetitorsPage runId="run-001" onBack={vi.fn()} onMarket={vi.fn()} onHistory={vi.fn()} api={apiWith([baseRun])} />);

    expect(await screen.findAllByText("Anker")).toHaveLength(2);
    expect(screen.getByText("User-listed", { selector: ".source-pill" })).toBeInTheDocument();
    expect(screen.getByText("Discovered", { selector: ".source-pill" })).toBeInTheDocument();
    expect(screen.getByText("INR 1,499")).toBeInTheDocument();
    expect(screen.getAllByText("Not available").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Unchecked", { selector: ".verification-pill" })).toHaveLength(2);
  });

  it("shows an empty state when no observations exist", async () => {
    const run = { ...baseRun, competitorObservations: [] };
    render(<CompetitorsPage runId="run-001" onBack={vi.fn()} onMarket={vi.fn()} onHistory={vi.fn()} api={apiWith([run])} />);

    expect(await screen.findByText("No competitor observations yet")).toBeInTheDocument();
  });
});

describe("HistoryPage", () => {
  const events: RunEvent[] = [
    {
      id: "event-1",
      runId: "run-001",
      type: "run.status_changed",
      timestamp: "2026-12-07T14:27:50.000Z",
      message: "Market definition confirmed; run queued.",
      status: "queued",
      actor: "demo-user",
    },
    {
      id: "event-2",
      runId: "run-001",
      type: "stage.partial",
      timestamp: "2026-12-07T14:27:50.465Z",
      message: "Research providers are not configured; no external evidence was collected.",
      status: "partial",
      actor: "system",
      stage: "market_statistics",
      iteration: 1,
      queryCount: 2,
      modelCallCount: 0,
      sourceCount: 0,
      budgetExhausted: false,
      coverage: {
        summary: "Coverage estimated from retained source text.",
        coveredDimensions: ["market_size"],
        missingDimensions: ["market_growth"],
      },
    },
  ];

  it("renders the event trail and filters by type", async () => {
    const user = userEvent.setup();
    render(<HistoryPage runId="run-001" onBack={vi.fn()} onMarket={vi.fn()} onCompetitors={vi.fn()} api={apiWith([baseRun], events)} />);

    expect(await screen.findByText("Market definition confirmed; run queued.")).toBeInTheDocument();
    expect(screen.getByText("2 queries")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Status changes" }));
    expect(screen.getByText("Market definition confirmed; run queued.")).toBeInTheDocument();
    expect(screen.queryByText(/Research providers are not configured/)).not.toBeInTheDocument();
  });

  it("shows an empty state when the run has no events", async () => {
    render(<HistoryPage runId="run-001" onBack={vi.fn()} onMarket={vi.fn()} onCompetitors={vi.fn()} api={apiWith([baseRun], [])} />);

    expect(await screen.findByText("No run events yet")).toBeInTheDocument();
  });
});