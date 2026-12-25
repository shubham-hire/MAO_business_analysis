import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import {
  emptyProductProfile,
  type ChatResponse,
  type Conversation,
  type Message,
  type Project,
  type WorkspaceApi,
} from "./api";
import { WorkspacePage } from "./WorkspacePage";

const NOW = "2026-01-01T10:00:00.000Z";
const LATER = "2026-01-01T10:05:00.000Z";

function makeProject(overrides: Partial<Project> = {}): Project {
  return {
    id: "proj-1",
    organizationId: "org-1",
    name: "TrailMate",
    productProfile: {
      productName: "TrailMate Go",
      productDescription: "Offline trail maps for weekend hikers.",
      targetCustomer: "Weekend hikers",
      region: "India",
      priceRange: { minimum: 1000, maximum: 5000, currency: "INR" },
      competitors: ["AllTrails", "Komoot"],
      additionalContext: null,
    },
    createdAt: NOW,
    updatedAt: NOW,
    ...overrides,
  };
}

function makeConversation(overrides: Partial<Conversation> = {}): Conversation {
  return {
    id: "conv-1",
    projectId: "proj-1",
    title: "New conversation",
    summary: "",
    createdAt: NOW,
    updatedAt: NOW,
    ...overrides,
  };
}

function makeMessage(overrides: Partial<Message> = {}): Message {
  return {
    id: "msg-1",
    conversationId: "conv-1",
    role: "assistant",
    content: "Stored reply.",
    intent: "information_query",
    provider: "offline",
    createdAt: NOW,
    ...overrides,
  };
}

function makeChatResponse(overrides: Partial<ChatResponse> = {}): ChatResponse {
  return {
    conversation: makeConversation({ id: "conv-new", title: "Saved title", updatedAt: LATER }),
    userMessage: makeMessage({ id: "msg-user", role: "user", content: "Saved question", provider: null }),
    assistantMessage: makeMessage({ id: "msg-assistant", role: "assistant", content: "Saved answer." }),
    intent: "information_query",
    ...overrides,
  };
}

function makeApi(overrides: Partial<WorkspaceApi> = {}): WorkspaceApi {
  return {
    listProjects: vi.fn(async () => []),
    createProject: vi.fn(async (input) =>
      makeProject({
        id: "proj-created",
        name: input.name,
        productProfile: { ...emptyProductProfile, ...(input.productProfile ?? {}) },
      }),
    ),
    updateProject: vi.fn(async (projectId, input) =>
      makeProject({
        id: projectId,
        name: input.name ?? "TrailMate",
        productProfile: input.productProfile ?? makeProject().productProfile,
        updatedAt: LATER,
      }),
    ),
    listConversations: vi.fn(async () => []),
    createConversation: vi.fn(async (projectId, title) =>
      makeConversation({ id: "conv-new", projectId, title: title ?? "New conversation" }),
    ),
    getConversation: vi.fn(async (projectId, conversationId) => ({
      conversation: makeConversation({ id: conversationId, projectId }),
      messages: [],
    })),
    sendMessage: vi.fn(async () => makeChatResponse()),
    listResearchRuns: vi.fn(async () => []),
    getResearchRun: vi.fn(async () => {
      throw new Error("Preview mode: research runs require the FastAPI backend.");
    }),
    compareResearchRuns: vi.fn(async () => {
      throw new Error("Preview mode: run comparison requires the FastAPI backend.");
    }),
    createResearchDraft: vi.fn(async () => {
      throw new Error("Preview mode: research runs require the FastAPI backend.");
    }),
    confirmResearchRun: vi.fn(async () => {
      throw new Error("Preview mode: research runs require the FastAPI backend.");
    }),
    cancelResearchRun: vi.fn(async () => {
      throw new Error("Preview mode: research runs require the FastAPI backend.");
    }),
    retryResearchRun: vi.fn(async () => {
      throw new Error("Preview mode: research runs require the FastAPI backend.");
    }),
    getResearchEvents: vi.fn(async () => ({ events: [] })),
    streamResearchEvents: vi.fn(async () => {}),
    getDashboard: vi.fn(async () => {
      throw new Error("This project does not have a dashboard yet.");
    }),
    createDashboard: vi.fn(async () => {
      throw new Error("Preview mode: dashboards require the FastAPI backend.");
    }),
    editDashboard: vi.fn(async () => {
      throw new Error("Preview mode: dashboards require the FastAPI backend.");
    }),
    rollbackDashboard: vi.fn(async () => {
      throw new Error("Preview mode: dashboards require the FastAPI backend.");
    }),
    listAgentTemplates: vi.fn(async () => []),
    listAgents: vi.fn(async () => []),
    createAgent: vi.fn(async () => {
      throw new Error("Preview mode: persistent agents require the FastAPI backend.");
    }),
    getAgent: vi.fn(async () => {
      throw new Error("Preview mode: persistent agents require the FastAPI backend.");
    }),
    createAgentVersion: vi.fn(async () => {
      throw new Error("Preview mode: persistent agents require the FastAPI backend.");
    }),
    rollbackAgent: vi.fn(async () => {
      throw new Error("Preview mode: persistent agents require the FastAPI backend.");
    }),
    executeAgent: vi.fn(async () => {
      throw new Error("Preview mode: agent executions require the FastAPI backend.");
    }),
    listAgentExecutions: vi.fn(async () => []),
    getAgentExecution: vi.fn(async () => {
      throw new Error("Preview mode: agent executions require the FastAPI backend.");
    }),
    cancelAgentExecution: vi.fn(async () => {
      throw new Error("Preview mode: agent executions require the FastAPI backend.");
    }),
    ...overrides,
  };
}

