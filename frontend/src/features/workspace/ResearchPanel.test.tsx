import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ResearchEvent, ResearchRunDetail, ResearchRunSummary } from "./api";
import { ResearchPanel } from "./ResearchPanel";

const run: ResearchRunSummary = {
  id: "run-1",
  projectId: "proj-1",
  conversationId: null,
  status: "awaiting_market_confirmation",
  productName: "Delivery marketplace",
  region: "India",
  marketDefinition: "Local delivery market",
  createdAt: "2026-01-01T00:00:00Z",
  updatedAt: "2026-01-01T00:00:00Z",
  evidenceCount: 0,
  sourceCount: 0,
  claimCount: 0,
  verifiedClaimCount: 0,
  reportAvailable: false,
  warnings: [],
  researchRequest: { objective: "Research pricing in India", origin: "workspace" },
  researchPlan: {
    objective: "Research pricing in India",
    rationale: "Deterministic plan",
    planner: "deterministic",
    warnings: ["Financial gaps are reported explicitly."],
    tasks: [
      { id: "market", title: "Market statistics and growth", objective: "Collect sources", agentKey: "market_specialist", template: "market_research", dependsOn: [], maxRetries: 1 },
    ],
  },
  researchTasks: [
    { taskId: "market", agentKey: "market_specialist", template: "market_research", status: "pending", attempts: 0, warning: null, errorCode: null, sourceCount: 0, claimCount: 0, evidenceCount: 0 },
  ],
};

const detail: ResearchRunDetail = {
  ...run,
  status: "completed",
  reportAvailable: true,
  report: {
    title: "Market feasibility report",
    executiveSummary: "Evidence points to mixed demand.",
    overallRating: "mixed",
    recommendation: "Validate pricing with a small pilot.",
    dataGaps: ["Regulatory review is not covered."],
    warnings: [],
    isPartial: false,
  },
};

const runDetail: ResearchRunDetail = { ...run, report: null };
const partialDetail: ResearchRunDetail = { ...run, status: "partial", report: null };

const events: ResearchEvent[] = [
  { id: "event-1", runId: "run-1", type: "task.completed", timestamp: "2026-01-01T00:00:01Z", message: "Market research completed.", status: "completed", actor: "system", taskId: "market" },
];

function renderPanel(overrides: Partial<Parameters<typeof ResearchPanel>[0]> = {}) {
  const callbacks = {
    onSelectRun: vi.fn(),
    onCreateDraft: vi.fn(),
    onConfirm: vi.fn(),
    onCancel: vi.fn(),
    onRetry: vi.fn(),
    onRefresh: vi.fn(),
  };
  render(
    <ResearchPanel
      runs={[run]}
      selectedRunId={run.id}
      detail={detail}
      events={events}
      loading={false}
      busy={false}
      error=""
      {...callbacks}
      {...overrides}
    />,
  );
  return callbacks;
}

describe("ResearchPanel", () => {
  it("shows an honest empty state when no runs exist", () => {
    renderPanel({ runs: [], detail: null, selectedRunId: undefined });
    expect(screen.getByText(/No research runs are linked to this project yet/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirm & start" })).not.toBeInTheDocument();
  });

  it("creates a draft and confirms, cancels or retries based on status", async () => {
    const user = userEvent.setup();
    const callbacks = renderPanel({ detail: null });
    await user.type(screen.getByLabelText("New research objective (optional)"), "Check competitor pricing");
    await user.click(screen.getByRole("button", { name: "Create draft" }));
    expect(callbacks.onCreateDraft).toHaveBeenCalledWith("Check competitor pricing");

    await user.click(screen.getByRole("button", { name: /Delivery marketplace/ }));
    expect(callbacks.onSelectRun).toHaveBeenCalledWith("run-1");

    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(callbacks.onCancel).toHaveBeenCalledWith("run-1");
  });

  it("shows the confirmation gate for awaiting drafts and retry for failed runs", async () => {
    const user = userEvent.setup();
    const callbacks = renderPanel({ detail: runDetail });
    await user.click(screen.getByRole("button", { name: "Confirm & start" }));
    expect(callbacks.onConfirm).toHaveBeenCalledWith("run-1");

    const failed = partialDetail;
    const retryCallbacks = renderPanel({ runs: [failed], detail: failed });
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(retryCallbacks.onRetry).toHaveBeenCalledWith("run-1");
  });

  it("renders report summary, plan tasks, warnings and live events", () => {
    renderPanel();
    expect(screen.getByText(/Market feasibility report/)).toBeInTheDocument();
    expect(screen.getByText(/Evidence points to mixed demand/)).toBeInTheDocument();
    expect(screen.getByText(/Validate pricing with a small pilot/)).toBeInTheDocument();
    expect(screen.getByText(/Regulatory review is not covered/)).toBeInTheDocument();
    expect(screen.getByText("Market statistics and growth")).toBeInTheDocument();
    expect(screen.getByText("Market research completed.")).toBeInTheDocument();
    expect(screen.getByText("Financial gaps are reported explicitly.")).toBeInTheDocument();
  });
});
