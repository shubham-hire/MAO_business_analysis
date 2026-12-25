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

export type ResearchTaskStatus =
  | "pending"
  | "running"
  | "completed"
  | "partial"
  | "failed"
  | "skipped"
  | "cancelled";

export type ResearchTaskState = {
  taskId: string;
  agentKey: string;
  template: string;
  status: ResearchTaskStatus;
  attempts: number;
  warning: string | null;
  errorCode: string | null;
  sourceCount: number;
  claimCount: number;
  evidenceCount: number;
};

export type ResearchPlan = {
  objective: string;
  rationale: string;
  planner: "deterministic" | "llm";
  warnings: string[];
  tasks: {
    id: string;
    title: string;
    objective: string;
    agentKey: string;
    template: string;
    dependsOn: string[];
    maxRetries: number;
  }[];
};

export type ResearchRunSummary = {
  id: string;
  projectId: string;
  conversationId: string | null;
  status: string;
  productName: string;
  region: string;
  marketDefinition: string;
  createdAt: string;
  updatedAt: string;
  evidenceCount: number;
  sourceCount: number;
  claimCount: number;
  verifiedClaimCount: number;
  reportAvailable: boolean;
  warnings: { stage?: string | null; message: string }[];
  researchRequest: { objective: string; origin: "chat" | "workspace" } | null;
  researchPlan: ResearchPlan | null;
  researchTasks: ResearchTaskState[];
};

export type ResearchEvent = {
  id: string;
  runId: string;
  type: string;
  timestamp: string;
  message: string;
  status: string;
  actor: string;
  stage?: string | null;
  taskId?: string | null;
  agentKey?: string | null;
};

export type ResearchReport = {
  title: string;
  executiveSummary: string;
  overallRating: string;
  recommendation: string;
  dataGaps: string[];
  warnings: string[];
  isPartial: boolean;
};

export type ResearchRunDetail = ResearchRunSummary & {
  report: ResearchReport | null;
};

export type DashboardChange = {
  dashboardId: string;
  versionNumber: number;
  action: "created" | "edited" | "restored" | "unchanged";
};

export type DashboardCitation = {
  claimId: string;
  evidenceId: string;
  sourceId: string;
  sourceTitle: string;
  publisher: string;
  url: string;
  excerpt: string;
  relation: "supports" | "contradicts";
  evidenceGrade: string | null;
};

export type DashboardViewWidget = {
  id: string;
  kind:
    | "rating_overview"
    | "metric_card"
    | "claim_list"
    | "evidence_table"
    | "competitor_table"
    | "voice_themes"
    | "gap_list"
    | "note"
    | "run_comparison";
  title: string;
  runId: string | null;
  noteText?: string | null;
  attribution?: "user" | "assistant" | "system" | null;
  ratings?: { dimension: string; rating: string; explanation: string; dataGaps: string[] }[];
  metric?: {
    claimId: string;
    claimText: string;
    value: number;
    unit: string;
    currency?: string | null;
    year?: number | null;
    period?: string | null;
    region?: string | null;
    evidenceGrade: string | null;
    citation: DashboardCitation;
  } | null;
  claims?: {
    id: string;
    text: string;
    claimType: string;
    evidenceGrade: string | null;
    citations: DashboardCitation[];
  }[];
  evidence?: {
    claimId: string;
    claimText: string;
    evidenceGrade: string | null;
    citation: DashboardCitation;
  }[];
  competitors?: {
    competitorName: string;
    positioning: string;
    publishedPricing: string;
    pricingStatus: string;
    sourceIds: string[];
  }[];
  themes?: {
    theme: string;
    mentionCount: number;
    sampleSize: number;
    sentiment: string;
  }[];
  gaps?: string[];
  warnings?: string[];
  isPartial?: boolean | null;
  comparison?: RunComparison | null;
};

