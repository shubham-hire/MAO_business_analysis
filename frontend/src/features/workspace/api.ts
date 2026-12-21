import { getToken } from "../auth/auth";

export type ConversationIntent =
  | "information_query"
  | "new_research_request"
  | "dashboard_modification"
  | "agent_creation"
  | "agent_modification"
  | "agent_execution"
  | "agent_registry_query"
  | "general_conversation";

export type PriceRange = {
  minimum: number;
  maximum: number;
  currency: string;
};

export type ProductProfile = {
  productName: string | null;
  productDescription: string;
  targetCustomer: string;
  region: string;
  priceRange: PriceRange | null;
  competitors: string[];
  additionalContext: string | null;
};

export type Project = {
  id: string;
  organizationId: string;
  name: string;
  productProfile: ProductProfile;
  createdAt: string;
  updatedAt: string;
};

export type ProjectCreate = {
  name: string;
  productProfile?: ProductProfile;
};

export type ProjectUpdate = {
  name?: string;
  productProfile?: ProductProfile;
};

export type Conversation = {
  id: string;
  projectId: string;
  title: string;
  summary: string;
  createdAt: string;
  updatedAt: string;
};

export type MessageRole = "user" | "assistant" | "system";

export type Message = {
  id: string;
  conversationId: string;
  role: MessageRole;
  content: string;
  intent: ConversationIntent | null;
  provider: string | null;
  createdAt: string;
};

export type ConversationDetail = {
  conversation: Conversation;
  messages: Message[];
};

export type ChatResponse = {
  conversation: Conversation;
  userMessage: Message;
  assistantMessage: Message;
  intent: ConversationIntent;
};

export interface WorkspaceApi {
  listProjects(): Promise<Project[]>;
  createProject(input: ProjectCreate): Promise<Project>;
  updateProject(projectId: string, input: ProjectUpdate): Promise<Project>;
  listConversations(projectId: string): Promise<Conversation[]>;
  createConversation(projectId: string, title?: string): Promise<Conversation>;
  getConversation(projectId: string, conversationId: string): Promise<ConversationDetail>;
  sendMessage(projectId: string, conversationId: string, message: string): Promise<ChatResponse>;
}

