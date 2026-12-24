import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { storeSession } from "../auth/auth";
import {
  createFixtureWorkspaceApi,
  emptyProductProfile,
  httpWorkspaceApi,
} from "./api";

function mockJsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as Response;
}

describe("fixture workspace API", () => {
  it("creates, lists and updates projects without sharing references", async () => {
    const api = createFixtureWorkspaceApi();

    const project = await api.createProject({
      name: "TrailMate",
      productProfile: {
        ...emptyProductProfile,
        productDescription: "Offline trail maps.",
        competitors: ["AllTrails"],
      },
    });
    expect(project.id).toMatch(/^proj-fixture-\d+$/);
    expect(project.organizationId).toBe("org-preview");
    expect(project.name).toBe("TrailMate");

    // Mutating a returned project must not leak into stored state.
    project.productProfile.competitors.push("Mutated");
    project.name = "Changed";
    const listed = await api.listProjects();
    expect(listed).toHaveLength(1);
    expect(listed[0].name).toBe("TrailMate");
    expect(listed[0].productProfile.competitors).toEqual(["AllTrails"]);

    const updated = await api.updateProject(project.id, {
      name: "TrailMate v2",
      productProfile: { ...listed[0].productProfile, targetCustomer: "Weekend hikers" },
    });
    expect(updated.name).toBe("TrailMate v2");
    expect(updated.productProfile.targetCustomer).toBe("Weekend hikers");
    expect(updated.productProfile.competitors).toEqual(["AllTrails"]);

    const second = await api.createProject({ name: "ClinicFlow" });
    const ordered = await api.listProjects();
    expect(ordered.map((item) => item.id)).toEqual([second.id, project.id]);
    const reloaded = ordered.find((item) => item.id === project.id);
    expect(reloaded?.name).toBe("TrailMate v2");

    await expect(api.updateProject("missing", { name: "Nope" })).rejects.toThrow(
      "That project was not found.",
    );
  });

  it("persists conversations and messages and labels its replies as preview data", async () => {
    const api = createFixtureWorkspaceApi();
    const project = await api.createProject({ name: "TrailMate" });

    const first = await api.createConversation(project.id);
    expect(first.title).toBe("New conversation");
    const titled = await api.createConversation(project.id, "  Pricing research  ");
    expect(titled.title).toBe("Pricing research");
    expect((await api.listConversations(project.id)).map((item) => item.id)).toEqual([
      titled.id,
      first.id,
    ]);

    const sent = await api.sendMessage(project.id, first.id, "What do you know about my product?");
    expect(sent.intent).toBe("general_conversation");
    expect(sent.userMessage).toMatchObject({
      role: "user",
      content: "What do you know about my product?",
      intent: "general_conversation",
      provider: null,
    });
    expect(sent.assistantMessage.role).toBe("assistant");
    expect(sent.assistantMessage.provider).toBe("fixture");
    expect(sent.assistantMessage.content).toMatch(/^Preview mode \(no API server configured\)/);
    expect(sent.conversation.title).toBe("What do you know about my product?");
    expect((await api.listConversations(project.id)).map((item) => item.id)).toEqual([
      first.id,
      titled.id,
    ]);

    const second = await api.sendMessage(project.id, first.id, "Follow-up question");
    expect(second.conversation.title).toBe("What do you know about my product?");

    const detail = await api.getConversation(project.id, first.id);
    expect(detail.conversation.title).toBe("What do you know about my product?");
    expect(detail.messages.map((message) => message.role)).toEqual([
      "user",
      "assistant",
      "user",
      "assistant",
    ]);
    expect(detail.messages.map((message) => message.content)).toEqual([
      "What do you know about my product?",
      sent.assistantMessage.content,
      "Follow-up question",
      second.assistantMessage.content,
    ]);

    // Returned details are clones and cannot mutate stored messages.
    detail.messages[0].content = "Mutated";
    detail.messages.pop();
    const reloaded = await api.getConversation(project.id, first.id);
    expect(reloaded.messages).toHaveLength(4);
    expect(reloaded.messages[0].content).toBe("What do you know about my product?");

    await expect(api.createConversation("missing")).rejects.toThrow("That project was not found.");
    await expect(api.getConversation("missing", first.id)).rejects.toThrow(
      "That project was not found.",
    );
    await expect(api.getConversation(project.id, "missing")).rejects.toThrow(
      "That conversation was not found.",
    );
    await expect(api.sendMessage("missing", first.id, "Hello")).rejects.toThrow(
      "That project was not found.",
    );
    await expect(api.sendMessage(project.id, "missing", "Hello")).rejects.toThrow(
      "That conversation was not found.",
    );
  });
});

