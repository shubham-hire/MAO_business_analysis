import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { RunDetailPage } from "./RunDetailPage";
import { RunsDashboard } from "./dashboard";

/**
 * Integration tests: the dashboard and the detail page flow through the real
 * fixture API adapters (no injected mocks), exercising loading states, list
 * rendering and the report/evidence tab behaviour end to end.
 */

describe("workspace integration (fixture APIs)", () => {
  it("lists sample runs from the fixture API on the dashboard", async () => {
    render(<RunsDashboard onStartNewRun={vi.fn()} onOpenRun={vi.fn()} />);

    expect(await screen.findByText("Sustainable packaging subscription")).toBeInTheDocument();
    expect(screen.getByText("Regional telehealth platform")).toBeInTheDocument();
    expect(screen.getByText("Inventory assistant for independent retailers")).toBeInTheDocument();
    expect(screen.queryByText(/could not load/i)).not.toBeInTheDocument();
  });

  it("loads a run through the fixture API and walks to the report tab", async () => {
    render(<RunDetailPage runId="run-001" onBack={vi.fn()} onMarket={vi.fn()} onCompetitors={vi.fn()} onHistory={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Sustainable packaging subscription" })).toBeInTheDocument();
    });

    // Fixture detail data drives the enabled tabs.
    expect(screen.getByRole("tab", { name: "Report" })).toBeEnabled();
    expect(screen.getByRole("tab", { name: "Evidence" })).toBeEnabled();

    await userEvent.click(screen.getByRole("tab", { name: "Report" }));
    expect(screen.getByRole("heading", { name: /market feasibility report/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /market size and growth/i })).toBeInTheDocument();
  });

  it("walks to the evidence tab and shows the verified fixture claim", async () => {
    render(<RunDetailPage runId="run-001" onBack={vi.fn()} onMarket={vi.fn()} onCompetitors={vi.fn()} onHistory={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Sustainable packaging subscription" })).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("tab", { name: "Evidence" }));
    expect(screen.getByText(/Independent retailers reported repeat delivery demand|repeat delivery demand/i)).toBeInTheDocument();
  });

  it("shows the error state with retry when the run does not exist", async () => {
    render(<RunDetailPage runId="missing-run" onBack={vi.fn()} onMarket={vi.fn()} onCompetitors={vi.fn()} onHistory={vi.fn()} />);

    expect(await screen.findByText(/could not load this run/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /try again/i })).toBeInTheDocument();
  });
});