export const emptyProductProfile: ProductProfile = {
  productName: null,
  productDescription: "",
  targetCustomer: "",
  region: "",
  priceRange: null,
  competitors: [],
  additionalContext: null,
};

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getToken();
  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(init?.headers || {}),
      },
    });
  } catch {
    throw new Error("The API server could not be reached.");
  }
  if (!response.ok) {
    if (response.status === 401) {
      throw new Error("Your session expired. Sign in again to continue.");
    }
    let message = `API request failed (${response.status})`;
    try {
      const body = (await response.json()) as { error?: { message?: string } };
      if (body?.error?.message) message = body.error.message;
    } catch {
      // Keep the status-based fallback when the error body is not JSON.
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

export const httpWorkspaceApi: WorkspaceApi = {
  listProjects: () => request<Project[]>("/projects"),
  createProject: (input) => request<Project>("/projects", { method: "POST", body: JSON.stringify(input) }),
  updateProject: (projectId, input) =>
    request<Project>(`/projects/${encodeURIComponent(projectId)}`, {
      method: "PATCH",
      body: JSON.stringify(input),
    }),
  listConversations: (projectId) =>
    request<Conversation[]>(`/projects/${encodeURIComponent(projectId)}/conversations`),
  createConversation: (projectId, title) =>
    request<Conversation>(`/projects/${encodeURIComponent(projectId)}/conversations`, {
      method: "POST",
      body: JSON.stringify(title ? { title } : {}),
    }),
  getConversation: (projectId, conversationId) =>
    request<ConversationDetail>(
      `/projects/${encodeURIComponent(projectId)}/conversations/${encodeURIComponent(conversationId)}`,
    ),
  sendMessage: (projectId, conversationId, message) =>
    request<ChatResponse>(
      `/projects/${encodeURIComponent(projectId)}/conversations/${encodeURIComponent(conversationId)}/messages`,
      { method: "POST", body: JSON.stringify({ message }) },
    ),
};

/**
 * In-browser adapter for offline preview and component tests when no API base
 * URL is configured. It never calls a model and labels its replies as preview
 * data so nothing here can be mistaken for real research.
 */
export function createFixtureWorkspaceApi(): WorkspaceApi {
  let projects: Project[] = [];
  const conversationsByProject = new Map<string, Conversation[]>();
  const messagesByConversation = new Map<string, Message[]>();
  let sequence = 0;
  let clock = Date.parse("2026-01-01T00:00:00.000Z");

  const wait = () => new Promise<void>((resolve) => window.setTimeout(resolve, 90));
  const nextId = (prefix: string) => `${prefix}-fixture-${++sequence}`;
  const timestamp = () => new Date((clock += 1000)).toISOString();
  const clone = <T,>(value: T): T => JSON.parse(JSON.stringify(value)) as T;

  function requireProject(projectId: string): Project {
    const project = projects.find((item) => item.id === projectId);
    if (!project) throw new Error("That project was not found.");
    return project;
  }

  function requireConversation(projectId: string, conversationId: string): Conversation {
    const conversation = (conversationsByProject.get(projectId) ?? []).find(
      (item) => item.id === conversationId,
    );
    if (!conversation) throw new Error("That conversation was not found.");
    return conversation;
  }

  return {
    async listProjects() {
      await wait();
      return clone(projects);
    },
    async createProject(input) {
      await wait();
      const now = timestamp();
      const created: Project = {
        id: nextId("proj"),
        organizationId: "org-preview",
        name: input.name,
        productProfile: { ...emptyProductProfile, ...input.productProfile },
        createdAt: now,
        updatedAt: now,
      };
      projects = [created, ...projects];
      conversationsByProject.set(created.id, []);
      return clone(created);
    },
    async updateProject(projectId, input) {
      await wait();
      const project = requireProject(projectId);
      const updated: Project = {
        ...project,
        name: input.name ?? project.name,
        productProfile: input.productProfile ?? project.productProfile,
        updatedAt: timestamp(),
      };
      projects = projects.map((item) => (item.id === projectId ? updated : item));
      return clone(updated);
    },
    async listConversations(projectId) {
      await wait();
      requireProject(projectId);
      return clone(conversationsByProject.get(projectId) ?? []);
    },
    async createConversation(projectId, title) {
      await wait();
      requireProject(projectId);
      const now = timestamp();
      const conversation: Conversation = {
        id: nextId("conv"),
        projectId,
        title: title?.trim() || "New conversation",
        summary: "",
        createdAt: now,
        updatedAt: now,
      };
      const existing = conversationsByProject.get(projectId) ?? [];
      conversationsByProject.set(projectId, [conversation, ...existing]);
      messagesByConversation.set(conversation.id, []);
      return clone(conversation);
    },
    async getConversation(projectId, conversationId) {
      await wait();
      requireProject(projectId);
      const conversation = requireConversation(projectId, conversationId);
      return clone({
        conversation,
        messages: messagesByConversation.get(conversationId) ?? [],
      });
    },
    async sendMessage(projectId, conversationId, message) {
      await wait();
      requireProject(projectId);
      const conversation = requireConversation(projectId, conversationId);
      const existing = messagesByConversation.get(conversationId) ?? [];
      const userMessage: Message = {
        id: nextId("msg"),
        conversationId,
        role: "user",
        content: message,
        intent: "general_conversation",
        provider: null,
        createdAt: timestamp(),
      };
      const assistantMessage: Message = {
        id: nextId("msg"),
        conversationId,
        role: "assistant",
        content:
          "Preview mode (no API server configured), so this message was saved only in this browser session. Start the FastAPI backend and set VITE_API_BASE_URL to use saved project memory and model routing.",
        intent: "general_conversation",
        provider: "fixture",
        createdAt: timestamp(),
      };
      messagesByConversation.set(conversationId, [...existing, userMessage, assistantMessage]);
      const updated: Conversation = {
        ...conversation,
        title: conversation.title === "New conversation" && existing.length === 0 ? message.slice(0, 60) : conversation.title,
        updatedAt: assistantMessage.createdAt,
      };
      conversationsByProject.set(
        projectId,
        [updated, ...(conversationsByProject.get(projectId) ?? []).filter((item) => item.id !== conversationId)],
      );
      return clone({ conversation: updated, userMessage, assistantMessage, intent: "general_conversation" as const });
    },
  };
}

export const fixtureWorkspaceApi = createFixtureWorkspaceApi();

/** HTTP adapter when VITE_API_BASE_URL is set; clearly-labelled preview otherwise. */
export const workspaceApi: WorkspaceApi = apiBaseUrl ? httpWorkspaceApi : fixtureWorkspaceApi;
