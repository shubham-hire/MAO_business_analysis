import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import {
  createFixtureWorkspaceApi,
  type AgentExecutionDetail,
  type DashboardDetail,
  type UserAgentSummary,
  type WorkspaceApi,
} from "./api";
import { WorkspacePage } from "./WorkspacePage";

const dashboard: DashboardDetail = {
  id: "dash-1",
  projectId: "proj-fixture-1",
  currentVersionNumber: 2,
  createdAt: "2026-01-01T00:00:00Z",
  updatedAt: "2026-01-02T00:00:00Z",
  versions: [
    { versionNumber: 2, summary: "Added note", createdAt: "2026-01-02T00:00:00Z", createdBy: "user-1", restoredFromVersionNumber: null },
    { versionNumber: 1, summary: "Created from research", createdAt: "2026-01-01T00:00:00Z", createdBy: "user-1", restoredFromVersionNumber: null },
  ],
  currentVersion: {
    versionNumber: 2,
    summary: "Added note",
    createdAt: "2026-01-02T00:00:00Z",
    createdBy: "user-1",
    restoredFromVersionNumber: null,
    document: { title: "TrailMate dashboard", sections: [{ id: "s1", title: "Overview", widgets: [] }] },
    view: {
      title: "TrailMate dashboard",
      sourceRunIds: ["run-1"],
      resolvedAt: "2026-01-02T00:00:00Z",
      sections: [{
        id: "s1",
        title: "Overview",
        widgets: [{ id: "note-1", kind: "note", title: "Context", runId: null, noteText: "Independent retailers", attribution: "user" }],
      }],
    },
  },
};

const agentSummary: UserAgentSummary = {
  key: "pricing_scout",
  name: "Pricing Scout",
  description: "Collects pricing evidence.",
  template: "market_research",
  capabilities: ["source_collection"],
  focusTerms: [],
  permissions: ["search_sources"],
  defaultBudget: {},
  maxBudget: {},
  maxRetries: 0,
  memoryScope: "task",
  enabled: true,
  inputFields: [],
  outputFields: [],
  currentVersionNumber: 1,
  versionCount: 1,
  createdAt: "2026-01-01T00:00:00Z",
  updatedAt: "2026-01-01T00:00:00Z",
};

const execution: AgentExecutionDetail = {
  id: "exec-1",
  projectId: "proj-fixture-1",
  agentKey: "pricing_scout",
  agentVersionNumber: 1,
  template: "market_research",
  status: "queued",
  createdAt: "2026-01-01T00:00:00Z",
  updatedAt: "2026-01-01T00:00:00Z",
  startedAt: null,
  completedAt: null,
  errorCode: null,
  warning: null,
  events: [],
  input: {
    objective: null, inputRunId: null, memoryScope: "task", permissions: ["search_sources"],
    budget: {}, toolAudit: { calls: {}, denied: [] },
  },
  result: null,
};

function Harness({ api }: { api: WorkspaceApi }) {
  const [projectId, setProjectId] = useState<string | undefined>("proj-fixture-1");
  return (
    <WorkspacePage
      projectId={projectId}
      userEmail="founder@example.com"
      onNavigateProject={setProjectId}
      onOpenBriefs={() => {}}
      apiProp={api}
    />
  );
}

function mockM3Api(): WorkspaceApi {
  const base = createFixtureWorkspaceApi();
  const rollbackDashboard = vi.fn(async () => dashboard);
  const executeAgent = vi.fn(async () => execution);
  const api: WorkspaceApi = {
    ...base,
    getDashboard: vi.fn(async () => dashboard),
    createDashboard: vi.fn(async () => dashboard),
    editDashboard: vi.fn(async () => dashboard),
    rollbackDashboard,
    listAgentTemplates: vi.fn(async () => []),
    listAgents: vi.fn(async () => [agentSummary]),
    getAgent: vi.fn(async () => ({ ...agentSummary, versions: [], currentVersion: { versionNumber: 1, summary: "Initial", createdAt: "", createdBy: "u", restoredFromVersionNumber: null, config: agentSummary } })),
    createAgent: vi.fn(async () => ({ ...agentSummary, versions: [], currentVersion: { versionNumber: 1, summary: "Initial", createdAt: "", createdBy: "u", restoredFromVersionNumber: null, config: agentSummary } })),
    createAgentVersion: vi.fn(async () => ({ ...agentSummary, versions: [], currentVersion: { versionNumber: 2, summary: "Edit", createdAt: "", createdBy: "u", restoredFromVersionNumber: null, config: agentSummary } })),
    rollbackAgent: vi.fn(async () => ({ ...agentSummary, versions: [], currentVersion: { versionNumber: 2, summary: "Restored", createdAt: "", createdBy: "u", restoredFromVersionNumber: 1, config: agentSummary } })),
    executeAgent,
    listAgentExecutions: vi.fn(async () => [execution]),
    getAgentExecution: vi.fn(async () => execution),
    cancelAgentExecution: vi.fn(async (): Promise<AgentExecutionDetail> => ({ ...execution, status: "cancelled" })),
  };
  return api;
}

describe("Workspace M3 integration", () => {
  it("opens the Dashboard tab when chat creates a dashboard and supports rollback", async () => {
    const user = userEvent.setup();
    const api = mockM3Api();
    await api.createProject({ name: "TrailMate" });
    const originalSend = api.sendMessage.bind(api);
    api.sendMessage = async (projectId, conversationId, message) => {
      const response = await originalSend(projectId, conversationId, message);
      return {
        ...response,
        intent: "dashboard_modification",
        assistantMessage: { ...response.assistantMessage, provider: "system", content: "Created dashboard v1." },
        dashboard: { dashboardId: "dash-1", versionNumber: 2, action: "edited" },
      };
    };
    render(<Harness api={api} />);

    expect(await screen.findByRole("button", { name: "Dashboard" })).toBeInTheDocument();
    await screen.findByText("Start a conversation about this project");
    await user.type(screen.getByLabelText("Message"), "Add a dashboard note saying Focus on retail");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByRole("heading", { name: "TrailMate dashboard" })).toBeInTheDocument();
    expect(screen.getByText("Independent retailers")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Restore v1" }));
    expect(api.rollbackDashboard).toHaveBeenCalledWith("proj-fixture-1", 1);
  });

  it("opens the Agents tab when chat creates an agent and executes it", async () => {
    const user = userEvent.setup();
    const api = mockM3Api();
    await api.createProject({ name: "TrailMate" });
    const originalSend = api.sendMessage.bind(api);
    api.sendMessage = async (projectId, conversationId, message) => {
      const response = await originalSend(projectId, conversationId, message);
      return {
        ...response,
        intent: "agent_execution",
        assistantMessage: { ...response.assistantMessage, provider: "system", content: "Queued pricing_scout." },
        agent: agentSummary,
        agentExecution: execution,
      };
    };
    render(<Harness api={api} />);

    await screen.findByText("Start a conversation about this project");
    await user.type(screen.getByLabelText("Message"), "Run agent pricing_scout");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByText("Pricing Scout — v1")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Execute agent" }));
    expect(api.executeAgent).toHaveBeenCalledWith("proj-fixture-1", "pricing_scout");
  });
});
