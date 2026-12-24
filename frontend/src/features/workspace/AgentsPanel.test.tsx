import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type {
  AgentExecutionDetail,
  AgentTemplateDefinition,
  UserAgentDetail,
  UserAgentSummary,
} from "./api";
import { AgentsPanel } from "./AgentsPanel";

const template: AgentTemplateDefinition = {
  key: "market_specialist",
  name: "Market Statistics Specialist",
  description: "Collects bounded public sources on market size, growth and regional demand.",
  template: "market_research",
  capabilities: ["market_size", "source_collection"],
  permissions: ["search_sources", "call_llm", "read_claims", "write_artifacts"],
  defaultBudget: { maxIterations: 2, maxQueries: 4, maxModelCalls: 4, maxSources: 10, timeoutSeconds: 120 },
  maxBudget: { maxIterations: 3, maxQueries: 12, maxModelCalls: 8, maxSources: 30, timeoutSeconds: 240 },
  maxTaskRetries: 1,
  inputFields: ["intake"],
  outputFields: ["sources"],
  version: "1.0.0",
  enabled: true,
};

const summary: UserAgentSummary = {
  key: "pricing_scout",
  name: "Pricing Scout",
  description: "Collects bounded public pricing evidence.",
  template: "market_research",
  capabilities: ["source_collection"],
  focusTerms: ["subscription pricing"],
  permissions: ["search_sources", "read_claims", "write_artifacts"],
  defaultBudget: template.defaultBudget,
  maxBudget: template.maxBudget,
  maxRetries: 0,
  memoryScope: "project",
  enabled: true,
  inputFields: ["intake"],
  outputFields: ["sources"],
  currentVersionNumber: 2,
  versionCount: 2,
  createdAt: "2026-01-01T00:00:00Z",
  updatedAt: "2026-01-02T00:00:00Z",
};

const detail: UserAgentDetail = {
  ...summary,
  currentVersion: {
    versionNumber: 2,
    summary: "Disabled model calls",
    createdAt: "2026-01-02T00:00:00Z",
    createdBy: "user-1",
    restoredFromVersionNumber: null,
    config: summary,
  },
  versions: [
    { versionNumber: 2, summary: "Disabled model calls", createdAt: "2026-01-02T00:00:00Z", createdBy: "user-1", restoredFromVersionNumber: null },
    { versionNumber: 1, summary: "Initial version.", createdAt: "2026-01-01T00:00:00Z", createdBy: "user-1", restoredFromVersionNumber: null },
  ],
};

const execution: AgentExecutionDetail = {
  id: "exec-1",
  projectId: "proj-1",
  agentKey: "pricing_scout",
  agentVersionNumber: 2,
  template: "market_research",
  status: "partial",
  createdAt: "2026-01-02T00:00:00Z",
  updatedAt: "2026-01-02T00:00:01Z",
  startedAt: "2026-01-02T00:00:00Z",
  completedAt: "2026-01-02T00:00:01Z",
  errorCode: null,
  warning: "No live model configured.",
  events: [
    { id: "aevent-1", executionId: "exec-1", type: "execution.started", timestamp: "2026-01-02T00:00:00Z", message: "Running agent", status: "running", actor: "system" },
  ],
  input: {
    objective: null, inputRunId: null, memoryScope: "project",
    permissions: ["search_sources", "read_claims", "write_artifacts"],
    budget: {}, toolAudit: { calls: { search_sources: 1 }, denied: ["call_llm: permission denied"] },
  },
  result: {
    sources: [{ id: "src-1", title: "Commerce review", url: "https://example.org", publisher: "Institute" }],
    claims: [],
    warnings: ["No live model configured."],
    toolAudit: { calls: { search_sources: 1 }, denied: ["call_llm: permission denied"] },
  },
};

function renderPanel(overrides: Partial<Parameters<typeof AgentsPanel>[0]> = {}) {
  const callbacks = {
    onCreate: vi.fn(),
    onSelectAgent: vi.fn(),
    onExecute: vi.fn(),
    onRollback: vi.fn(),
    onCancelExecution: vi.fn(),
    onRefresh: vi.fn(),
  };
  render(
    <AgentsPanel
      templates={[template]}
      agents={[summary]}
      selectedAgent={detail}
      executions={[execution]}
      loading={false}
      busy={false}
      error=""
      {...callbacks}
      {...overrides}
    />,
  );
  return callbacks;
}

describe("AgentsPanel", () => {
  it("shows the registry, versions and execution history", async () => {
    const user = userEvent.setup();
    const { onExecute, onRollback } = renderPanel();
    expect(screen.getByText("Pricing Scout — v2")).toBeInTheDocument();
    expect(screen.getByText(/focus: subscription pricing/)).toBeInTheDocument();
    expect(screen.getByText(/1 sources, 0 claims/)).toBeInTheDocument();
    expect(screen.getByText(/Tool audit denied: call_llm: permission denied/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Execute agent" }));
    expect(onExecute).toHaveBeenCalledWith("pricing_scout");
    await user.click(screen.getByRole("button", { name: "Restore v1" }));
    expect(onRollback).toHaveBeenCalledWith("pricing_scout", 1);
  });

  it("submits a vetted agent configuration from the form", async () => {
    const user = userEvent.setup();
    const { onCreate } = renderPanel();
    await user.type(screen.getByPlaceholderText("pricing_scout"), "cost_watcher");
    await user.type(screen.getByPlaceholderText("Pricing Scout"), "Cost Watcher");
    await user.type(screen.getByPlaceholderText("Collects bounded public pricing evidence."), "Tracks public costs.");
    await user.click(screen.getByRole("button", { name: "Create agent" }));

    expect(onCreate).toHaveBeenCalledOnce();
    const payload = onCreate.mock.calls[0][0];
    expect(payload.key).toBe("cost_watcher");
    expect(payload.template).toBe("market_research");
    expect(payload.permissions).toContain("search_sources");
    expect(payload.defaultBudget).toEqual(template.defaultBudget);
    expect(payload.maxBudget).toEqual(template.maxBudget);
  });

  it("reports errors and cancels active executions", async () => {
    const user = userEvent.setup();
    const active: AgentExecutionDetail = { ...execution, status: "running", completedAt: null };
    const { onCancelExecution } = renderPanel({
      executions: [active],
      error: "Preview mode: agent executions require the FastAPI backend.",
    });
    expect(screen.getByRole("alert")).toHaveTextContent("Preview mode: agent executions require the FastAPI backend.");
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancelExecution).toHaveBeenCalledWith("exec-1");
  });
});