export type DashboardViewSection = {
  id: string;
  title: string;
  widgets: DashboardViewWidget[];
};

export type DashboardView = {
  title: string;
  sourceRunIds: string[];
  sections: DashboardViewSection[];
  resolvedAt: string;
};

export type DashboardVersionSummary = {
  versionNumber: number;
  summary: string;
  createdAt: string;
  createdBy: string;
  restoredFromVersionNumber: number | null;
};

export type DashboardVersion = DashboardVersionSummary & {
  document: {
    title: string;
    sections: {
      id: string;
      title: string;
      widgets: { id: string; kind: string; title: string }[];
    }[];
  };
  view: DashboardView;
};

export type DashboardDetail = {
  id: string;
  projectId: string;
  currentVersionNumber: number;
  currentVersion: DashboardVersion;
  versions: DashboardVersionSummary[];
  createdAt: string;
  updatedAt: string;
};

export type DashboardEditOp = Record<string, unknown>;

export type AgentTemplateDefinition = {
  key: string;
  name: string;
  description: string;
  template: string;
  capabilities: string[];
  permissions: string[];
  defaultBudget: Record<string, number>;
  maxBudget: Record<string, number>;
  maxTaskRetries: number;
  inputFields: string[];
  outputFields: string[];
  version: string;
  enabled: boolean;
};

export type UserAgentSummary = {
  key: string;
  name: string;
  description: string;
  template: string;
  capabilities: string[];
  focusTerms: string[];
  permissions: string[];
  defaultBudget: Record<string, number>;
  maxBudget: Record<string, number>;
  maxRetries: number;
  memoryScope: "task" | "project";
  enabled: boolean;
  inputFields: string[];
  outputFields: string[];
  currentVersionNumber: number;
  versionCount: number;
  createdAt: string;
  updatedAt: string;
};

export type UserAgentVersion = {
  versionNumber: number;
  summary: string;
  createdAt: string;
  createdBy: string;
  restoredFromVersionNumber: number | null;
  config: Omit<UserAgentSummary, "currentVersionNumber" | "versionCount" | "inputFields" | "outputFields" | "createdAt" | "updatedAt">;
};

export type UserAgentDetail = UserAgentSummary & {
  currentVersion: UserAgentVersion;
  versions: Omit<UserAgentVersion, "config">[];
};

export type UserAgentCreate = Omit<
  UserAgentVersion["config"],
  "key"
> & { key: string; changeSummary?: string };

export type AgentExecutionEvent = {
  id: string;
  executionId: string;
  type: string;
  timestamp: string;
  message: string;
  status: string;
  actor: string;
};

export type AgentExecutionSummary = {
  id: string;
  projectId: string;
  agentKey: string;
  agentVersionNumber: number;
  template: string;
  status: "queued" | "running" | "completed" | "partial" | "failed" | "cancelled";
  createdAt: string;
  updatedAt: string;
  startedAt: string | null;
  completedAt: string | null;
  errorCode: string | null;
  warning: string | null;
  events: AgentExecutionEvent[];
  input: {
    objective: string | null;
    inputRunId: string | null;
    memoryScope: "task" | "project";
    permissions: string[];
    budget: Record<string, number>;
    toolAudit: { calls: Record<string, number>; denied: string[] };
  };
};

export type AgentExecutionDetail = AgentExecutionSummary & {
  result: {
    sources: { id: string; title: string; url: string; publisher: string }[];
    claims: { id: string; text: string; verificationStatus: string }[];
    warnings: string[];
    toolAudit: { calls: Record<string, number>; denied: string[] };
  } | null;
};

export type ClaimDiffItem = {
  status: "added" | "removed" | "changed" | "unchanged";
  matchKey: string;
  subject: string;
  attribute: string;
  baseText: string | null;
  targetText: string | null;
  baseValue: number | null;
  targetValue: number | null;
  baseUnit: string | null;
  targetUnit: string | null;
  baseCurrency: string | null;
  targetCurrency: string | null;
  baseYear: number | null;
  targetYear: number | null;
  baseRegion: string | null;
  targetRegion: string | null;
  baseGrade: string | null;
  targetGrade: string | null;
  baseSourceUrl: string | null;
  targetSourceUrl: string | null;
  numericConflict: boolean;
};

