import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { BriefsWorkspace } from "../briefs/BriefsWorkspace";
import { fixtureRunCreationApi, fixtureRunDetailApi } from "./api";
import { RunDetailPage } from "./RunDetailPage";

/**
 * Integration tests: the briefs workspace and run detail page flow through the
 * real fixture API adapters (no injected mocks), exercising list rendering,
 * brief creation, and report/evidence tab behaviour end to end.
 */

describe("workspace integration (fixture APIs)", () => {
  it("lists sample briefs from the fixture API and creates a new brief", async () => {
    const user = userEvent.setup();
    const onOpenBrief = vi.fn();

    render(
      <BriefsWorkspace
        onOpenBriefs={vi.fn()}
        onOpenBrief={onOpenBrief}
        onOpenExistingRun={vi.fn()}
        onOpenRunHistory={vi.fn()}
      />,
    );

    expect(await screen.findByText("Sustainable packaging subscription")).toBeInTheDocument();
    expect(screen.getByText("Regional telehealth platform")).toBeInTheDocument();
    expect(screen.getByText("Inventory assistant for independent retailers")).toBeInTheDocument();

    await user.type(
      screen.getByLabelText(/describe the market you are testing/i),
      "Modular cold-chain packaging for specialty grocers in India",
    );
    await user.click(screen.getByRole("button", { name: /create brief/i }));

    await waitFor(() => {
      expect(onOpenBrief).toHaveBeenCalledTimes(1);
    });

    // Creation only proposes the market definition; it must not auto-confirm.
    const createdId = onOpenBrief.mock.calls[0][0] as string;
    const created = await fixtureRunDetailApi.getRun(createdId);
    expect(created.status).toBe("awaiting_market_confirmation");
    expect(created.confirmedMarketDefinition).toBeUndefined();
  });

  it("confirms a proposed market definition from the brief canvas", async () => {
    const user = userEvent.setup();
    const draft = await fixtureRunCreationApi.createRun({
      productName: "Cold-chain crates",
      productDescription: "Modular cold-chain packaging for specialty grocers in India.",
      targetCustomer: "specialty grocers",
      region: "India",
      priceRange: { minimum: 5000, maximum: 25000, currency: "INR" },
      competitors: ["ColdA"],
    });

    render(
      <BriefsWorkspace
        runId={draft.id}
        onOpenBriefs={vi.fn()}
        onOpenBrief={vi.fn()}
        onOpenExistingRun={vi.fn()}
        onOpenRunHistory={vi.fn()}
      />,
    );

    expect(await screen.findByRole("heading", { name: "Cold-chain crates" })).toBeInTheDocument();
    expect(screen.getByText("Proposed")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Confirm market definition" }));

    expect(await screen.findByText("Confirmed")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirm market definition" })).not.toBeInTheDocument();
    expect((await fixtureRunDetailApi.getRun(draft.id)).confirmedMarketDefinition?.category).toBe("Cold-chain crates market");

    // The run leaves the confirmation gate and is queued for research.
    expect(await screen.findByText("Queued")).toBeInTheDocument();
  });

  it("persists a refinement as a run event through the API adapter", async () => {
    const user = userEvent.setup();
    const draft = await fixtureRunCreationApi.createRun({
      productName: "Refinement brief",
      productDescription: "A brief used to check refinement persistence.",
      targetCustomer: "analysts",
      region: "India",
      priceRange: { minimum: 0, maximum: 0, currency: "INR" },
    });

    render(
      <BriefsWorkspace
        runId={draft.id}
        onOpenBriefs={vi.fn()}
        onOpenBrief={vi.fn()}
        onOpenExistingRun={vi.fn()}
        onOpenRunHistory={vi.fn()}
      />,
    );

    const input = await screen.findByLabelText("Ask Tracer or refine this brief");
    await user.type(input, "Focus on tier-2 cities");
    await user.click(screen.getByRole("button", { name: "Send refinement" }));

    expect(await screen.findByText("Your refinement")).toBeInTheDocument();
    expect(screen.getByText("Focus on tier-2 cities")).toBeInTheDocument();
    expect(input).toHaveValue("");

    const events = await fixtureRunDetailApi.getEvents(draft.id);
    expect(events.at(-1)).toMatchObject({
      runId: draft.id,
      type: "run.refinement",
      message: "Focus on tier-2 cities",
      status: "recorded",
    });
  });

  it("loads a run through the fixture API and walks to the report tab", async () => {
    render(<RunDetailPage runId="run-001" onBack={vi.fn()} onMarket={vi.fn()} onCompetitors={vi.fn()} onHistory={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Sustainable packaging subscription" })).toBeInTheDocument();
    });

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