describe("HTTP workspace API adapter", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("calls workspace endpoints with JSON bodies, encoded ids and bearer auth", async () => {
    const fetchMock = vi.fn<typeof fetch>(async () => mockJsonResponse({}));
    vi.stubGlobal("fetch", fetchMock);
    storeSession("token-123", "founder@example.com");

    await httpWorkspaceApi.listProjects();
    await httpWorkspaceApi.createProject({ name: "TrailMate" });
    await httpWorkspaceApi.updateProject("proj/1", { name: "Renamed" });
    await httpWorkspaceApi.listConversations("proj/1");
    await httpWorkspaceApi.createConversation("proj/1");
    await httpWorkspaceApi.createConversation("proj/1", "Pricing");
    await httpWorkspaceApi.getConversation("proj/1", "conv/2");
    await httpWorkspaceApi.sendMessage("proj/1", "conv/2", "Hello");

    expect(fetchMock).toHaveBeenCalledTimes(8);
    const calls = fetchMock.mock.calls.map(([url, init]) => {
      const options = (init ?? {}) as RequestInit;
      return {
        url: url as string,
        method: options.method,
        body: options.body,
        headers: options.headers as Record<string, string>,
      };
    });

    expect(calls.map((call) => call.url)).toEqual([
      "/projects",
      "/projects",
      "/projects/proj%2F1",
      "/projects/proj%2F1/conversations",
      "/projects/proj%2F1/conversations",
      "/projects/proj%2F1/conversations",
      "/projects/proj%2F1/conversations/conv%2F2",
      "/projects/proj%2F1/conversations/conv%2F2/messages",
    ]);
    expect(calls.map((call) => call.method)).toEqual([
      undefined,
      "POST",
      "PATCH",
      undefined,
      "POST",
      "POST",
      undefined,
      "POST",
    ]);
    expect(calls.map((call) => call.body)).toEqual([
      undefined,
      JSON.stringify({ name: "TrailMate" }),
      JSON.stringify({ name: "Renamed" }),
      undefined,
      JSON.stringify({}),
      JSON.stringify({ title: "Pricing" }),
      undefined,
      JSON.stringify({ message: "Hello" }),
    ]);
    for (const call of calls) {
      expect(call.headers["Content-Type"]).toBe("application/json");
      expect(call.headers.Authorization).toBe("Bearer token-123");
    }
  });

  it("omits the authorization header when there is no stored token", async () => {
    const fetchMock = vi.fn<typeof fetch>(async () => mockJsonResponse([]));
    vi.stubGlobal("fetch", fetchMock);

    const projects = await httpWorkspaceApi.listProjects();

    expect(projects).toEqual([]);
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = init.headers as Record<string, string>;
    expect(headers["Content-Type"]).toBe("application/json");
    expect(headers.Authorization).toBeUndefined();
  });

  it("surfaces API errors, auth expiry, non-JSON failures and network errors", async () => {
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal("fetch", fetchMock);

    fetchMock.mockResolvedValueOnce(
      mockJsonResponse(
        { error: { code: "project_not_found", message: "That project was not found." } },
        404,
      ),
    );
    await expect(httpWorkspaceApi.listProjects()).rejects.toThrow(
      "That project was not found.",
    );

    fetchMock.mockResolvedValueOnce(
      mockJsonResponse({ error: { code: "invalid_credentials", message: "expired" } }, 401),
    );
    await expect(httpWorkspaceApi.listProjects()).rejects.toThrow(
      "Your session expired. Sign in again to continue.",
    );

    fetchMock.mockResolvedValueOnce(mockJsonResponse({ error: {} }, 400));
    await expect(httpWorkspaceApi.listProjects()).rejects.toThrow("API request failed (400)");

    fetchMock.mockResolvedValueOnce({
      ok: false,
      status: 500,
      json: async () => {
        throw new SyntaxError("Unexpected token");
      },
    } as unknown as Response);
    await expect(httpWorkspaceApi.listProjects()).rejects.toThrow("API request failed (500)");

    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await expect(httpWorkspaceApi.listProjects()).rejects.toThrow(
      "The API server could not be reached.",
    );
  });

  it("calls research endpoints and parses SSE frames with polling fallback", async () => {
    const fetchMock = vi.fn<typeof fetch>(async () => mockJsonResponse({}));
    vi.stubGlobal("fetch", fetchMock);
    storeSession("token-123", "founder@example.com");
    const encoded = (event: string, data?: unknown) => `event: ${event}\ndata: ${JSON.stringify(data ?? {})}\n\n`;
    const event = { id: "event-1", runId: "run-1", type: "task.running", timestamp: "2026-01-01T00:00:00Z", message: "Started", status: "running", actor: "system" };
    const sseBody = {
      getReader: () => {
        let sent = false;
        return {
          read: async () => {
            if (sent) return { done: true, value: undefined };
            sent = true;
            return {
              done: false,
              value: new TextEncoder().encode(encoded("task.running", event) + encoded("done", { status: "completed" })),
            };
          },
        };
      },
    };

    await httpWorkspaceApi.listResearchRuns("proj/1");
    await httpWorkspaceApi.createResearchDraft("proj/1", { objective: "Check pricing" });
    await httpWorkspaceApi.confirmResearchRun("proj/1", "run/1");
    await httpWorkspaceApi.cancelResearchRun("proj/1", "run/1");
    await httpWorkspaceApi.retryResearchRun("proj/1", "run/1");
    await httpWorkspaceApi.getResearchEvents("proj/1", "run/1", "event-0");
    fetchMock.mockResolvedValueOnce({ ok: true, status: 200, body: sseBody } as unknown as Response);
    const seen: unknown[] = [];
    await httpWorkspaceApi.streamResearchEvents("proj/1", "run/1", (item) => seen.push(item));

    const calls = fetchMock.mock.calls.map(([url, init]) => ({
      url: url as string,
      method: (init as RequestInit | undefined)?.method,
      body: (init as RequestInit | undefined)?.body,
      headers: (init as RequestInit | undefined)?.headers as Record<string, string>,
    }));
    expect(calls.slice(0, 7).map((call) => call.url)).toEqual([
      "/projects/proj%2F1/research",
      "/projects/proj%2F1/research",
      "/projects/proj%2F1/research/run%2F1/confirm",
      "/projects/proj%2F1/research/run%2F1/cancel",
      "/projects/proj%2F1/research/run%2F1/retry",
      "/projects/proj%2F1/research/run%2F1/events?after=event-0",
      "/projects/proj%2F1/research/run%2F1/events/stream",
    ]);
    expect(calls[1].body).toBe(JSON.stringify({ objective: "Check pricing" }));
    expect(calls[6].headers.Accept).toBe("text/event-stream");
    expect(calls[6].headers.Authorization).toBe("Bearer token-123");
    expect(seen).toEqual([event]);
  });

  it("falls back to event polling when the stream response has no body", async () => {
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal("fetch", fetchMock);
    const terminal = { id: "event-2", type: "run.status_changed", status: "completed", message: "Done" };
    fetchMock.mockResolvedValueOnce({ ok: true, status: 200, body: null } as unknown as Response);
    fetchMock.mockResolvedValueOnce(mockJsonResponse({ events: [terminal] }));

    const seen: string[] = [];
    await httpWorkspaceApi.streamResearchEvents("proj-1", "run-1", (event) => seen.push(event.type));
    expect(seen).toEqual(["run.status_changed"]);
  });
});