export type DimensionDiffItem = {
  dimension: string;
  baseRating: string | null;
  targetRating: string | null;
  changed: boolean;
  baseExplanation: string | null;
  targetExplanation: string | null;
};

export type RunComparison = {
  projectId: string;
  baseRunId: string;
  targetRunId: string;
  baseStatus: string;
  targetStatus: string;
  baseCreatedAt: string;
  targetCreatedAt: string;
  baseOverallRating: string | null;
  targetOverallRating: string | null;
  addedClaims: ClaimDiffItem[];
  removedClaims: ClaimDiffItem[];
  changedClaims: ClaimDiffItem[];
  unchangedClaimCount: number;
  dimensionDiffs: DimensionDiffItem[];
  warnings: string[];
  summary: string;
};

export class ApiError extends Error {
  status: number;
  code?: string;
  retryAfterSeconds?: number;

  constructor(message: string, status: number, code?: string, retryAfterSeconds?: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

export type ChatResponse = {
  conversation: Conversation;
  userMessage: Message;
  assistantMessage: Message;
  intent: ConversationIntent;
  researchRun?: ResearchRunSummary | null;
  dashboard?: DashboardChange | null;
  agent?: UserAgentSummary | null;
  agentExecution?: AgentExecutionSummary | null;
};

export interface WorkspaceApi {
  listProjects(): Promise<Project[]>;
  createProject(input: ProjectCreate): Promise<Project>;
  updateProject(projectId: string, input: ProjectUpdate): Promise<Project>;
  listConversations(projectId: string): Promise<Conversation[]>;
  createConversation(projectId: string, title?: string): Promise<Conversation>;
  getConversation(projectId: string, conversationId: string): Promise<ConversationDetail>;
  sendMessage(projectId: string, conversationId: string, message: string): Promise<ChatResponse>;
  listResearchRuns(projectId: string): Promise<ResearchRunSummary[]>;
  getResearchRun(projectId: string, runId: string): Promise<ResearchRunDetail>;
  compareResearchRuns(projectId: string, baseRunId: string, targetRunId: string): Promise<RunComparison>;
  createResearchDraft(
    projectId: string,
    input?: { objective?: string; conversationId?: string },
  ): Promise<ResearchRunSummary>;
  confirmResearchRun(projectId: string, runId: string): Promise<ResearchRunSummary>;
  cancelResearchRun(projectId: string, runId: string): Promise<ResearchRunSummary>;
  retryResearchRun(projectId: string, runId: string): Promise<ResearchRunSummary>;
  getResearchEvents(
    projectId: string,
    runId: string,
    after?: string,
  ): Promise<{ events: ResearchEvent[] }>;
  streamResearchEvents(
    projectId: string,
    runId: string,
    onEvent: (event: ResearchEvent) => void,
    options?: { after?: string; signal?: AbortSignal },
  ): Promise<void>;
  getDashboard(projectId: string): Promise<DashboardDetail>;
  createDashboard(
    projectId: string,
    input?: { runId?: string; title?: string },
  ): Promise<DashboardDetail>;
  editDashboard(
    projectId: string,
    input: { baseVersionNumber?: number; summary?: string; ops: DashboardEditOp[] },
  ): Promise<DashboardDetail>;
  rollbackDashboard(projectId: string, versionNumber: number): Promise<DashboardDetail>;
  listAgentTemplates(projectId: string): Promise<AgentTemplateDefinition[]>;
  listAgents(projectId: string): Promise<UserAgentSummary[]>;
  createAgent(projectId: string, input: UserAgentCreate): Promise<UserAgentDetail>;
  getAgent(projectId: string, agentKey: string): Promise<UserAgentDetail>;
  createAgentVersion(
    projectId: string,
    agentKey: string,
    input: { config: UserAgentCreate; baseVersionNumber?: number; changeSummary?: string },
  ): Promise<UserAgentDetail>;
  rollbackAgent(projectId: string, agentKey: string, versionNumber: number): Promise<UserAgentDetail>;
  executeAgent(
    projectId: string,
    agentKey: string,
    input?: { objective?: string; inputRunId?: string },
  ): Promise<AgentExecutionDetail>;
  listAgentExecutions(projectId: string): Promise<AgentExecutionSummary[]>;
  getAgentExecution(projectId: string, executionId: string): Promise<AgentExecutionDetail>;
  cancelAgentExecution(projectId: string, executionId: string): Promise<AgentExecutionDetail>;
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
      throw new ApiError("Your session expired. Sign in again to continue.", 401, "unauthorized");
    }
    let message = `API request failed (${response.status})`;
    let code: string | undefined;
    try {
      const body = (await response.json()) as { error?: { code?: string; message?: string } };
      if (body?.error?.message) message = body.error.message;
      if (body?.error?.code) code = body.error.code;
    } catch {
      // Keep the status-based fallback when the error body is not JSON.
    }
    let retryAfterSeconds: number | undefined;
    if (response.status === 429) {
      const header = response.headers.get("Retry-After");
      const parsed = header ? Number.parseInt(header, 10) : Number.NaN;
      if (Number.isFinite(parsed) && parsed > 0) {
        retryAfterSeconds = parsed;
        message = `${message} Retry in ${parsed}s.`;
      }
    }
    throw new ApiError(message, response.status, code, retryAfterSeconds);
  }
  return response.json() as Promise<T>;
}

