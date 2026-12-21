import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { LandingPage } from "./LandingPage";

describe("Monochrome Particle LandingPage", () => {
  it("renders all three interactive pages and launches the workspace from the orbital CTA", async () => {
    const user = userEvent.setup();
    const onOpenApp = vi.fn();

    render(<LandingPage onOpenApp={onOpenApp} />);

    // Page 01: Spatial Monochrome Hero
    expect(screen.getByRole("heading", { name: /find out if your product idea has a market/i })).toBeInTheDocument();
    expect(screen.getByText("MARKET FEASIBILITY")).toBeInTheDocument();

    // Page 02: Unstructured Scattered MacBook Agent Windows + Orchestrator
    expect(screen.getByText("ORCHESTRATOR")).toBeInTheDocument();
    expect(screen.getByText("01 // MARKET")).toBeInTheDocument();
    expect(screen.getByText("02 // COMPETE")).toBeInTheDocument();
    expect(screen.getByText("03 // VOICE")).toBeInTheDocument();
    expect(screen.getByText("04 // VERIFY")).toBeInTheDocument();

    // Page 03: Live Telemetry Dashboard
    expect(screen.getByRole("heading", { name: /live evidence telemetry/i })).toBeInTheDocument();
    expect(screen.getByText("SOURCE THROUGHPUT")).toBeInTheDocument();

    // Clicking primary magnetic orbital CTA opens the app
    await user.click(screen.getByRole("button", { name: /start a research run/i }));
    expect(onOpenApp).toHaveBeenCalledTimes(1);

    // Top nav CTA, dashboard CTA, and spatial monochrome footer render cleanly
    expect(screen.getByRole("button", { name: /open app ↗/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /open research workspace ↗/i })).toBeInTheDocument();
    const footer = screen.getByRole("contentinfo", { name: /site footer/i });
    expect(footer).toBeInTheDocument();
    expect(within(footer).getByRole("button", { name: /back to top/i })).toBeInTheDocument();
    expect(within(footer).getByRole("button", { name: /open workspace ↗/i })).toBeInTheDocument();
  });

  it("supports MacBook terminal window minimize/maximize controls and Swarm Rebuild", async () => {
    const user = userEvent.setup();
    render(<LandingPage onOpenApp={vi.fn()} />);

    // Minimize first MacBook window collapses its body
    const minBtn = screen.getByRole("button", { name: /minimize 01 \/\/ market window/i });
    expect(screen.getByText(/fetch tavily --scope market_size/i)).toBeInTheDocument();
    await user.click(minBtn);
    expect(screen.queryByText(/fetch tavily --scope market_size/i)).not.toBeInTheDocument();

    // Maximize restores and expands the window
    const maxBtn = screen.getByRole("button", { name: /maximize 01 \/\/ market window/i });
    await user.click(maxBtn);
    expect(screen.getByText(/fetch tavily --scope market_size/i)).toBeInTheDocument();

    // Re-Swarm triggers rebuild state
    await user.click(screen.getByRole("button", { name: /re-swarm/i }));
    expect(screen.getByRole("button", { name: /rebuilding/i })).toBeInTheDocument();
  });

  it("toggles field settings popover, command palette, and telemetry freeze control", async () => {
    const user = userEvent.setup();
    const onOpenApp = vi.fn();
    render(<LandingPage onOpenApp={onOpenApp} />);

    // Field popover
    await user.click(screen.getByRole("button", { name: /^field$/i }));
    expect(screen.getByRole("dialog", { name: /particle field controls/i })).toBeInTheDocument();

    // Telemetry freeze / resume toggle
    const freezeBtn = screen.getByRole("button", { name: /freeze stream/i });
    await user.click(freezeBtn);
    expect(screen.getByRole("button", { name: /resume stream/i })).toBeInTheDocument();

    // Command palette open & action via keyboard shortcut
    await user.keyboard("{Control>}k{/Control}");
    const cmdDialog = screen.getByRole("dialog", { name: /command palette/i });
    expect(cmdDialog).toBeInTheDocument();
    await user.click(within(cmdDialog).getByRole("button", { name: /open research workspace/i }));
    expect(onOpenApp).toHaveBeenCalledTimes(1);
  });
});
