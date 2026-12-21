import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { RunDetailApi, RunsApi } from "../runs/api";
import type { RunDetail } from "../runs/models";
import { BriefsWorkspace } from "./BriefsWorkspace";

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

function makeApis(detail: RunDetail = partialRun) {
  const getRun = vi.fn(async (_runId: string) => detail);
  const retryRun = vi.fn(async (_runId: string) => ({ ...detail, status: "queued" as const }));
  const exportReport = vi.fn(async (_runId: string) => new Blob(["pdf"], { type: "application/pdf" }));
  const detailApi: RunDetailApi = {
    getRun,
    getEvents: vi.fn(async () => []),
    addRefinement: vi.fn(async () => {
      throw new Error("not used");
    }),
    retryRun,
    exportReport,
  };
  const runsApi: RunsApi = { listRuns: vi.fn(async () => []) };
  return { detailApi, runsApi, getRun, retryRun, exportReport };
}

function renderWorkspace(apis: ReturnType<typeof makeApis>) {
  return render(
    <BriefsWorkspace
      runId={partialRun.id}
      onOpenBriefs={vi.fn()}
      onOpenBrief={vi.fn()}
      runsApiProp={apis.runsApi}
      detailApiProp={apis.detailApi}
    />,
  );
}

describe("BriefsWorkspace run actions", () => {
  beforeEach(() => {
    window.URL.createObjectURL = vi.fn(() => "blob:stub");
    window.URL.revokeObjectURL = vi.fn();
  });

  it("retries a partial run and reloads it", async () => {
    const apis = makeApis();
    renderWorkspace(apis);

    await userEvent.click(await screen.findByRole("button", { name: /retry research/i }));

    expect(apis.retryRun).toHaveBeenCalledWith("run-partial");
    await waitFor(() => expect(apis.getRun).toHaveBeenCalledTimes(2));
  });

  it("downloads the PDF export", async () => {
    const apis = makeApis();
    renderWorkspace(apis);

    await userEvent.click(await screen.findByRole("button", { name: /download pdf/i }));

    expect(apis.exportReport).toHaveBeenCalledWith("run-partial");
    expect(window.URL.createObjectURL).toHaveBeenCalled();
  });

  it("surfaces an action error without losing the run view", async () => {
    const apis = makeApis();
    apis.retryRun.mockRejectedValueOnce(new Error("The run could not be retried."));
    renderWorkspace(apis);

    await userEvent.click(await screen.findByRole("button", { name: /retry research/i }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/could not be retried/i);
    expect(await screen.findByRole("heading", { name: partialRun.productName })).toBeInTheDocument();
  });

  it("hides retry for a completed run while keeping the PDF download", async () => {
    const apis = makeApis({ ...partialRun, status: "completed" });
    renderWorkspace(apis);

    await screen.findByRole("heading", { name: partialRun.productName });
    expect(screen.queryByRole("button", { name: /retry research/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /download pdf/i })).toBeInTheDocument();
  });

  it("shows the report readiness state for a run without a report", async () => {
    const apis = makeApis({ ...partialRun, reportAvailable: false, report: undefined });
    renderWorkspace(apis);

    await screen.findByRole("heading", { name: partialRun.productName });
    expect(screen.queryByRole("button", { name: /download pdf/i })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: "Report" }));
    expect(screen.getByRole("heading", { name: /report not ready yet/i })).toBeInTheDocument();
  });
});
