import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ResearchRunSummary, RunComparison } from "./api";
import { formatComparisonMarkdown } from "./comparisonMarkdown";
import { RunComparisonPanel } from "./RunComparisonPanel";

const runs: ResearchRunSummary[] = [
  {
    id: "run-2",
    projectId: "proj-1",
    conversationId: null,
    status: "completed",
    productName: "Demo",
    region: "India",
    marketDefinition: "SaaS",
    createdAt: "2026-12-25T10:00:00Z",
    updatedAt: "2026-12-25T10:05:00Z",
    evidenceCount: 3,
    sourceCount: 3,
    claimCount: 3,
    verifiedClaimCount: 3,
    reportAvailable: true,
    warnings: [],
    researchRequest: null,
    researchPlan: null,
    researchTasks: [],
  },
  {
    id: "run-1",
    projectId: "proj-1",
    conversationId: null,
    status: "completed",
    productName: "Demo",
    region: "India",
    marketDefinition: "SaaS",
    createdAt: "2026-12-20T10:00:00Z",
    updatedAt: "2026-12-20T10:05:00Z",
    evidenceCount: 2,
    sourceCount: 2,
    claimCount: 2,
    verifiedClaimCount: 2,
    reportAvailable: true,
    warnings: [],
    researchRequest: null,
    researchPlan: null,
    researchTasks: [],
  },
];

const sampleDiff: RunComparison = {
  projectId: "proj-1",
  baseRunId: "run-1",
  targetRunId: "run-2",
  baseStatus: "completed",
  targetStatus: "completed",
  baseCreatedAt: "2026-12-20T10:00:00Z",
  targetCreatedAt: "2026-12-25T10:00:00Z",
  baseOverallRating: "mixed",
  targetOverallRating: "favourable",
  addedClaims: [
    {
      status: "added",
      matchKey: "saas:demand:india:2025",
      subject: "SaaS",
      attribute: "demand",
      baseText: null,
      targetText: "Strong SME demand in 2025.",
      baseValue: null,
      targetValue: null,
      baseUnit: null,
      targetUnit: null,
      baseCurrency: null,
      targetCurrency: null,
      baseYear: null,
      targetYear: 2025,
      baseRegion: null,
      targetRegion: "India",
      baseGrade: null,
      targetGrade: "B",
      baseSourceUrl: null,
      targetSourceUrl: "https://example.com/demand",
      numericConflict: false,
    },
  ],
  removedClaims: [],
  changedClaims: [
    {
      status: "changed",
      matchKey: "saas:market_size:india:2025",
      subject: "SaaS",
      attribute: "market_size",
      baseText: "Market size $10B.",
      targetText: "Market size $12B.",
      baseValue: 10,
      targetValue: 12,
      baseUnit: "USD B",
      targetUnit: "USD B",
      baseCurrency: null,
      targetCurrency: null,
      baseYear: 2025,
      targetYear: 2025,
      baseRegion: "India",
      targetRegion: "India",
      baseGrade: "B",
      targetGrade: "A",
      baseSourceUrl: "https://example.com/a",
      targetSourceUrl: "https://example.com/b",
      numericConflict: true,
    },
  ],
  unchangedClaimCount: 1,
  dimensionDiffs: [
    {
      dimension: "market_size_and_growth",
      baseRating: "mixed",
      targetRating: "favourable",
      changed: true,
      baseExplanation: "Initial",
      targetExplanation: "Stronger",
    },
  ],
  warnings: [],
  summary: "1 added, 0 removed, 1 changed verified claim(s), 1 unchanged; 1 feasibility dimension rating(s) changed.",
};

describe("RunComparisonPanel", () => {
  it("asks for two runs when project has fewer than two", () => {
    render(
      <RunComparisonPanel
        runs={[runs[0]]}
        comparison={null}
        loading={false}
        error=""
        onCompare={vi.fn()}
      />,
    );
    expect(screen.getByText(/at least two research runs/i)).toBeInTheDocument();
  });

  it("submits selected runs and filters rendered claim differences", async () => {
    const user = userEvent.setup();
    const onCompare = vi.fn();
    render(
      <RunComparisonPanel
        runs={runs}
        comparison={sampleDiff}
        loading={false}
        error=""
        onCompare={onCompare}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Compare runs" }));
    expect(onCompare).toHaveBeenCalledWith("run-1", "run-2");
    expect(screen.getByText(/numeric delta/i)).toBeInTheDocument();
    expect(screen.getByText(/Strong SME demand/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "added" }));
    expect(screen.getByText(/Strong SME demand/i)).toBeInTheDocument();
    expect(screen.queryByText(/Market size \$10B/i)).not.toBeInTheDocument();
  });

  it("pins comparisons to the dashboard and formats Markdown export", async () => {
    const user = userEvent.setup();
    const onPin = vi.fn();
    render(
      <RunComparisonPanel
        runs={runs}
        comparison={sampleDiff}
        loading={false}
        error=""
        onCompare={vi.fn()}
        onPin={onPin}
      />,
    );
    await user.click(screen.getByRole("button", { name: "Pin to dashboard" }));
    expect(onPin).toHaveBeenCalledWith("run-1", "run-2");

    const markdown = formatComparisonMarkdown(sampleDiff);
    expect(markdown).toContain("# Run Comparison: run-1 vs run-2");
    expect(markdown).toContain("## Feasibility Dimensions");
    expect(markdown).toContain("numeric delta");
    expect(markdown).toContain("https://example.com/demand");
  });
});
