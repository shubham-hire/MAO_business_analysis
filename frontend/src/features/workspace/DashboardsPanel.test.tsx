import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { DashboardDetail, DashboardViewWidget } from "./api";
import { DashboardsPanel } from "./DashboardsPanel";

const citation = {
  claimId: "claim-1",
  evidenceId: "ev-1",
  sourceId: "src-1",
  sourceTitle: "Commerce Institute report",
  publisher: "Commerce Institute",
  url: "https://example.org/report",
  excerpt: "The local delivery market in India grew 18% in 2025.",
  relation: "supports" as const,
  evidenceGrade: "B",
};

const widgets: DashboardViewWidget[] = [
  {
    id: "ratings", kind: "rating_overview", title: "Feasibility ratings", runId: "run-1",
    ratings: [{ dimension: "market_size_and_growth", rating: "favourable", explanation: "Verified growth.", dataGaps: [] }],
  },
  {
    id: "metric", kind: "metric_card", title: "Market growth", runId: "run-1",
    metric: {
      claimId: "claim-1", claimText: "The local delivery market in India grew 18% in 2025.",
      value: 18, unit: "percent", currency: null, year: 2025, period: null, region: "India",
      evidenceGrade: "B", citation,
    },
  },
  {
    id: "claims", kind: "claim_list", title: "Verified claims", runId: "run-1",
    claims: [{ id: "claim-1", text: "Verified claim text", claimType: "source_reported_fact", evidenceGrade: "B", citations: [citation] }],
  },
  {
    id: "evidence", kind: "evidence_table", title: "Source excerpts", runId: "run-1",
    evidence: [{ claimId: "claim-1", claimText: "Verified claim text", evidenceGrade: "B", citation }],
  },
  {
    id: "competitors", kind: "competitor_table", title: "Competitors", runId: "run-1",
    competitors: [{ competitorName: "Store A", positioning: "unknown", publishedPricing: "unknown", pricingStatus: "unknown", sourceIds: ["src-1"] }],
  },
  {
    id: "themes", kind: "voice_themes", title: "Customer voice", runId: "run-1",
    themes: [{ theme: "Delivery reliability", mentionCount: 3, sampleSize: 4, sentiment: "positive" }],
  },
  {
    id: "gaps", kind: "gap_list", title: "Data gaps", runId: "run-1",
    gaps: ["No regulatory claims."], warnings: ["Coverage incomplete."], isPartial: true,
  },
  {
    id: "note", kind: "note", title: "Note", runId: null,
    noteText: "<script>alert(1)</script> Focus on pricing", attribution: "system",
  },
  {
    id: "cmp", kind: "run_comparison", title: "Run delta", runId: "run-2",
    comparison: {
      projectId: "proj-1",
      baseRunId: "run-1",
      targetRunId: "run-2",
      baseStatus: "completed",
      targetStatus: "completed",
      baseCreatedAt: "2026-01-01T00:00:00Z",
      targetCreatedAt: "2026-01-02T00:00:00Z",
      baseOverallRating: "mixed",
      targetOverallRating: "favourable",
      addedClaims: [],
      removedClaims: [],
      changedClaims: [],
      unchangedClaimCount: 1,
      dimensionDiffs: [
        {
          dimension: "market_size_and_growth",
          baseRating: "mixed",
          targetRating: "favourable",
          changed: true,
          baseExplanation: "Old",
          targetExplanation: "New",
        },
      ],
      warnings: [],
      summary: "0 added, 0 removed, 0 changed verified claim(s), 1 unchanged; 1 feasibility dimension rating(s) changed.",
    },
  },
];

const detail: DashboardDetail = {
  id: "dash-1",
  projectId: "proj-1",
  currentVersionNumber: 2,
  createdAt: "2026-01-01T00:00:00Z",
  updatedAt: "2026-01-02T00:00:00Z",
  versions: [
    { versionNumber: 2, summary: "Added note", createdAt: "2026-01-02T00:00:00Z", createdBy: "user-1", restoredFromVersionNumber: null },
    { versionNumber: 1, summary: "Created from run", createdAt: "2026-01-01T00:00:00Z", createdBy: "user-1", restoredFromVersionNumber: null },
  ],
  currentVersion: {
    versionNumber: 2,
    summary: "Added note",
    createdAt: "2026-01-02T00:00:00Z",
    createdBy: "user-1",
    restoredFromVersionNumber: null,
    document: { title: "Founder view", sections: [{ id: "s1", title: "Overview", widgets: widgets.map(({ id, kind, title }) => ({ id, kind, title })) }] },
    view: {
      title: "Founder view",
      sourceRunIds: ["run-1"],
      resolvedAt: "2026-01-02T00:00:00Z",
      sections: [{ id: "s1", title: "Overview", widgets }],
    },
  },
};

function renderPanel(overrides: Partial<Parameters<typeof DashboardsPanel>[0]> = {}) {
  const callbacks = {
    onCreate: vi.fn(),
    onRollback: vi.fn(),
    onRefresh: vi.fn(),
  };
  const view = render(
    <DashboardsPanel
      dashboard={detail}
      loading={false}
      busy={false}
      error=""
      {...callbacks}
      {...overrides}
    />,
  );
  return { container: view.container, ...callbacks };
}

describe("DashboardsPanel", () => {
  it("renders all fixed widget kinds with citations and no HTML injection", () => {
    const { container } = renderPanel();
    expect(screen.getByRole("heading", { name: "Founder view" })).toBeInTheDocument();
    expect(screen.getByText("18 percent")).toBeInTheDocument();
    expect(screen.getByText("favourable")).toBeInTheDocument();
    expect(screen.getAllByText(/Verified claim text/).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("Delivery reliability").closest("li")?.textContent).toContain(
      "3/4 sources · positive",
    );
    expect(screen.getByText("No regulatory claims.")).toBeInTheDocument();
    expect(screen.getByText("Warning: Coverage incomplete.")).toBeInTheDocument();
    const links = screen.getAllByRole("link", { name: "Commerce Institute report" });
    expect(links.length).toBeGreaterThanOrEqual(3);
    expect(links.every((link) => link.getAttribute("href") === "https://example.org/report")).toBe(true);
    expect(container.querySelector("script")).toBeNull();
    expect(screen.getByText(/<script>alert\(1\)<\/script> Focus on pricing/)).toBeInTheDocument();
    expect(screen.getByText(/run-1 \(mixed\) → run-2 \(favourable\)/)).toBeInTheDocument();
    expect(screen.getByText(/1 feasibility dimension rating\(s\) changed/)).toBeInTheDocument();
  });

  it("offers rollback to exact prior versions", async () => {
    const user = userEvent.setup();
    const { onRollback } = renderPanel();
    await user.click(screen.getByRole("button", { name: "Restore v1" }));
    expect(onRollback).toHaveBeenCalledWith(1);
  });

  it("shows an honest empty state and errors", async () => {
    const user = userEvent.setup();
    const { onCreate } = renderPanel({ dashboard: null, error: "Preview mode: dashboards require the FastAPI backend." });
    expect(screen.getByRole("alert")).toHaveTextContent("Preview mode: dashboards require the FastAPI backend.");
    await user.click(screen.getByRole("button", { name: "Create from latest research" }));
    expect(onCreate).toHaveBeenCalledOnce();
  });
});
