import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import {
  createFixtureWorkspaceApi,
  type ResearchEvent,
  type ResearchRunDetail,
  type ResearchRunSummary,
  type WorkspaceApi,
} from "./api";
import { WorkspacePage } from "./WorkspacePage";

const draft: ResearchRunSummary = {
  id: "run-draft",
  projectId: "proj-fixture-1",
  conversationId: null,
  status: "awaiting_market_confirmation",
  productName: "TrailMate",
  region: "India",
  marketDefinition: "Trail maps market",
  createdAt: "2026-01-01T00:00:00Z",
  updatedAt: "2026-01-01T00:00:00Z",
  evidenceCount: 0,
  sourceCount: 0,
  claimCount: 0,
  verifiedClaimCount: 0,
  reportAvailable: false,
  warnings: [],
  researchRequest: { objective: "Research pricing in India", origin: "chat" },
  researchPlan: {
    objective: "Research pricing in India",
    rationale: "Deterministic plan",
    planner: "deterministic",
    warnings: [],
    tasks: [
      { id: "market", title: "Market statistics and growth", objective: "Collect sources", agentKey: "market_specialist", template: "market_research", dependsOn: [], maxRetries: 1 },
    ],
  },
  researchTasks: [
    { taskId: "market", agentKey: "market_specialist", template: "market_research", status: "pending", attempts: 0, warning: null, errorCode: null, sourceCount: 0, claimCount: 0, evidenceCount: 0 },
  ],
};

const detail: ResearchRunDetail = { ...draft, report: null };
const events: ResearchEvent[] = [
  { id: "event-1", runId: "run-draft", type: "run.status_changed", timestamp: "2026-01-01T00:00:00Z", message: "Market definition proposed.", status: "awaiting_market_confirmation", actor: "user" },
];

function mockResearchApi(): { api: WorkspaceApi; confirm: ReturnType<typeof vi.fn> } {
  const base = createFixtureWorkspaceApi();
  const confirm = vi.fn(async () => ({ ...draft, status: "queued" as const }));
  const research = {
    listResearchRuns: vi.fn(async () => [draft]),
    getResearchRun: vi.fn(async () => detail),
    createResearchDraft: vi.fn(async () => draft),
    confirmResearchRun: confirm,
    cancelResearchRun: vi.fn(async () => ({ ...draft, status: "cancelled" as const })),
    retryResearchRun: vi.fn(async () => ({ ...draft, status: "queued" as const })),
    getResearchEvents: vi.fn(async () => ({ events })),
    streamResearchEvents: vi.fn(async () => {}),
  };
  const api: WorkspaceApi = { ...base, ...research };
  return { api, confirm };
}

function Harness({ api, projectId }: { api: WorkspaceApi; projectId?: string }) {
  const [currentProjectId, setCurrentProjectId] = useState(projectId);
  return (
    <WorkspacePage
      projectId={currentProjectId}
      userEmail="founder@example.com"
      onNavigateProject={setCurrentProjectId}
      onOpenBriefs={() => {}}
      apiProp={api}
    />
  );
}

describe("Workspace research integration", () => {
  it("opens the research tab, shows the draft plan and confirms it", async () => {
    const user = userEvent.setup();
    const { api, confirm } = mockResearchApi();
    await api.createProject({
      name: "TrailMate",
      productProfile: {
        productName: "TrailMate",
        productDescription: "Offline trail maps for weekend hikers.",
        targetCustomer: "Weekend hikers",
        region: "India",
        priceRange: { minimum: 1000, maximum: 5000, currency: "INR" },
        competitors: [],
        additionalContext: null,
      },
    });
    render(<Harness api={api} projectId="proj-fixture-1" />);

    await user.click(await screen.findByRole("button", { name: "Research" }));
    expect(await screen.findByText("TrailMate — awaiting_market_confirmation")).toBeInTheDocument();
    expect(screen.getByText("Market statistics and growth")).toBeInTheDocument();
    expect(screen.getByText("Market definition proposed.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Confirm & start" }));
    await waitFor(() => expect(confirm).toHaveBeenCalledWith("proj-fixture-1", "run-draft"));
  });

  it("switches to the Research tab when chat creates a new draft run", async () => {
    const user = userEvent.setup();
    const { api } = mockResearchApi();
    await api.createProject({ name: "TrailMate" });
    const originalSend = api.sendMessage.bind(api);
    api.sendMessage = async (projectId, conversationId, message) => {
      const response = await originalSend(projectId, conversationId, message);
      return {
        ...response,
        intent: "new_research_request",
        assistantMessage: {
          ...response.assistantMessage,
          provider: "system",
          content: "Created a research draft awaiting confirmation.",
        },
        researchRun: draft,
      };
    };
    render(<Harness api={api} projectId="proj-fixture-1" />);

    await screen.findByText("Start a conversation about this project");
    await user.type(screen.getByLabelText("Message"), "Research pricing in India");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("TrailMate — awaiting_market_confirmation")).toBeInTheDocument();
    expect(screen.getByText("Created a research draft awaiting confirmation.")).toBeInTheDocument();
  });
});
