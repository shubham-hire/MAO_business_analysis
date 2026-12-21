import { sampleRuns } from "./fixtures";
import { getToken } from "../auth/auth";
import type { MarketDefinitionProposal, ProductIntake, RunDetail, RunEvent, RunSummary, StageResult } from "./models";

export interface RunsApi {
  listRuns(): Promise<RunSummary[]>;
}

export interface RunCreationApi {
  createRun(input: ProductIntake): Promise<RunSummary>;
  confirmMarketDefinition(runId: string, definition: MarketDefinitionProposal): Promise<RunSummary>;
}

export interface RunDetailApi {
  getRun(runId: string): Promise<RunDetail>;
  getEvents(runId: string, after?: string): Promise<RunEvent[]>;
  addRefinement(runId: string, message: string): Promise<RunEvent>;
  retryRun(runId: string): Promise<RunSummary>;
  exportReport(runId: string): Promise<Blob>;
}

/** Fixture-backed adapter until GET /runs is available from the API. */
export const fixtureRunsApi: RunsApi = {
  async listRuns() {
    await new Promise((resolve) => window.setTimeout(resolve, 350));
    return sampleRuns;
  },
};

const createdRuns = new Map<string, RunSummary>();
const fixtureRefinements = new Map<string, RunEvent[]>();

export const fixtureRunCreationApi: RunCreationApi = {
  async createRun(input) {
    await new Promise((resolve) => window.setTimeout(resolve, 350));
    const id = `draft-${Date.now()}`;
    const proposedMarketDefinition: MarketDefinitionProposal = {
      category: `${input.productName || "Product"} market`,
      includedBoundaries: `Products serving ${input.targetCustomer} in ${input.region}, priced between ${input.priceRange.currency} ${input.priceRange.minimum} and ${input.priceRange.maximum}.`,
      excludedBoundaries: "Enterprise-only offerings, unrelated categories and markets outside the selected region.",
      competitors: input.competitors || [],
    };
    const run = {
      id,
      productName: input.productName || "Untitled product idea",
      region: input.region,
      marketDefinition: "Market definition proposed; confirmation required",
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      status: "awaiting_market_confirmation" as const,
      evidenceCount: 0,
      reportAvailable: false,
      warnings: [],
      proposedMarketDefinition,
    };
    createdRuns.set(id, run);
    return run;
  },
  async confirmMarketDefinition(runId, definition) {
    await new Promise((resolve) => window.setTimeout(resolve, 350));
    const existing = createdRuns.get(runId);
    if (!existing) throw new Error("This research draft could not be found.");
    const confirmed = {
      ...existing,
      status: "queued" as const,
      marketDefinition: definition.category,
      proposedMarketDefinition: definition,
      confirmedMarketDefinition: definition,
      updatedAt: new Date().toISOString(),
    };
    createdRuns.set(runId, confirmed);
    return confirmed;
  },
};

const fixtureStages = (run: RunSummary): StageResult[] => {
  const names = ["market_statistics", "competitor_research", "customer_voice", "claim_extraction", "evidence_verification", "assessment", "report_generation"];
  return names.map((name, index) => ({
    name,
    state: name === "customer_voice" ? "skipped" : run.status === "completed" ? "completed" : index === 0 && run.status === "running" ? "running" : run.status === "partial" && index < 2 ? "partial" : "pending",
    attempt: 1,
    sourceIds: [],
    claimIds: [],
    evidenceIds: [],
    sourceCount: 0,
    claimCount: 0,
    evidenceCount: 0,
  }));
};

export const fixtureRunDetailApi: RunDetailApi = {
  async getRun(runId) {
    await new Promise((resolve) => window.setTimeout(resolve, 180));
    const run = createdRuns.get(runId) || sampleRuns.find((item) => item.id === runId);
    if (!run) throw new Error("Run not found");
    const report = run.reportAvailable ? fixtureReport(run) : undefined;
    const claim = run.reportAvailable ? fixtureClaim() : undefined;
    return {
      ...run,
      stages: fixtureStages(run),
      intake: { productDescription: "Fixture run", targetCustomer: "Unknown", region: run.region, priceRange: { minimum: 0, maximum: 0, currency: "INR" } },
      sources: [],
      claims: claim ? [claim] : [],
      evidence: [],
      voiceThemes: report ? fixtureVoiceThemes() : undefined,
      assessment: report
        ? {
            overallRating: report.overallRating,
            summary: report.executiveSummary,
            recommendation: report.recommendation,
            items: report.sections.map((section) => ({
              dimension: section.dimension,
              rating: section.rating,
              explanation: section.explanation,
              supportingClaimIds: [],
              contradictingClaimIds: [],
              dataGaps: section.dataGaps,
              confidenceNote: "",
            })),
            generatedAt: report.generatedAt,
          }
        : undefined,
      report,
    };
  },
  async getEvents(runId) {
    return fixtureRefinements.get(runId) ?? [];
  },
  async addRefinement(runId, message) {
    await new Promise((resolve) => window.setTimeout(resolve, 120));
    const event: RunEvent = {
      id: `refinement-${Date.now()}`,
      runId,
      type: "run.refinement",
      timestamp: new Date().toISOString(),
      message: message.trim(),
      status: "recorded",
      actor: "user",
    };
    fixtureRefinements.set(runId, [...(fixtureRefinements.get(runId) ?? []), event]);
    return event;
  },
  async retryRun(runId) {
    await new Promise((resolve) => window.setTimeout(resolve, 350));
    const run = createdRuns.get(runId) || sampleRuns.find((item) => item.id === runId);
    if (!run) throw new Error("Run not found");
    return { ...run, status: "queued" as const, updatedAt: new Date().toISOString() };
  },
  async exportReport(runId) {
    await new Promise((resolve) => window.setTimeout(resolve, 350));
    const run = createdRuns.get(runId) || sampleRuns.find((item) => item.id === runId);
    if (!run || !run.reportAvailable) throw new Error("Report not available");
    return new Blob([`Fixture PDF export stub for ${run.productName}`], { type: "application/pdf" });
  },
};