const TERMINAL_RESEARCH_STATUSES = new Set([
  "completed",
  "partial",
  "failed",
  "cancelled",
]);

function researchPath(projectId: string, runId?: string, suffix: string = ""): string {
  const base = `/projects/${encodeURIComponent(projectId)}/research`;
  return runId
    ? `${base}/${encodeURIComponent(runId)}${suffix}`
    : base;
}

async function pollResearchEvents(
  projectId: string,
  runId: string,
  onEvent: (event: ResearchEvent) => void,
  after: string | undefined,
  signal: AbortSignal | undefined,
): Promise<void> {
  let cursor = after;
  for (let attempt = 0; attempt < 120; attempt += 1) {
    if (signal?.aborted) return;
    const page = await httpWorkspaceApi.getResearchEvents(projectId, runId, cursor);
    for (const event of page.events) {
      cursor = event.id;
      onEvent(event);
      if (event.type === "run.status_changed" && TERMINAL_RESEARCH_STATUSES.has(event.status)) {
        return;
      }
    }
    const detail = await httpWorkspaceApi.getResearchRun(projectId, runId);
    if (TERMINAL_RESEARCH_STATUSES.has(detail.status)) return;
    await new Promise<void>((resolve) => window.setTimeout(resolve, 600));
  }
}

