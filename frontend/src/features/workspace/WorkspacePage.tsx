import { useCallback, useEffect, useState } from "react";
import {
  workspaceApi,
  type ChatResponse,
  type Conversation,
  type ConversationDetail,
  type Message,
  type Project,
  type ProjectUpdate,
  type WorkspaceApi,
} from "./api";
import { ChatPanel } from "./ChatPanel";
import { ProductProfileForm } from "./ProductProfileForm";
import { profileFormValues, type ProfileFormSubmission } from "./profileForm";
import { ProjectOverview } from "./ProjectOverview";
import { WorkspaceSidebar } from "./WorkspaceSidebar";
import "./workspace.css";

type WorkspacePageProps = {
  projectId?: string;
  userEmail?: string;
  onNavigateProject: (projectId: string | undefined, options?: { replace?: boolean }) => void;
  onLogout?: () => void;
  onOpenBriefs: () => void;
  apiProp?: WorkspaceApi;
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
  onNavigateProject,
  onLogout,
  onOpenBriefs,
  apiProp = workspaceApi,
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
    } catch (caught) {
      setChatError(errorMessage(caught, "The message could not be sent."));
    } finally {
      setSending(false);
    }
  }, [projectId, draft, sending, activeConversationId, apiProp]);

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
    return <ProjectOverview project={selectedProject} onSaveProject={handleSaveProject} onOpenBriefs={onOpenBriefs} />;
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
        onSelectProject={(id) => handleSelectProject(id)}
        onNewProject={handleOpenCreate}
        onOpenBriefs={onOpenBriefs}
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
