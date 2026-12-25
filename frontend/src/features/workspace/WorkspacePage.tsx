import { useCallback, useEffect, useRef, useState } from "react";
import { adminApi, type AdminApi, type AuditRecord } from "../admin/api";
import type { UserRole } from "../auth/auth";
import {
  workspaceApi,
  type AgentExecutionDetail,
  type AgentTemplateDefinition,
  type ChatResponse,
  type Conversation,
  type ConversationDetail,
  type DashboardDetail,
  type Message,
  type Project,
  type ProjectUpdate,
  type ResearchEvent,
  type ResearchRunDetail,
  type ResearchRunSummary,
  type RunComparison,
  type UserAgentCreate,
  type UserAgentDetail,
  type UserAgentSummary,
  type WorkspaceApi,
} from "./api";
import { AgentsPanel } from "./AgentsPanel";
import { ChatPanel } from "./ChatPanel";
import { DashboardsPanel } from "./DashboardsPanel";
import { ProjectAuditPanel } from "./ProjectAuditPanel";
import { ResearchPanel } from "./ResearchPanel";
import { RunComparisonPanel } from "./RunComparisonPanel";
import { ProductProfileForm } from "./ProductProfileForm";
import { profileFormValues, type ProfileFormSubmission } from "./profileForm";
import { ProjectOverview } from "./ProjectOverview";
import { WorkspaceSidebar } from "./WorkspaceSidebar";
import "./workspace.css";

type WorkspacePageProps = {
  projectId?: string;
  userEmail?: string;
  userRole?: UserRole;
  onNavigateProject: (projectId: string | undefined, options?: { replace?: boolean }) => void;
  onLogout?: () => void;
  onOpenBriefs: () => void;
  onOpenAdmin?: () => void;
  apiProp?: WorkspaceApi;
  adminApiProp?: AdminApi;
};

type NavigateOptions = { replace?: boolean };

function errorMessage(caught: unknown, fallback: string): string {
  return caught instanceof Error && caught.message ? caught.message : fallback;
}

function sortByUpdated<T extends { updatedAt: string }>(items: T[]): T[] {
  return [...items].sort((left, right) => right.updatedAt.localeCompare(left.updatedAt));
}