async function streamResearchEventsImpl(
  projectId: string,
  runId: string,
  onEvent: (event: ResearchEvent) => void,
  options?: { after?: string; signal?: AbortSignal },
): Promise<void> {
  const token = getToken();
  const url = researchPath(projectId, runId, "/events/stream") +
    (options?.after ? `?after=${encodeURIComponent(options.after)}` : "");
  try {
    const response = await fetch(`${apiBaseUrl}${url}`, {
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        Accept: "text/event-stream",
      },
      signal: options?.signal,
    });
    if (!response.ok || !response.body) {
      await pollResearchEvents(projectId, runId, onEvent, options?.after, options?.signal);
      return;
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let sawTerminal = false;
    while (!sawTerminal) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const frames = buffer.split("\n\n");
      buffer = frames.pop() ?? "";
      for (const frame of frames) {
        const lines = frame.split("\n");
        const eventLine = lines.find((line) => line.startsWith("event: "));
        const dataLine = lines.find((line) => line.startsWith("data: "));
        if (eventLine === "event: done" || eventLine === "event: stream_timeout") {
          sawTerminal = true;
          break;
        }
        if (dataLine && eventLine) {
          try {
            onEvent(JSON.parse(dataLine.slice(6)) as ResearchEvent);
          } catch {
            // Ignore malformed frames; polling fallback will catch up.
          }
        }
      }
    }
    if (!sawTerminal) {
      await pollResearchEvents(projectId, runId, onEvent, undefined, options?.signal);
    }
  } catch (error) {
    if (options?.signal?.aborted) return;
    if (error instanceof Error && error.name === "AbortError") return;
    await pollResearchEvents(projectId, runId, onEvent, options?.after, options?.signal);
  }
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
  listResearchRuns: (projectId) => request<ResearchRunSummary[]>(researchPath(projectId)),
  getResearchRun: (projectId, runId) =>
    request<ResearchRunDetail>(researchPath(projectId, runId)),
  compareResearchRuns: (projectId, baseRunId, targetRunId) =>
    request<RunComparison>(
      `${researchPath(projectId)}/compare?base=${encodeURIComponent(baseRunId)}&target=${encodeURIComponent(targetRunId)}`,
    ),
  createResearchDraft: (projectId, input) =>
    request<ResearchRunSummary>(researchPath(projectId), {
      method: "POST",
      body: JSON.stringify(input ?? {}),
    }),
  confirmResearchRun: (projectId, runId) =>
    request<ResearchRunSummary>(researchPath(projectId, runId, "/confirm"), {
      method: "POST",
      body: JSON.stringify({}),
    }),
  cancelResearchRun: (projectId, runId) =>
    request<ResearchRunSummary>(researchPath(projectId, runId, "/cancel"), {
      method: "POST",
    }),
  retryResearchRun: (projectId, runId) =>
    request<ResearchRunSummary>(researchPath(projectId, runId, "/retry"), {
      method: "POST",
    }),
  getResearchEvents: (projectId, runId, after) =>
    request<{ events: ResearchEvent[] }>(
      researchPath(projectId, runId, "/events") +
        (after ? `?after=${encodeURIComponent(after)}` : ""),
    ),
  streamResearchEvents: streamResearchEventsImpl,
  getDashboard: (projectId) =>
    request<DashboardDetail>(`/projects/${encodeURIComponent(projectId)}/dashboard`),
  createDashboard: (projectId, input) =>
    request<DashboardDetail>(`/projects/${encodeURIComponent(projectId)}/dashboard`, {
      method: "POST",
      body: JSON.stringify(input ?? {}),
    }),
  editDashboard: (projectId, input) =>
    request<DashboardDetail>(`/projects/${encodeURIComponent(projectId)}/dashboard/edits`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  rollbackDashboard: (projectId, versionNumber) =>
    request<DashboardDetail>(`/projects/${encodeURIComponent(projectId)}/dashboard/rollback`, {
      method: "POST",
      body: JSON.stringify({ versionNumber }),
    }),
  listAgentTemplates: (projectId) =>
    request<AgentTemplateDefinition[]>(`/projects/${encodeURIComponent(projectId)}/agent-templates`),
  listAgents: (projectId) =>
    request<UserAgentSummary[]>(`/projects/${encodeURIComponent(projectId)}/agents`),
  createAgent: (projectId, input) =>
    request<UserAgentDetail>(`/projects/${encodeURIComponent(projectId)}/agents`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  getAgent: (projectId, agentKey) =>
    request<UserAgentDetail>(
      `/projects/${encodeURIComponent(projectId)}/agents/${encodeURIComponent(agentKey)}`,
    ),
  createAgentVersion: (projectId, agentKey, input) =>
    request<UserAgentDetail>(
      `/projects/${encodeURIComponent(projectId)}/agents/${encodeURIComponent(agentKey)}/versions`,
      { method: "POST", body: JSON.stringify(input) },
    ),
  rollbackAgent: (projectId, agentKey, versionNumber) =>
    request<UserAgentDetail>(
      `/projects/${encodeURIComponent(projectId)}/agents/${encodeURIComponent(agentKey)}/rollback`,
      { method: "POST", body: JSON.stringify({ versionNumber }) },
    ),
  executeAgent: (projectId, agentKey, input) =>
    request<AgentExecutionDetail>(
      `/projects/${encodeURIComponent(projectId)}/agents/${encodeURIComponent(agentKey)}/execute`,
      { method: "POST", body: JSON.stringify(input ?? {}) },
    ),
  listAgentExecutions: (projectId) =>
    request<AgentExecutionSummary[]>(`/projects/${encodeURIComponent(projectId)}/agent-executions`),
  getAgentExecution: (projectId, executionId) =>
    request<AgentExecutionDetail>(
      `/projects/${encodeURIComponent(projectId)}/agent-executions/${encodeURIComponent(executionId)}`,
    ),
  cancelAgentExecution: (projectId, executionId) =>
    request<AgentExecutionDetail>(
      `/projects/${encodeURIComponent(projectId)}/agent-executions/${encodeURIComponent(executionId)}/cancel`,
      { method: "POST" },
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
    async listResearchRuns(projectId) {
      await wait();
      requireProject(projectId);
      return [];
    },
    async getResearchRun(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: research runs require the FastAPI backend.");
    },
    async compareResearchRuns(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: run comparison requires the FastAPI backend.");
    },
    async createResearchDraft(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: research runs require the FastAPI backend.");
    },
    async confirmResearchRun(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: research runs require the FastAPI backend.");
    },
    async cancelResearchRun(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: research runs require the FastAPI backend.");
    },
    async retryResearchRun(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: research runs require the FastAPI backend.");
    },
    async getResearchEvents(projectId) {
      await wait();
      requireProject(projectId);
      return { events: [] };
    },
    async streamResearchEvents(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: research runs require the FastAPI backend.");
    },
    async getDashboard(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: dashboards require the FastAPI backend.");
    },
    async createDashboard(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: dashboards require the FastAPI backend.");
    },
    async editDashboard(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: dashboards require the FastAPI backend.");
    },
    async rollbackDashboard(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: dashboards require the FastAPI backend.");
    },
    async listAgentTemplates(projectId) {
      await wait();
      requireProject(projectId);
      return [];
    },
    async listAgents(projectId) {
      await wait();
      requireProject(projectId);
      return [];
    },
    async createAgent(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: persistent agents require the FastAPI backend.");
    },
    async getAgent(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: persistent agents require the FastAPI backend.");
    },
    async createAgentVersion(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: persistent agents require the FastAPI backend.");
    },
    async rollbackAgent(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: persistent agents require the FastAPI backend.");
    },
    async executeAgent(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: agent executions require the FastAPI backend.");
    },
    async listAgentExecutions(projectId) {
      await wait();
      requireProject(projectId);
      return [];
    },
    async getAgentExecution(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: agent executions require the FastAPI backend.");
    },
    async cancelAgentExecution(projectId) {
      await wait();
      requireProject(projectId);
      throw new Error("Preview mode: agent executions require the FastAPI backend.");
    },
  };
}

export const fixtureWorkspaceApi = createFixtureWorkspaceApi();

/** HTTP adapter when VITE_API_BASE_URL is set; clearly-labelled preview otherwise. */
export const workspaceApi: WorkspaceApi = apiBaseUrl ? httpWorkspaceApi : fixtureWorkspaceApi;