describe("fixture research API", () => {
  it("never fabricates research runs in preview mode", async () => {
    const api = createFixtureWorkspaceApi();
    const project = await api.createProject({ name: "TrailMate" });

    expect(await api.listResearchRuns(project.id)).toEqual([]);
    expect(await api.getResearchEvents(project.id, "run-1")).toEqual({ events: [] });
    await expect(api.createResearchDraft(project.id)).rejects.toThrow(
      "Preview mode: research runs require the FastAPI backend.",
    );
    await expect(api.streamResearchEvents(project.id, "run-1", () => {})).rejects.toThrow(
      "Preview mode: research runs require the FastAPI backend.",
    );
  });
});

describe("M3 dashboard and agent API adapter", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("calls dashboard and agent endpoints with camelCase bodies and encoded keys", async () => {
    const fetchMock = vi.fn<typeof fetch>(async () => mockJsonResponse({}));
    vi.stubGlobal("fetch", fetchMock);
    storeSession("token-123", "founder@example.com");

    await httpWorkspaceApi.getDashboard("proj/1");
    await httpWorkspaceApi.createDashboard("proj/1", { runId: "run/1" });
    await httpWorkspaceApi.editDashboard("proj/1", {
      baseVersionNumber: 1,
      ops: [{ op: "set_title", title: "Founder view" }],
    });
    await httpWorkspaceApi.rollbackDashboard("proj/1", 1);
    await httpWorkspaceApi.listAgentTemplates("proj/1");
    await httpWorkspaceApi.listAgents("proj/1");
    await httpWorkspaceApi.createAgent("proj/1", {
      key: "pricing_scout", name: "Pricing Scout", description: "Collect pricing evidence.",
      template: "market_research", capabilities: ["pricing_research"], focusTerms: [],
      permissions: ["search_sources"], defaultBudget: {}, maxBudget: {},
      maxRetries: 0, memoryScope: "task", enabled: true,
    });
    await httpWorkspaceApi.getAgent("proj/1", "pricing_scout");
    await httpWorkspaceApi.createAgentVersion("proj/1", "pricing_scout", {
      baseVersionNumber: 1,
      config: {
        key: "pricing_scout", name: "Pricing Scout", description: "Collect pricing evidence.",
        template: "market_research", capabilities: ["pricing_research"], focusTerms: [],
        permissions: ["search_sources"], defaultBudget: {}, maxBudget: {},
        maxRetries: 0, memoryScope: "task", enabled: false,
      },
    });
    await httpWorkspaceApi.rollbackAgent("proj/1", "pricing_scout", 1);
    await httpWorkspaceApi.executeAgent("proj/1", "pricing_scout", { objective: "Compare fees" });
    await httpWorkspaceApi.listAgentExecutions("proj/1");
    await httpWorkspaceApi.getAgentExecution("proj/1", "exec-1");
    await httpWorkspaceApi.cancelAgentExecution("proj/1", "exec-1");

    const calls = fetchMock.mock.calls.map(([url, init]) => ({
      url: url as string,
      method: (init as RequestInit | undefined)?.method,
    }));
    expect(calls.map((call) => call.url)).toEqual([
      "/projects/proj%2F1/dashboard",
      "/projects/proj%2F1/dashboard",
      "/projects/proj%2F1/dashboard/edits",
      "/projects/proj%2F1/dashboard/rollback",
      "/projects/proj%2F1/agent-templates",
      "/projects/proj%2F1/agents",
      "/projects/proj%2F1/agents",
      "/projects/proj%2F1/agents/pricing_scout",
      "/projects/proj%2F1/agents/pricing_scout/versions",
      "/projects/proj%2F1/agents/pricing_scout/rollback",
      "/projects/proj%2F1/agents/pricing_scout/execute",
      "/projects/proj%2F1/agent-executions",
      "/projects/proj%2F1/agent-executions/exec-1",
      "/projects/proj%2F1/agent-executions/exec-1/cancel",
    ]);
    expect(calls[1].method).toBe("POST");
    expect(calls[2].method).toBe("POST");
    expect(fetchMock.mock.calls[2][1]?.body).toBe(
      JSON.stringify({ baseVersionNumber: 1, ops: [{ op: "set_title", title: "Founder view" }] }),
    );
  });

  it("stays honest in preview mode for dashboards and agents", async () => {
    const api = createFixtureWorkspaceApi();
    const project = await api.createProject({ name: "TrailMate" });

    expect(await api.listAgentTemplates(project.id)).toEqual([]);
    expect(await api.listAgents(project.id)).toEqual([]);
    expect(await api.listAgentExecutions(project.id)).toEqual([]);
    await expect(api.getDashboard(project.id)).rejects.toThrow(
      "Preview mode: dashboards require the FastAPI backend.",
    );
    await expect(api.createDashboard(project.id)).rejects.toThrow(
      "Preview mode: dashboards require the FastAPI backend.",
    );
    await expect(api.rollbackDashboard(project.id, 1)).rejects.toThrow(
      "Preview mode: dashboards require the FastAPI backend.",
    );
    await expect(api.executeAgent(project.id, "pricing_scout")).rejects.toThrow(
      "Preview mode: agent executions require the FastAPI backend.",
    );
  });
});