export function WorkspacePage({
  projectId,
  userEmail,
  userRole = "user",
  onNavigateProject,
  onLogout,
  onOpenBriefs,
  onOpenAdmin,
  apiProp = workspaceApi,
  adminApiProp = adminApi,
}: WorkspacePageProps) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState("");
  const [reloadKey, setReloadKey] = useState(0);

  const [showCreate, setShowCreate] = useState(false);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState("");

  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversationsLoading, setConversationsLoading] = useState(false);
  const [activeConversationId, setActiveConversationId] = useState<string | undefined>();
  const [messages, setMessages] = useState<Message[]>([]);
  const [threadLoading, setThreadLoading] = useState(false);
  const [sending, setSending] = useState(false);
  const [chatError, setChatError] = useState("");
  const [draft, setDraft] = useState("");

  const [mainTab, setMainTab] = useState<"overview" | "research" | "compare" | "dashboard" | "agents" | "audit">("overview");
  const [researchRuns, setResearchRuns] = useState<ResearchRunSummary[]>([]);
  const [selectedResearchRunId, setSelectedResearchRunId] = useState<string | undefined>();
  const [researchDetail, setResearchDetail] = useState<ResearchRunDetail | null>(null);
  const [researchEvents, setResearchEvents] = useState<ResearchEvent[]>([]);
  const [researchLoading, setResearchLoading] = useState(false);
  const [researchBusy, setResearchBusy] = useState(false);
  const [researchError, setResearchError] = useState("");
  const streamAbortRef = useRef<AbortController | null>(null);

  const [comparison, setComparison] = useState<RunComparison | null>(null);
  const [comparisonLoading, setComparisonLoading] = useState(false);
  const [comparisonPinning, setComparisonPinning] = useState(false);
  const [comparisonError, setComparisonError] = useState("");

  const [auditRecords, setAuditRecords] = useState<AuditRecord[]>([]);
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditError, setAuditError] = useState("");

  const [dashboard, setDashboard] = useState<DashboardDetail | null>(null);
  const [dashboardLoading, setDashboardLoading] = useState(false);
  const [dashboardBusy, setDashboardBusy] = useState(false);
  const [dashboardError, setDashboardError] = useState("");

  const [agentTemplates, setAgentTemplates] = useState<AgentTemplateDefinition[]>([]);
  const [agents, setAgents] = useState<UserAgentSummary[]>([]);
  const [selectedAgentKey, setSelectedAgentKey] = useState<string | undefined>();
  const [agentDetail, setAgentDetail] = useState<UserAgentDetail | null>(null);
  const [executions, setExecutions] = useState<AgentExecutionDetail[]>([]);
  const [agentsLoading, setAgentsLoading] = useState(false);
  const [agentsBusy, setAgentsBusy] = useState(false);
  const [agentsError, setAgentsError] = useState("");

  const selectedProject = projects.find((project) => project.id === projectId);

  useEffect(() => {
    let cancelled = false;
    // Fetching is this page's one legitimate source-to-state sync.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setProjectsLoading(true);
    apiProp
      .listProjects()
      .then((list) => {
        if (cancelled) return;
        setProjects(list);
        setProjectsError("");
      })
      .catch((caught: unknown) => {
        if (cancelled) return;
        setProjectsError(errorMessage(caught, "We could not load your projects."));
      })
      .finally(() => {
        if (!cancelled) setProjectsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [apiProp, reloadKey]);

  useEffect(() => {
    if (!projectId && projects.length > 0 && !showCreate) {
      onNavigateProject(projects[0].id, { replace: true });
    }
  }, [projectId, projects, showCreate, onNavigateProject]);

  useEffect(() => {
    let cancelled = false;
    // Switching projects resets the thread state before loading the next one.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setConversations([]);
    setActiveConversationId(undefined);
    setMessages([]);
    setDraft("");
    setChatError("");
    setMainTab("overview");
    setResearchRuns([]);
    setSelectedResearchRunId(undefined);
    setResearchDetail(null);
    setResearchEvents([]);
    setResearchError("");
    streamAbortRef.current?.abort();
    streamAbortRef.current = null;
    setComparison(null);
    setComparisonError("");
    setAuditRecords([]);
    setAuditError("");
    setDashboard(null);
    setDashboardError("");
    setAgentTemplates([]);
    setAgents([]);
    setSelectedAgentKey(undefined);
    setAgentDetail(null);
    setExecutions([]);
    setAgentsError("");
    if (!projectId) return;

    setConversationsLoading(true);
    (async () => {
      try {
        const list = await apiProp.listConversations(projectId);
        if (cancelled) return;
        setConversations(list);
        if (list.length > 0) {
          const detail = await apiProp.getConversation(projectId, list[0].id);
          if (cancelled) return;
          setActiveConversationId(detail.conversation.id);
          setMessages(detail.messages);
        }
      } catch (caught) {
        if (!cancelled) {
          setChatError(errorMessage(caught, "We could not load conversations for this project."));
        }
      } finally {
        if (!cancelled) setConversationsLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [projectId, apiProp]);

  const handleOpenCreate = useCallback(() => {
    setCreateError("");
    setShowCreate(true);
  }, []);

  const handleCreate = useCallback(
    async (submission: ProfileFormSubmission) => {
      setCreating(true);
      setCreateError("");
      try {
        const created = await apiProp.createProject(submission);
        setProjects((current) => [created, ...current.filter((project) => project.id !== created.id)]);
        setShowCreate(false);
        onNavigateProject(created.id);
      } catch (caught) {
        setCreateError(errorMessage(caught, "We could not create this project."));
      } finally {
        setCreating(false);
      }
    },
    [apiProp, onNavigateProject],
  );

  const handleSaveProject = useCallback(
    async (update: ProjectUpdate) => {
      if (!projectId) throw new Error("No project is selected.");
      const updated = await apiProp.updateProject(projectId, update);
      setProjects((current) =>
        sortByUpdated(current.map((project) => (project.id === updated.id ? updated : project))),
      );
    },
    [apiProp, projectId],
  );

  const handleNewConversation = useCallback(() => {
    if (sending || conversationsLoading || threadLoading) return;
    setActiveConversationId(undefined);
    setMessages([]);
    setDraft("");
    setChatError("");
    window.setTimeout(() => document.getElementById("ws-composer-input")?.focus(), 0);
  }, [sending, conversationsLoading, threadLoading]);

  const handleSelectConversation = useCallback(
    async (conversationId: string) => {
      if (!projectId || sending || conversationId === activeConversationId) return;
      setThreadLoading(true);
      setChatError("");
      try {
        const detail: ConversationDetail = await apiProp.getConversation(projectId, conversationId);
        setActiveConversationId(detail.conversation.id);
        setMessages(detail.messages);
      } catch (caught) {
        setChatError(errorMessage(caught, "We could not load that conversation."));
      } finally {
        setThreadLoading(false);
      }
    },
    [projectId, apiProp, sending, activeConversationId],
  );

  const loadResearchDetail = useCallback(
    async (targetProjectId: string, runId: string) => {
      const [detail, page] = await Promise.all([
        apiProp.getResearchRun(targetProjectId, runId),
        apiProp.getResearchEvents(targetProjectId, runId),
      ]);
      setResearchDetail(detail);
      setResearchEvents(page.events);
      streamAbortRef.current?.abort();
      const controller = new AbortController();
      streamAbortRef.current = controller;
      const seen = new Set(page.events.map((event) => event.id));
      void apiProp
        .streamResearchEvents(
          targetProjectId,
          runId,
          (event) => {
            if (seen.has(event.id)) return;
            seen.add(event.id);
            setResearchEvents((current) => [...current, event]);
          },
          { after: page.events.at(-1)?.id, signal: controller.signal },
        )
        .then(async () => {
          const [finalDetail, finalPage] = await Promise.all([
            apiProp.getResearchRun(targetProjectId, runId),
            apiProp.getResearchEvents(targetProjectId, runId),
          ]);
          setResearchDetail(finalDetail);
          setResearchEvents(finalPage.events);
        })
        .catch((caught: unknown) => {
          setResearchError(errorMessage(caught, "Live research updates could not be loaded."));
        });
    },
    [apiProp],
  );

  const loadResearch = useCallback(
    async (targetProjectId: string, preferredRunId?: string) => {
      setResearchLoading(true);
      setResearchError("");
      try {
        const runs = await apiProp.listResearchRuns(targetProjectId);
        setResearchRuns(runs);
        const chosen = runs.find((run) => run.id === preferredRunId) ?? runs[0];
        setSelectedResearchRunId(chosen?.id);
        if (chosen) {
          await loadResearchDetail(targetProjectId, chosen.id);
        } else {
          setResearchDetail(null);
          setResearchEvents([]);
        }
      } catch (caught) {
        setResearchError(errorMessage(caught, "We could not load research runs for this project."));
      } finally {
        setResearchLoading(false);
      }
    },
    [apiProp, loadResearchDetail],
  );

  const handleOpenResearch = useCallback(() => {
    if (!projectId) return;
    setMainTab("research");
    void loadResearch(projectId, selectedResearchRunId);
  }, [projectId, selectedResearchRunId, loadResearch]);

  const handleOpenCompare = useCallback(() => {
    if (!projectId) return;
    setMainTab("compare");
    setComparisonError("");
    void apiProp
      .listResearchRuns(projectId)
      .then((runs) => setResearchRuns(runs))
      .catch((caught: unknown) => {
        setComparisonError(errorMessage(caught, "We could not load research runs to compare."));
      });
  }, [projectId, apiProp]);

  const handleCompareRuns = useCallback(
    async (baseRunId: string, targetRunId: string) => {
      if (!projectId) return;
      setComparisonLoading(true);
      setComparisonError("");
      try {
        setComparison(await apiProp.compareResearchRuns(projectId, baseRunId, targetRunId));
      } catch (caught) {
        setComparisonError(errorMessage(caught, "Could not compare those research runs."));
      } finally {
        setComparisonLoading(false);
      }
    },
    [projectId, apiProp],
  );

  const handlePinComparison = useCallback(
    async (baseRunId: string, targetRunId: string) => {
      if (!projectId) return;
      setComparisonPinning(true);
      setComparisonError("");
      try {
        let current: DashboardDetail;
        try {
          current = await apiProp.getDashboard(projectId);
        } catch (caught) {
          if (errorMessage(caught, "").includes("does not have a dashboard yet")) {
            current = await apiProp.createDashboard(projectId, { runId: targetRunId });
          } else {
            throw caught;
          }
        }
        const firstSection = current.currentVersion.document.sections[0];
        if (!firstSection) throw new Error("No dashboard section is available.");
        const usedIds = new Set(
          current.currentVersion.document.sections.flatMap((section) =>
            section.widgets.map((widget) => widget.id),
          ),
        );
        let idx = 1;
        while (usedIds.has(`comparison_${idx}`)) idx += 1;
        const updated = await apiProp.editDashboard(projectId, {
          baseVersionNumber: current.currentVersionNumber,
          summary: `Pinned comparison (${baseRunId} vs ${targetRunId})`,
          ops: [
            {
              op: "add_widget",
              sectionId: firstSection.id,
              widget: {
                id: `comparison_${idx}`,
                kind: "run_comparison",
                title: "Run comparison",
                baseRunId,
                runId: targetRunId,
              },
            },
          ],
        });
        setDashboard(updated);
        setMainTab("dashboard");
      } catch (caught) {
        setComparisonError(errorMessage(caught, "Could not pin comparison to the dashboard."));
      } finally {
        setComparisonPinning(false);
      }
    },
    [projectId, apiProp],
  );

  const handleOpenAudit = useCallback(() => {
    if (!projectId) return;
    setMainTab("audit");
    setAuditLoading(true);
    setAuditError("");
    void adminApiProp
      .listProjectAuditLogs(projectId, 100)
      .then((records) => setAuditRecords(records))
      .catch((caught: unknown) => {
        setAuditError(errorMessage(caught, "Could not load project audit history."));
      })
      .finally(() => setAuditLoading(false));
  }, [projectId, adminApiProp]);

  const handleSelectResearchRun = useCallback(
    (runId: string) => {
      if (!projectId) return;
      setSelectedResearchRunId(runId);
      setResearchError("");
      void loadResearchDetail(projectId, runId).catch((caught: unknown) => {
        setResearchError(errorMessage(caught, "We could not load that research run."));
      });
    },
    [projectId, loadResearchDetail],
  );

  const handleResearchAction = useCallback(
    async (
      action: "create" | "confirm" | "cancel" | "retry",
      objectiveOrRunId?: string,
    ) => {
      if (!projectId) return;
      setResearchBusy(true);
      setResearchError("");
      try {
        let chosenId = selectedResearchRunId;
        if (action === "create") {
          const created = await apiProp.createResearchDraft(projectId, {
            objective: objectiveOrRunId || undefined,
          });
          chosenId = created.id;
          setSelectedResearchRunId(created.id);
        } else if (objectiveOrRunId) {
          chosenId = objectiveOrRunId;
          if (action === "confirm") {
            await apiProp.confirmResearchRun(projectId, objectiveOrRunId);
          } else if (action === "cancel") {
            await apiProp.cancelResearchRun(projectId, objectiveOrRunId);
          } else {
            await apiProp.retryResearchRun(projectId, objectiveOrRunId);
          }
        }
        await loadResearch(projectId, chosenId);
      } catch (caught) {
        setResearchError(errorMessage(caught, "That research action could not be completed."));
      } finally {
        setResearchBusy(false);
      }
    },
    [projectId, selectedResearchRunId, apiProp, loadResearch],
  );

  const loadDashboard = useCallback(
    async (targetProjectId: string) => {
      setDashboardLoading(true);
      setDashboardError("");
      try {
        setDashboard(await apiProp.getDashboard(targetProjectId));
      } catch (caught) {
        const message = errorMessage(caught, "We could not load the dashboard.");
        if (message.includes("does not have a dashboard yet")) {
          setDashboard(null);
        } else {
          setDashboardError(message);
        }
      } finally {
        setDashboardLoading(false);
      }
    },
    [apiProp],
  );

  const loadAgents = useCallback(
    async (targetProjectId: string, preferredKey?: string) => {
      setAgentsLoading(true);
      setAgentsError("");
      try {
        const [templates, summaries, history] = await Promise.all([
          apiProp.listAgentTemplates(targetProjectId),
          apiProp.listAgents(targetProjectId),
          apiProp.listAgentExecutions(targetProjectId),
        ]);
        setAgentTemplates(templates);
        setAgents(summaries);
        const chosenKey = preferredKey ?? summaries.find((item) => item.key === selectedAgentKey)?.key ?? summaries[0]?.key;
        setSelectedAgentKey(chosenKey);
        const [detail, fullHistory] = await Promise.all([
          chosenKey ? apiProp.getAgent(targetProjectId, chosenKey) : Promise.resolve(null),
          Promise.all(history.slice(0, 10).map((item) => apiProp.getAgentExecution(targetProjectId, item.id))),
        ]);
        setAgentDetail(detail);
        setExecutions(fullHistory);
      } catch (caught) {
        setAgentsError(errorMessage(caught, "We could not load the agent registry."));
      } finally {
        setAgentsLoading(false);
      }
    },
    [apiProp, selectedAgentKey],
  );

  const handleOpenDashboard = useCallback(() => {
    if (!projectId) return;
    setMainTab("dashboard");
    void loadDashboard(projectId);
  }, [projectId, loadDashboard]);

  const handleOpenAgents = useCallback(() => {
    if (!projectId) return;
    setMainTab("agents");
    void loadAgents(projectId);
  }, [projectId, loadAgents]);

  const handleDashboardAction = useCallback(
    async (action: "create" | "rollback", versionNumber?: number) => {
      if (!projectId) return;
      setDashboardBusy(true);
      setDashboardError("");
      try {
        if (action === "create") {
          await apiProp.createDashboard(projectId, {});
        } else if (versionNumber !== undefined) {
          await apiProp.rollbackDashboard(projectId, versionNumber);
        }
        await loadDashboard(projectId);
      } catch (caught) {
        setDashboardError(errorMessage(caught, "That dashboard action could not be completed."));
      } finally {
        setDashboardBusy(false);
      }
    },
    [projectId, apiProp, loadDashboard],
  );

  const handleAgentsAction = useCallback(
    async (
      action: "create" | "select" | "execute" | "rollback" | "cancel",
      value?: string | { key: string; versionNumber: number } | UserAgentCreate,
    ) => {
      if (!projectId) return;
      setAgentsBusy(true);
      setAgentsError("");
      try {
        let preferredKey = selectedAgentKey;
        if (action === "create" && value && typeof value !== "string" && "key" in value && "capabilities" in value) {
          const created = await apiProp.createAgent(projectId, value);
          preferredKey = created.key;
          setSelectedAgentKey(created.key);
        } else if (action === "select" && typeof value === "string") {
          preferredKey = value;
          setSelectedAgentKey(value);
          setAgentDetail(await apiProp.getAgent(projectId, value));
        } else if (action === "execute" && typeof value === "string") {
          preferredKey = value;
          await apiProp.executeAgent(projectId, value);
        } else if (action === "rollback" && value && typeof value !== "string" && "versionNumber" in value) {
          preferredKey = value.key;
          await apiProp.rollbackAgent(projectId, value.key, value.versionNumber);
        } else if (action === "cancel" && typeof value === "string") {
          await apiProp.cancelAgentExecution(projectId, value);
        }
        await loadAgents(projectId, preferredKey);
      } catch (caught) {
        setAgentsError(errorMessage(caught, "That agent action could not be completed."));
      } finally {
        setAgentsBusy(false);
      }
    },
    [projectId, selectedAgentKey, apiProp, loadAgents],
  );

  const handleSend = useCallback(async () => {
    const text = draft.trim();
    if (!projectId || !text || sending) return;
    setSending(true);
    setChatError("");
    try {
      let conversationId = activeConversationId;
      if (!conversationId) {
        const created = await apiProp.createConversation(projectId);
        conversationId = created.id;
        setConversations((current) => [created, ...current.filter((item) => item.id !== created.id)]);
        setActiveConversationId(created.id);
      }
      const response: ChatResponse = await apiProp.sendMessage(projectId, conversationId, text);
      setMessages((current) => [...current, response.userMessage, response.assistantMessage]);
      setConversations((current) => [
        response.conversation,
        ...current.filter((item) => item.id !== response.conversation.id),
      ]);
      setDraft("");
      if (response.researchRun) {
        setMainTab("research");
        setSelectedResearchRunId(response.researchRun.id);
        void loadResearch(projectId, response.researchRun.id);
      }
      if (response.dashboard) {
        setMainTab("dashboard");
        void loadDashboard(projectId);
      }
      if (response.agent || response.agentExecution) {
        setMainTab("agents");
        void loadAgents(projectId, response.agent?.key);
      }
    } catch (caught) {
      setChatError(errorMessage(caught, "The message could not be sent."));
    } finally {
      setSending(false);
    }
  }, [projectId, draft, sending, activeConversationId, apiProp, loadResearch, loadDashboard, loadAgents]);

  function handleSelectProject(nextProjectId: string, options?: NavigateOptions) {
    if (sending) return;
    setShowCreate(false);
    setCreateError("");
    onNavigateProject(nextProjectId, options);
  }

  function renderMain() {
    if (projectsLoading) {
      return (
        <div className="ws-state" role="status">
          <p>Loading projects…</p>
        </div>
      );
    }
    if (projectsError) {
      return (
        <div className="ws-state" role="alert">
          <span className="ws-eyebrow">Workspace unavailable</span>
          <h1>We could not load this workspace</h1>
          <p>{projectsError}</p>
          <button type="button" className="ws-button ws-button-primary" onClick={() => setReloadKey((key) => key + 1)}>
            Try again
          </button>
        </div>
      );
    }
    if (showCreate) {
      return (
        <section className="ws-create" aria-labelledby="ws-new-project-heading">
          <header className="ws-overview-header">
            <div>
              <span className="ws-eyebrow">New project</span>
              <h1 id="ws-new-project-heading" className="ws-overview-title">Save a product profile</h1>
              <p className="ws-create-lead">
                Only the project name is required now. Product details can be filled in over time and are shared with
                the assistant in this project.
              </p>
            </div>
          </header>
          <div className="ws-card">
            <ProductProfileForm
              initialValues={profileFormValues()}
              submitLabel="Create project"
              busy={creating}
              submitError={createError}
              onSubmit={(submission) => {
                void handleCreate(submission);
              }}
              onCancel={() => {
                setShowCreate(false);
                setCreateError("");
              }}
            />
          </div>
        </section>
      );
    }
    if (!projectId) {
      if (projects.length === 0) {
        return (
          <div className="ws-empty">
            <span className="ws-eyebrow">Product workspace</span>
            <h1>Create your first project</h1>
            <p>
              Describe the product you want to test. Tracer saves the product profile and keeps every conversation
              with it, while evidence-first research briefs stay one click away.
            </p>
            <ol className="ws-empty-steps">
              <li><strong>1.</strong> Create a project and capture the product profile.</li>
              <li><strong>2.</strong> Ask questions in the assistant panel; each turn is saved.</li>
              <li><strong>3.</strong> Open Briefs to run the current research pipeline today.</li>
            </ol>
            <button type="button" className="ws-button ws-button-primary" onClick={handleOpenCreate}>
              Create project
            </button>
          </div>
        );
      }
      return (
        <div className="ws-state" role="status">
          <p>Opening project…</p>
        </div>
      );
    }
    if (!selectedProject) {
      return (
        <div className="ws-state">
          <span className="ws-eyebrow">Not found</span>
          <h1>Project not found</h1>
          <p>This project may have been removed, or the link belongs to another workspace.</p>
          {projects.length > 0 ? (
            <button
              type="button"
              className="ws-button ws-button-primary"
              onClick={() => handleSelectProject(projects[0].id, { replace: true })}
            >
              Open {projects[0].name}
            </button>
          ) : (
            <button type="button" className="ws-button ws-button-primary" onClick={handleOpenCreate}>
              Create a project
            </button>
          )}
        </div>
      );
    }
    return (
      <>
        <nav className="ws-tabs" aria-label="Project sections">
          <button
            type="button"
            className={`ws-tab ${mainTab === "overview" ? "ws-tab-active" : ""}`}
            aria-current={mainTab === "overview" ? "page" : undefined}
            onClick={() => setMainTab("overview")}
          >
            Overview
          </button>
          <button
            type="button"
            className={`ws-tab ${mainTab === "research" ? "ws-tab-active" : ""}`}
            aria-current={mainTab === "research" ? "page" : undefined}
            onClick={handleOpenResearch}
          >
            Research{researchRuns.length > 0 ? ` (${researchRuns.length})` : ""}
          </button>
          <button
            type="button"
            className={`ws-tab ${mainTab === "compare" ? "ws-tab-active" : ""}`}
            aria-current={mainTab === "compare" ? "page" : undefined}
            onClick={handleOpenCompare}
          >
            Compare
          </button>
          <button
            type="button"
            className={`ws-tab ${mainTab === "dashboard" ? "ws-tab-active" : ""}`}
            aria-current={mainTab === "dashboard" ? "page" : undefined}
            onClick={handleOpenDashboard}
          >
            Dashboard
          </button>
          <button
            type="button"
            className={`ws-tab ${mainTab === "agents" ? "ws-tab-active" : ""}`}
            aria-current={mainTab === "agents" ? "page" : undefined}
            onClick={handleOpenAgents}
          >
            Agents{agents.length > 0 ? ` (${agents.length})` : ""}
          </button>
          <button
            type="button"
            className={`ws-tab ${mainTab === "audit" ? "ws-tab-active" : ""}`}
            aria-current={mainTab === "audit" ? "page" : undefined}
            onClick={handleOpenAudit}
          >
            Audit
          </button>
        </nav>
        {mainTab === "research" ? (
          <ResearchPanel
            runs={researchRuns}
            selectedRunId={selectedResearchRunId}
            detail={researchDetail}
            events={researchEvents}
            loading={researchLoading}
            busy={researchBusy}
            error={researchError}
            onSelectRun={handleSelectResearchRun}
            onCreateDraft={(objective) => {
              void handleResearchAction("create", objective);
            }}
            onConfirm={(runId) => {
              void handleResearchAction("confirm", runId);
            }}
            onCancel={(runId) => {
              void handleResearchAction("cancel", runId);
            }}
            onRetry={(runId) => {
              void handleResearchAction("retry", runId);
            }}
            onRefresh={handleOpenResearch}
          />
        ) : mainTab === "compare" ? (
          <RunComparisonPanel
            runs={researchRuns}
            comparison={comparison}
            loading={comparisonLoading}
            pinning={comparisonPinning}
            error={comparisonError}
            onCompare={(baseRunId, targetRunId) => {
              void handleCompareRuns(baseRunId, targetRunId);
            }}
            onPin={(baseRunId, targetRunId) => {
              void handlePinComparison(baseRunId, targetRunId);
            }}
          />
        ) : mainTab === "dashboard" ? (
          <DashboardsPanel
            dashboard={dashboard}
            loading={dashboardLoading}
            busy={dashboardBusy}
            error={dashboardError}
            onCreate={() => {
              void handleDashboardAction("create");
            }}
            onRollback={(versionNumber) => {
              void handleDashboardAction("rollback", versionNumber);
            }}
            onRefresh={handleOpenDashboard}
          />
        ) : mainTab === "agents" ? (
          <AgentsPanel
            templates={agentTemplates}
            agents={agents}
            selectedAgent={agentDetail}
            executions={executions}
            loading={agentsLoading}
            busy={agentsBusy}
            error={agentsError}
            onCreate={(input) => {
              void handleAgentsAction("create", input);
            }}
            onSelectAgent={(key) => {
              void handleAgentsAction("select", key);
            }}
            onExecute={(key) => {
              void handleAgentsAction("execute", key);
            }}
            onRollback={(key, versionNumber) => {
              void handleAgentsAction("rollback", { key, versionNumber });
            }}
            onCancelExecution={(executionId) => {
              void handleAgentsAction("cancel", executionId);
            }}
            onRefresh={handleOpenAgents}
          />
        ) : mainTab === "audit" ? (
          <ProjectAuditPanel
            records={auditRecords}
            loading={auditLoading}
            error={auditError}
            onRefresh={handleOpenAudit}
          />
        ) : (
          <ProjectOverview project={selectedProject} onSaveProject={handleSaveProject} onOpenBriefs={onOpenBriefs} />
        )}
      </>
    );
  }

  const chatDisabled = !selectedProject || showCreate || projectsLoading || Boolean(projectsError);

  return (
    <div className="ws-app">
      <WorkspaceSidebar
        projects={projects}
        selectedProjectId={projectId}
        loading={projectsLoading}
        navigationDisabled={sending}
        userEmail={userEmail}
        userRole={userRole}
        onSelectProject={(id) => handleSelectProject(id)}
        onNewProject={handleOpenCreate}
        onOpenBriefs={onOpenBriefs}
        onOpenAdmin={onOpenAdmin}
        onLogout={onLogout}
      />
      <main className="ws-main">{renderMain()}</main>
      <aside className="ws-chat" aria-label="Project assistant">
        <ChatPanel
          conversations={conversations}
          activeConversationId={activeConversationId}
          messages={messages}
          loading={conversationsLoading || threadLoading}
          sending={sending}
          disabled={chatDisabled}
          error={chatError}
          draft={draft}
          onDraftChange={setDraft}
          onSend={() => {
            void handleSend();
          }}
          onSelectConversation={(id) => {
            void handleSelectConversation(id);
          }}
          onNewConversation={handleNewConversation}
        />
      </aside>
    </div>
  );
}