function fixtureVoiceThemes() {
  return [
    {
      theme: "pricing concerns",
      summary: "2 of 3 retained sources mention pricing concerns.",
      mentionCount: 2,
      sampleSize: 3,
      excerpts: [],
      sourceIds: [],
      sentiment: "negative" as const,
    },
  ];
}

const DIMENSIONS = ["market_size_and_growth", "competitive_intensity", "pricing_viability", "customer_demand", "differentiation_opportunity", "market_access", "evidence_confidence"] as const;

function fixtureReport(run: RunSummary) {
  return {
    title: `${run.productName} market feasibility report`,
    executiveSummary: "Fixture report for offline UI development; no live research data is used.",
    overallRating: "mixed" as const,
    recommendation: "Fixture recommendation: close the data gaps below before making a decision.",
    marketSummary: run.marketDefinition,
    sections: DIMENSIONS.map((dimension) => ({
      dimension,
      rating: "insufficient_evidence" as const,
      explanation: "Fixture explanation: this dimension has no verified claims in the offline fixture.",
      citations: [],
      dataGaps: ["Collect verified evidence for this dimension."],
    })),
    voiceThemes: fixtureVoiceThemes(),
    warnings: run.warnings.map((warning) => warning.message),
    dataGaps: ["Collect verified evidence for every dimension."],
    isPartial: run.status === "partial",
    disclaimer: "This report covers market feasibility only. It is decision support, not a decision.",
    generatedAt: run.updatedAt,
  };
}

function fixtureClaim() {
  return {
    id: "claim-fixture-1",
    stableKey: "fixture:claim-1",
    text: "Independent retailers reported repeat delivery demand.",
    subject: "Fixture product",
    attribute: "demand_signal",
    region: "India",
    claimType: "source_reported_fact",
    sourceIds: [],
    evidenceIds: [],
    verificationStatus: "verified" as const,
    evidenceGrade: "C" as const,
  };
}

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getToken();
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers || {}),
    },
  });
  if (response.status === 401) throw new Error("Your session expired. Sign in again to continue.");
  if (!response.ok) throw new Error(`API request failed (${response.status})`);
  return response.json() as Promise<T>;
}

export const httpRunsApi: RunsApi = {
  listRuns: () => request<RunSummary[]>("/runs"),
};

export const httpRunCreationApi: RunCreationApi = {
  createRun: (input) => request<RunSummary>("/runs", { method: "POST", body: JSON.stringify(input) }),
  confirmMarketDefinition: (runId, definition) => request<RunSummary>(`/runs/${runId}/market-definition`, { method: "POST", body: JSON.stringify(definition) }),
};

export const httpRunDetailApi: RunDetailApi = {
  getRun: (runId) => request<RunDetail>(`/runs/${runId}`),
  getEvents: (runId, after) => request<{ events: RunEvent[] }>(`/runs/${runId}/events${after ? `?after=${encodeURIComponent(after)}` : ""}`).then((result) => result.events),
  addRefinement: (runId, message) => request<RunEvent>(`/runs/${runId}/refinements`, { method: "POST", body: JSON.stringify({ message }) }),
  retryRun: (runId) => request<RunSummary>(`/runs/${runId}/retry`, { method: "POST" }),
  exportReport: async (runId) => {
    const token = getToken();
    const response = await fetch(`${apiBaseUrl}/runs/${runId}/export`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!response.ok) throw new Error(`Report export failed (${response.status})`);
    return response.blob();
  },
};

export const runsApi: RunsApi = apiBaseUrl ? httpRunsApi : fixtureRunsApi;
export const runCreationApi: RunCreationApi = apiBaseUrl ? httpRunCreationApi : fixtureRunCreationApi;
export const runDetailApi: RunDetailApi = apiBaseUrl ? httpRunDetailApi : fixtureRunDetailApi;
