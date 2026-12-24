import { useState, type FormEvent } from "react";
import type {
  AgentExecutionDetail,
  AgentTemplateDefinition,
  UserAgentCreate,
  UserAgentDetail,
  UserAgentSummary,
} from "./api";

type AgentsPanelProps = {
  templates: AgentTemplateDefinition[];
  agents: UserAgentSummary[];
  selectedAgent: UserAgentDetail | null;
  executions: AgentExecutionDetail[];
  loading: boolean;
  busy: boolean;
  error: string;
  onCreate: (input: UserAgentCreate) => void;
  onSelectAgent: (key: string) => void;
  onExecute: (key: string) => void;
  onRollback: (key: string, versionNumber: number) => void;
  onCancelExecution: (executionId: string) => void;
  onRefresh: () => void;
};

function splitList(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function AgentsPanel({
  templates,
  agents,
  selectedAgent,
  executions,
  loading,
  busy,
  error,
  onCreate,
  onSelectAgent,
  onExecute,
  onRollback,
  onCancelExecution,
  onRefresh,
}: AgentsPanelProps) {
  const [key, setKey] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [template, setTemplate] = useState(templates[0]?.template ?? "market_research");
  const [capabilities, setCapabilities] = useState(templates[0]?.capabilities.join(", ") ?? "");
  const [focusTerms, setFocusTerms] = useState("");
  const [permissions, setPermissions] = useState<string[]>(templates[0]?.permissions ?? []);
  const [memoryScope, setMemoryScope] = useState<"task" | "project">("task");

  const preset: AgentTemplateDefinition | undefined = templates.find((item) => item.template === template);

  function handleTemplateChange(next: string) {
    setTemplate(next);
    const nextPreset = templates.find((item) => item.template === next);
    if (nextPreset) {
      setCapabilities(nextPreset.capabilities.join(", "));
      setPermissions(nextPreset.permissions);
    }
  }

  function togglePermission(permission: string) {
    setPermissions((current) =>
      current.includes(permission) ? current.filter((item) => item !== permission) : [...current, permission],
    );
  }

  function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !preset) return;
    onCreate({
      key: key.trim(),
      name: name.trim(),
      description: description.trim(),
      template,
      capabilities: splitList(capabilities),
      focusTerms: splitList(focusTerms),
      permissions,
      defaultBudget: preset.defaultBudget,
      maxBudget: preset.maxBudget,
      maxRetries: 0,
      memoryScope,
      enabled: true,
      changeSummary: "Created in Agents panel.",
    });
    setKey("");
    setName("");
    setDescription("");
    setFocusTerms("");
  }

  return (
    <section className="ws-research" aria-labelledby="ws-agents-heading">
      <header className="ws-overview-header">
        <div>
          <span className="ws-eyebrow">Agents</span>
          <h1 id="ws-agents-heading" className="ws-overview-title">Persistent agent registry</h1>
          <p className="ws-create-lead">
            Versioned, declarative configurations of the vetted research templates. Budgets, permissions
            and tool access are enforced by the backend registry; no user code is executed.
          </p>
        </div>
        <button type="button" className="ws-button ws-button-small" onClick={onRefresh} disabled={busy}>
          Refresh
        </button>
      </header>

      {error ? <div className="ws-chat-error" role="alert">{error}</div> : null}

      {loading ? (
        <div className="ws-state" role="status"><p>Loading agents…</p></div>
      ) : (
        <div className="ws-research-grid">
          <div className="ws-card ws-research-list" aria-label="User agents">
            <h2>Your agents ({agents.length})</h2>
            {agents.length === 0 ? (
              <p className="ws-research-meta">No persistent agents yet. Create one with the form below or ask the assistant.</p>
            ) : (
              agents.map((agent) => (
                <button
                  key={agent.key}
                  type="button"
                  className={`ws-research-item ${selectedAgent?.key === agent.key ? "ws-research-item-active" : ""}`}
                  onClick={() => onSelectAgent(agent.key)}
                >
                  <span className="ws-research-item-top">
                    <strong>{agent.name}</strong>
                    <span className="ws-badge">{agent.enabled ? "enabled" : "disabled"}</span>
                  </span>
                  <span className="ws-research-item-meta">
                    {agent.key} · v{agent.currentVersionNumber} · {agent.template}
                  </span>
                </button>
              ))
            )}
          </div>

          <div className="ws-card ws-research-detail" aria-label="Selected agent">
            {selectedAgent ? (
              <>
                <h2>{selectedAgent.name} — v{selectedAgent.currentVersionNumber}</h2>
                <p className="ws-research-meta">
                  {selectedAgent.key} · {selectedAgent.template} · memory: {selectedAgent.memoryScope}
                </p>
                <p>{selectedAgent.description}</p>
                <p className="ws-research-meta">
                  Permissions: {selectedAgent.permissions.join(", ")} · focus: {selectedAgent.focusTerms.join(", ") || "none"}
                </p>
                <div className="ws-research-actions">
                  <button
                    type="button"
                    className="ws-button ws-button-primary"
                    disabled={busy || !selectedAgent.enabled}
                    onClick={() => onExecute(selectedAgent.key)}
                  >
                    Execute agent
                  </button>
                </div>
                <div className="ws-research-section">
                  <h3>Versions</h3>
                  <ul className="ws-research-list-plain">
                    {selectedAgent.versions.map((version) => (
                      <li key={version.versionNumber}>
                        <span className="ws-badge">v{version.versionNumber}</span> {version.summary}
                        {version.versionNumber < selectedAgent.currentVersionNumber ? (
                          <button
                            type="button"
                            className="ws-button ws-button-small"
                            disabled={busy}
                            onClick={() => onRollback(selectedAgent.key, version.versionNumber)}
                          >
                            Restore v{version.versionNumber}
                          </button>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                </div>
              </>
            ) : (
              <p className="ws-research-meta">Select an agent to inspect its versions and execute it.</p>
            )}
          </div>
        </div>
      )}

      <form className="ws-card ws-research-create" onSubmit={handleCreate}>
        <h2>Create a persistent agent</h2>
        <div className="ws-dashboard-widgets">
          <label className="ws-field-label">
            Key
            <input
              className="ws-input"
              value={key}
              onChange={(event) => setKey(event.target.value)}
              placeholder="pricing_scout"
              maxLength={64}
              required
            />
          </label>
          <label className="ws-field-label">
            Name
            <input
              className="ws-input"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Pricing Scout"
              maxLength={160}
              required
            />
          </label>
          <label className="ws-field-label">
            Vetted template
            <select
              className="ws-input"
              value={template}
              onChange={(event) => handleTemplateChange(event.target.value)}
            >
              {templates.map((item) => (
                <option key={item.template} value={item.template}>
                  {item.name} ({item.template})
                </option>
              ))}
            </select>
          </label>
          <label className="ws-field-label">
            Memory scope
            <select
              className="ws-input"
              value={memoryScope}
              onChange={(event) => setMemoryScope(event.target.value as "task" | "project")}
            >
              <option value="task">Task only</option>
              <option value="project">Project profile context</option>
            </select>
          </label>
        </div>
        <label className="ws-field-label">
          Description
          <textarea
            className="ws-input"
            rows={2}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder="Collects bounded public pricing evidence."
            maxLength={1000}
            required
          />
        </label>
        <div className="ws-dashboard-widgets">
          <label className="ws-field-label">
            Capability tags (comma separated)
            <input
              className="ws-input"
              value={capabilities}
              onChange={(event) => setCapabilities(event.target.value)}
            />
          </label>
          <label className="ws-field-label">
            Focus terms (comma separated)
            <input
              className="ws-input"
              value={focusTerms}
              onChange={(event) => setFocusTerms(event.target.value)}
              placeholder="subscription pricing, India"
            />
          </label>
        </div>
        <fieldset className="ws-agent-permissions">
          <legend>Allowed vetted permissions</legend>
          {(preset?.permissions ?? []).map((permission) => (
            <label key={permission} className="ws-agent-permission">
              <input
                type="checkbox"
                checked={permissions.includes(permission)}
                onChange={() => togglePermission(permission)}
              />
              {permission}
            </label>
          ))}
        </fieldset>
        <button type="submit" className="ws-button ws-button-primary" disabled={busy || !preset}>
          {busy ? "Working…" : "Create agent"}
        </button>
      </form>

      <div className="ws-card ws-research-section" aria-label="Agent execution history">
        <h3>Execution history ({executions.length})</h3>
        {executions.length === 0 ? (
          <p className="ws-research-meta">No agent executions yet.</p>
        ) : (
          <ul className="ws-research-list-plain">
            {executions.map((execution) => (
              <li key={execution.id}>
                <span className="ws-badge">{execution.status}</span>{" "}
                <strong>{execution.agentKey}</strong> v{execution.agentVersionNumber} · {execution.id}
                {execution.warning ? ` — ${execution.warning}` : ""}
                {execution.result
                  ? ` · ${execution.result.sources.length} sources, ${execution.result.claims.length} claims`
                  : ""}
                {execution.result?.toolAudit.denied.length ? (
                  <p className="ws-research-meta">
                    Tool audit denied: {execution.result.toolAudit.denied.join("; ")}
                  </p>
                ) : null}
                {execution.status === "queued" || execution.status === "running" ? (
                  <button
                    type="button"
                    className="ws-button ws-button-small"
                    disabled={busy}
                    onClick={() => onCancelExecution(execution.id)}
                  >
                    Cancel
                  </button>
                ) : null}
                <ul className="ws-research-events">
                  {execution.events.map((event) => (
                    <li key={event.id}>
                      <span className="ws-research-item-meta">{event.type}</span> {event.message}
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