type HarnessProps = {
  api: WorkspaceApi;
  initialProjectId?: string;
  onOpenBriefs?: () => void;
};

function Harness({ api, initialProjectId, onOpenBriefs = vi.fn() }: HarnessProps) {
  const [projectId, setProjectId] = useState(initialProjectId);
  return (
    <WorkspacePage
      projectId={projectId}
      userEmail="founder@example.com"
      onNavigateProject={(nextProjectId) => setProjectId(nextProjectId)}
      onOpenBriefs={onOpenBriefs}
      apiProp={api}
    />
  );
}

describe("WorkspacePage", () => {
  it("creates a project from the empty workspace and shows its saved profile", async () => {
    const user = userEvent.setup();
    const api = makeApi();
    render(<Harness api={api} />);

    expect(await screen.findByRole("heading", { name: "Create your first project" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "New project" }));
    expect(screen.getByRole("heading", { name: "Save a product profile" })).toBeInTheDocument();

    await user.type(screen.getByLabelText("Project name"), "TrailMate");
    await user.type(screen.getByLabelText("Price minimum"), "5000");
    await user.type(screen.getByLabelText("Price maximum"), "1000");
    await user.click(screen.getByRole("button", { name: "Create project" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/minimum price cannot be greater than maximum/i);
    expect(api.createProject).not.toHaveBeenCalled();

    await user.clear(screen.getByLabelText("Price minimum"));
    await user.clear(screen.getByLabelText("Price maximum"));
    await user.type(screen.getByLabelText("Price minimum"), "1000");
    await user.type(screen.getByLabelText("Price maximum"), "5000");
    await user.type(screen.getByLabelText("Currency"), "inr");
    await user.type(screen.getByLabelText("Product name"), "TrailMate Go");
    await user.type(screen.getByLabelText("Product description"), "Offline trail maps for weekend hikers.");
    await user.type(screen.getByLabelText("Target customer"), "Weekend hikers");
    await user.type(screen.getByLabelText("Region"), "India");
    await user.type(screen.getByLabelText("Competitors"), "AllTrails, Komoot, alltrails");
    await user.click(screen.getByRole("button", { name: "Create project" }));

    await waitFor(() => expect(api.createProject).toHaveBeenCalledTimes(1));
    expect(api.createProject).toHaveBeenCalledWith({
      name: "TrailMate",
      productProfile: {
        productName: "TrailMate Go",
        productDescription: "Offline trail maps for weekend hikers.",
        targetCustomer: "Weekend hikers",
        region: "India",
        priceRange: { minimum: 1000, maximum: 5000, currency: "INR" },
        competitors: ["AllTrails", "Komoot"],
        additionalContext: null,
      },
    });

    expect(await screen.findByRole("heading", { level: 1, name: "TrailMate" })).toBeInTheDocument();
    expect(screen.getByText("Weekend hikers")).toBeInTheDocument();
    expect(screen.getByText("AllTrails")).toBeInTheDocument();
    expect(screen.getByText("INR 1000 – 5000")).toBeInTheDocument();
  });

  it("auto-selects the first project, loads its latest conversation and lists other projects", async () => {
    const projectA = makeProject();
    const projectB = makeProject({
      id: "proj-2",
      name: "ClinicFlow",
      updatedAt: "2025-12-31T10:00:00.000Z",
      productProfile: { ...makeProject().productProfile, productName: "ClinicFlow", targetCustomer: "Clinics" },
    });
    const conversation = makeConversation({ title: "What do you know about my product?" });
    const api = makeApi({
      listProjects: vi.fn(async () => [projectA, projectB]),
      listConversations: vi.fn(async (projectId) => (projectId === "proj-1" ? [conversation] : [])),
      getConversation: vi.fn(async () => ({
        conversation,
        messages: [
          makeMessage({ id: "m1", role: "user", content: "What do you know about my product?", provider: null }),
          makeMessage({ id: "m2", content: "Offline mode summary.", provider: "offline" }),
        ],
      })),
    });
    render(<Harness api={api} />);

    expect(await screen.findByRole("heading", { level: 1, name: "TrailMate" })).toBeInTheDocument();
    expect(await screen.findByText("Offline mode summary.")).toBeInTheDocument();
    expect(api.listConversations).toHaveBeenCalledWith("proj-1");
    expect(api.getConversation).toHaveBeenCalledWith("proj-1", "conv-1");
    expect(screen.getByRole("combobox", { name: "Conversation" })).toHaveValue("conv-1");
    expect(screen.getByText("Offline mode")).toBeInTheDocument();

    const projectsNav = screen.getByRole("navigation", { name: "Projects" });
    expect(within(projectsNav).getByRole("button", { name: /TrailMate/ })).toHaveAttribute("aria-current", "true");
    expect(within(projectsNav).getByRole("button", { name: /ClinicFlow/ })).toBeInTheDocument();
  });

  it("starts a conversation lazily, shows sending state and appends persisted turns", async () => {
    const user = userEvent.setup();
    let resolveSend: (value: ChatResponse) => void = () => {};
    const deferred = new Promise<ChatResponse>((resolve) => {
      resolveSend = resolve;
    });
    const created = makeConversation({ id: "conv-new", title: "New conversation" });
    const api = makeApi({
      listProjects: vi.fn(async () => [makeProject()]),
      createConversation: vi.fn(async () => created),
      sendMessage: vi.fn(() => deferred),
    });
    render(<Harness api={api} initialProjectId="proj-1" />);

    expect(await screen.findByRole("heading", { level: 1, name: "TrailMate" })).toBeInTheDocument();
    expect(await screen.findByText("Start a conversation about this project")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Message"), "What do you know about my product?");
    await user.click(screen.getByRole("button", { name: "Send" }));

    await waitFor(() => expect(api.createConversation).toHaveBeenCalledWith("proj-1"));
    expect(api.sendMessage).toHaveBeenCalledWith("proj-1", "conv-new", "What do you know about my product?");
    expect(screen.getByRole("button", { name: "Sending…" })).toBeDisabled();

    resolveSend(
      makeChatResponse({
        conversation: makeConversation({
          id: "conv-new",
          title: "What do you know about my product?",
          updatedAt: LATER,
        }),
        userMessage: makeMessage({
          id: "u1",
          conversationId: "conv-new",
          role: "user",
          content: "What do you know about my product?",
          provider: null,
        }),
        assistantMessage: makeMessage({
          id: "a1",
          conversationId: "conv-new",
          content: "Here is what is saved in this project's memory.",
        }),
      }),
    );

    expect(await screen.findByText("Here is what is saved in this project's memory.")).toBeInTheDocument();
    expect(screen.getByText("What do you know about my product?", { selector: "p.ws-message-content" })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText("Message")).toHaveValue(""));
    expect(screen.getByRole("combobox", { name: "Conversation" })).toHaveValue("conv-new");
    expect(screen.getByRole("option", { name: "What do you know about my product?" })).toBeInTheDocument();
  });

  it("keeps the draft and shows an error when sending fails", async () => {
    const user = userEvent.setup();
    const project = makeProject();
    const conversation = makeConversation({ title: "Saved thread" });
    const api = makeApi({
      listProjects: vi.fn(async () => [project]),
      listConversations: vi.fn(async () => [conversation]),
      getConversation: vi.fn(async () => ({
        conversation,
        messages: [makeMessage({ id: "earlier", content: "Earlier answer." })],
      })),
      sendMessage: vi.fn(async () => {
        throw new Error("Live chat failed.");
      }),
    });
    render(<Harness api={api} initialProjectId="proj-1" />);

    expect(await screen.findByText("Earlier answer.")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Message"), "Retry me");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Live chat failed.");
    expect(screen.getByLabelText("Message")).toHaveValue("Retry me");
    expect(api.createConversation).not.toHaveBeenCalled();
  });

  it("edits the saved project profile through the API adapter", async () => {
    const user = userEvent.setup();
    const project = makeProject();
    const updated: Project = {
      ...project,
      productProfile: { ...project.productProfile, targetCustomer: "Corner shops" },
      updatedAt: LATER,
    };
    const api = makeApi({
      listProjects: vi.fn(async () => [project]),
      updateProject: vi.fn(async () => updated),
    });
    render(<Harness api={api} initialProjectId="proj-1" />);

    expect(await screen.findByRole("heading", { level: 1, name: "TrailMate" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Edit profile" }));
    const target = screen.getByLabelText("Target customer");
    expect(target).toHaveValue("Weekend hikers");
    await user.clear(target);
    await user.type(target, "Corner shops");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => expect(api.updateProject).toHaveBeenCalledTimes(1));
    expect(api.updateProject).toHaveBeenCalledWith("proj-1", {
      name: "TrailMate",
      productProfile: {
        productName: "TrailMate Go",
        productDescription: "Offline trail maps for weekend hikers.",
        targetCustomer: "Corner shops",
        region: "India",
        priceRange: { minimum: 1000, maximum: 5000, currency: "INR" },
        competitors: ["AllTrails", "Komoot"],
        additionalContext: null,
      },
    });
    expect(await screen.findByText("Corner shops")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save changes" })).not.toBeInTheDocument();
  });

  it("surfaces a load failure and retries when the project list becomes available", async () => {
    const user = userEvent.setup();
    const listProjects = vi
      .fn<WorkspaceApi["listProjects"]>()
      .mockRejectedValueOnce(new Error("API offline."))
      .mockResolvedValueOnce([]);
    const api = makeApi({ listProjects });
    render(<Harness api={api} />);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("We could not load this workspace");
    expect(alert).toHaveTextContent("API offline.");
    expect(screen.getByRole("button", { name: "New project" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Create your first project" })).toBeInTheDocument();
    expect(listProjects).toHaveBeenCalledTimes(2);
  });

  it("switches conversations and starts a fresh conversation lazily", async () => {
    const user = userEvent.setup();
    const project = makeProject();
    const firstConversation = makeConversation({
      id: "conv-1",
      title: "First thread",
      updatedAt: "2026-01-01T10:03:00.000Z",
    });
    const secondConversation = makeConversation({
      id: "conv-2",
      title: "Second thread",
      updatedAt: "2026-01-01T10:02:00.000Z",
    });
    const createdConversation = makeConversation({
      id: "conv-3",
      title: "New conversation",
      updatedAt: "2026-01-01T10:04:00.000Z",
    });
    const api = makeApi({
      listProjects: vi.fn(async () => [project]),
      listConversations: vi.fn(async () => [firstConversation, secondConversation]),
      getConversation: vi.fn(async (_projectId, conversationId) =>
        conversationId === "conv-1"
          ? {
              conversation: firstConversation,
              messages: [
                makeMessage({
                  id: "m1",
                  conversationId: "conv-1",
                  content: "First conversation message.",
                }),
              ],
            }
          : {
              conversation: secondConversation,
              messages: [
                makeMessage({
                  id: "m2",
                  conversationId: "conv-2",
                  content: "Second conversation message.",
                }),
              ],
            },
      ),
      createConversation: vi.fn(async (projectId) => ({ ...createdConversation, projectId })),
      sendMessage: vi.fn(async () =>
        makeChatResponse({
          conversation: { ...createdConversation, title: "Fresh topic" },
          userMessage: makeMessage({
            id: "m3",
            conversationId: "conv-3",
            role: "user",
            content: "Fresh topic",
            provider: null,
          }),
          assistantMessage: makeMessage({
            id: "m4",
            conversationId: "conv-3",
            content: "Fresh reply.",
            provider: "offline",
          }),
        }),
      ),
    });
    render(<Harness api={api} initialProjectId="proj-1" />);

    expect(await screen.findByText("First conversation message.")).toBeInTheDocument();
    const select = screen.getByRole("combobox", { name: "Conversation" });
    expect(select).toHaveValue("conv-1");

    await user.selectOptions(select, "conv-2");
    expect(await screen.findByText("Second conversation message.")).toBeInTheDocument();
    expect(screen.queryByText("First conversation message.")).not.toBeInTheDocument();
    expect(select).toHaveValue("conv-2");
    expect(api.getConversation).toHaveBeenLastCalledWith("proj-1", "conv-2");

    await user.type(screen.getByLabelText("Message"), "Unsaved draft");
    await user.click(screen.getByRole("button", { name: "New conversation" }));
    expect(screen.getByText("Start a conversation about this project")).toBeInTheDocument();
    expect(screen.queryByText("Second conversation message.")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Message")).toHaveValue("");
    expect(select).toHaveValue("");

    await user.type(screen.getByLabelText("Message"), "Fresh topic");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByText("Fresh reply.")).toBeInTheDocument();
    expect(api.createConversation).toHaveBeenCalledWith("proj-1");
    expect(api.sendMessage).toHaveBeenCalledWith("proj-1", "conv-3", "Fresh topic");
    expect(await screen.findByRole("option", { name: "Fresh topic" })).toBeInTheDocument();
    expect(select).toHaveValue("conv-3");
  });

  it("sends with Enter and keeps Shift+Enter as a newline", async () => {
    const user = userEvent.setup();
    const api = makeApi({
      listProjects: vi.fn(async () => [makeProject()]),
    });
    render(<Harness api={api} initialProjectId="proj-1" />);

    expect(await screen.findByText("Start a conversation about this project")).toBeInTheDocument();
    const input = screen.getByLabelText("Message");
    await user.type(input, "Line one");
    await user.keyboard("{Shift>}{Enter}{/Shift}");
    await user.type(input, "Line two");

    expect(input).toHaveValue("Line one\nLine two");
    expect(api.createConversation).not.toHaveBeenCalled();
    expect(api.sendMessage).not.toHaveBeenCalled();

    await user.keyboard("{Enter}");

    await waitFor(() =>
      expect(api.sendMessage).toHaveBeenCalledWith("proj-1", "conv-new", "Line one\nLine two"),
    );
    expect(api.createConversation).toHaveBeenCalledWith("proj-1");
    expect(await screen.findByText("Saved answer.")).toBeInTheDocument();
  });

  it("shows creation and profile save errors without losing form input", async () => {
    const user = userEvent.setup();

    const createFailureApi = makeApi({
      createProject: vi.fn(async () => {
        throw new Error("Name already taken.");
      }),
    });
    const { unmount } = render(<Harness api={createFailureApi} />);
    expect(await screen.findByRole("heading", { name: "Create your first project" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "New project" }));
    await user.type(screen.getByLabelText("Project name"), "Duplicate");
    await user.click(screen.getByRole("button", { name: "Create project" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Name already taken.");
    expect(screen.getByRole("heading", { name: "Save a product profile" })).toBeInTheDocument();
    expect(screen.getByLabelText("Project name")).toHaveValue("Duplicate");
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("heading", { name: "Create your first project" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Project name")).not.toBeInTheDocument();
    unmount();

    const project = makeProject();
    const saveFailureApi = makeApi({
      listProjects: vi.fn(async () => [project]),
      updateProject: vi.fn(async () => {
        throw new Error("Profile could not be saved.");
      }),
    });
    render(<Harness api={saveFailureApi} initialProjectId="proj-1" />);
    expect(await screen.findByRole("heading", { level: 1, name: "TrailMate" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Edit profile" }));
    const target = screen.getByLabelText("Target customer");
    await user.clear(target);
    await user.type(target, "New Segment");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Profile could not be saved.");
    expect(screen.getByRole("heading", { name: "Edit project profile" })).toBeInTheDocument();
    expect(screen.getByLabelText("Target customer")).toHaveValue("New Segment");
    expect(saveFailureApi.updateProject).toHaveBeenCalledTimes(1);
  });

  it("recovers from a conversation list failure when sending a message", async () => {
    const user = userEvent.setup();
    const api = makeApi({
      listProjects: vi.fn(async () => [makeProject()]),
      listConversations: vi.fn(async () => {
        throw new Error("Cannot load conversations.");
      }),
    });
    render(<Harness api={api} initialProjectId="proj-1" />);

    expect(await screen.findByRole("heading", { level: 1, name: "TrailMate" })).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("Cannot load conversations.");
    const input = screen.getByLabelText("Message");
    await waitFor(() => expect(input).toBeEnabled());
    await user.type(input, "Retry from chat");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByText("Saved answer.")).toBeInTheDocument();
    expect(api.createConversation).toHaveBeenCalledWith("proj-1");
    expect(api.sendMessage).toHaveBeenCalledWith("proj-1", "conv-new", "Retry from chat");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("recovers when selecting a conversation fails once", async () => {
    const user = userEvent.setup();
    const project = makeProject();
    const conversation = makeConversation({ title: "Saved thread" });
    const api = makeApi({
      listProjects: vi.fn(async () => [project]),
      listConversations: vi.fn(async () => [conversation]),
      getConversation: vi
        .fn<WorkspaceApi["getConversation"]>()
        .mockRejectedValueOnce(new Error("Cannot open thread."))
        .mockResolvedValueOnce({
          conversation,
          messages: [makeMessage({ id: "recovered", content: "Recovered thread." })],
        }),
    });
    render(<Harness api={api} initialProjectId="proj-1" />);

    expect(await screen.findByRole("heading", { level: 1, name: "TrailMate" })).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("Cannot open thread.");
    const select = screen.getByRole("combobox", { name: "Conversation" });
    expect(select).toHaveValue("");

    await user.selectOptions(select, "conv-1");

    expect(await screen.findByText("Recovered thread.")).toBeInTheDocument();
    expect(select).toHaveValue("conv-1");
    expect(api.getConversation).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows a not-found state for unknown project deep links", async () => {
    const user = userEvent.setup();
    const api = makeApi({
      listProjects: vi.fn(async () => [makeProject()]),
    });
    render(<Harness api={api} initialProjectId="proj-missing" />);

    expect(await screen.findByRole("heading", { name: "Project not found" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Open TrailMate" }));

    expect(await screen.findByRole("heading", { level: 1, name: "TrailMate" })).toBeInTheDocument();
    expect(api.listConversations).toHaveBeenCalledWith("proj-1");
  });

  it("opens the briefs workspace from both the sidebar and the research handoff", async () => {
    const user = userEvent.setup();
    const onOpenBriefs = vi.fn();
    const api = makeApi({
      listProjects: vi.fn(async () => [makeProject()]),
    });
    render(<Harness api={api} initialProjectId="proj-1" onOpenBriefs={onOpenBriefs} />);

    expect(await screen.findByRole("heading", { level: 1, name: "TrailMate" })).toBeInTheDocument();
    const briefButtons = screen.getAllByRole("button", { name: /open briefs workspace/i });
    expect(briefButtons).toHaveLength(2);
    await user.click(briefButtons[0]);
    await user.click(briefButtons[1]);

    expect(onOpenBriefs).toHaveBeenCalledTimes(2);
  });
});
