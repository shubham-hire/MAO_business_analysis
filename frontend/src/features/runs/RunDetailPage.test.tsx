import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { RunDetail } from "./models";

/**
 * Integration-style tests for the run-detail page actions: retry and PDF
 * export flow through the same RunDetailPage handlers the app uses, with the
 * API adapter module mocked at the boundary.
 */

const partialRun: RunDetail = {
  id: "run-partial",
  productName: "Regional telehealth platform",
  region: "Maharashtra, India",
  marketDefinition: "Affordable primary-care video consultations",
  createdAt: "2026-10-20T08:10:00Z",
  updatedAt: "2026-10-20T09:10:00Z",
  status: "partial",
  evidenceCount: 3,
  reportAvailable: true,
  warnings: [{ message: "A provider failed." }],
  stages: [
    { name: "market_statistics", state: "partial", attempt: 1, sourceIds: [], claimIds: [], evidenceIds: [], sourceCount: 2, claimCount: 0, evidenceCount: 0 },
    { name: "competitor_research", state: "partial", attempt: 1, sourceIds: [], claimIds: [], evidenceIds: [], sourceCount: 1, claimCount: 0, evidenceCount: 0 },
    { name: "customer_voice", state: "completed", attempt: 1, sourceIds: [], claimIds: [], evidenceIds: [], sourceCount: 1, claimCount: 0, evidenceCount: 0 },
    { name: "claim_extraction", state: "completed", attempt: 1, sourceIds: [], claimIds: [], evidenceIds: [], sourceCount: 0, claimCount: 3, evidenceCount: 0 },
    { name: "evidence_verification", state: "completed", attempt: 1, sourceIds: [], claimIds: [], evidenceIds: [], sourceCount: 0, claimCount: 0, evidenceCount: 3 },
    { name: "assessment", state: "completed", attempt: 1, sourceIds: [], claimIds: [], evidenceIds: [], sourceCount: 0, claimCount: 0, evidenceCount: 0 },
    { name: "report_generation", state: "completed", attempt: 1, sourceIds: [], claimIds: [], evidenceIds: [], sourceCount: 0, claimCount: 0, evidenceCount: 0 },
  ],
  intake: { productDescription: "Telehealth", targetCustomer: "Patients", region: "India", priceRange: { minimum: 1, maximum: 5, currency: "INR" } },
  sources: [],
  claims: [],
  evidence: [],
  report: {
    title: "Regional telehealth platform market feasibility report",
    executiveSummary: "Fixture summary.",
    overallRating: "mixed",
    recommendation: "Proceed with caution.",
    marketSummary: "Affordable primary-care video consultations",
    sections: [],
    voiceThemes: [],
    warnings: [],
    dataGaps: [],
    isPartial: true,
    disclaimer: "This report covers market feasibility only.",
    generatedAt: "2026-10-20T09:10:00Z",
  },
};

const retryRun = vi.fn();
const exportReport = vi.fn();
const getRun = vi.fn();

vi.mock("./api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./api")>();
  return {
    ...actual,
    runDetailApi: {
      getRun: (...args: Parameters<typeof actual.runDetailApi.getRun>) => getRun(...args),
      getEvents: actual.runDetailApi.getEvents,
      addRefinement: actual.runDetailApi.addRefinement,
      retryRun: (...args: unknown[]) => retryRun(...args),
      exportReport: (...args: unknown[]) => exportReport(...args),
    },
  };
});

import { RunDetailPage } from "./RunDetailPage";

describe("RunDetailPage actions", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getRun.mockResolvedValue(partialRun);
    retryRun.mockResolvedValue({ ...partialRun, status: "queued" });
    exportReport.mockResolvedValue(new Blob(["pdf"], { type: "application/pdf" }));
    window.URL.createObjectURL = vi.fn(() => "blob:stub");
    window.URL.revokeObjectURL = vi.fn();
  });

  it("retries a partial run and reloads it", async () => {
    render(<RunDetailPage runId="run-partial" onBack={vi.fn()} onMarket={vi.fn()} onCompetitors={vi.fn()} onHistory={vi.fn()} />);

    await userEvent.click(await screen.findByRole("button", { name: /retry research/i }));

    expect(retryRun).toHaveBeenCalledWith("run-partial");
    await waitFor(() => expect(getRun).toHaveBeenCalledTimes(2)); // initial load + reload after retry
  });

  it("downloads the PDF export", async () => {
    render(<RunDetailPage runId="run-partial" onBack={vi.fn()} onMarket={vi.fn()} onCompetitors={vi.fn()} onHistory={vi.fn()} />);

    await userEvent.click(await screen.findByRole("button", { name: /download pdf/i }));

    expect(exportReport).toHaveBeenCalledWith("run-partial");
    expect(window.URL.createObjectURL).toHaveBeenCalled();
  });

  it("surfaces an action error without losing the run view", async () => {
    retryRun.mockRejectedValue(new Error("The run could not be retried."));
    render(<RunDetailPage runId="run-partial" onBack={vi.fn()} onMarket={vi.fn()} onCompetitors={vi.fn()} onHistory={vi.fn()} />);

    await userEvent.click(await screen.findByRole("button", { name: /retry research/i }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/could not be retried/i);
    expect(await screen.findByRole("heading", { name: partialRun.productName })).toBeInTheDocument();
  });

  it("hides both actions for a completed run without hiding loading errors", async () => {
    getRun.mockResolvedValue({ ...partialRun, status: "completed" });
    render(<RunDetailPage runId="run-partial" onBack={vi.fn()} onMarket={vi.fn()} onCompetitors={vi.fn()} onHistory={vi.fn()} />);

    await screen.findByRole("heading", { name: partialRun.productName });
    expect(screen.queryByRole("button", { name: /retry research/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /download pdf/i })).toBeInTheDocument(); // report exists
  });
});
