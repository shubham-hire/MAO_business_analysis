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
});
