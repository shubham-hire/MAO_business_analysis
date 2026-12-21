import { useEffect, useRef, type FormEvent, type KeyboardEvent } from "react";
import type { Conversation, Message } from "./api";

type ChatPanelProps = {
  conversations: Conversation[];
  activeConversationId?: string;
  messages: Message[];
  loading: boolean;
  sending: boolean;
  disabled?: boolean;
  error: string;
  draft: string;
  onDraftChange: (value: string) => void;
  onSend: () => void;
  onSelectConversation: (conversationId: string) => void;
  onNewConversation: () => void;
};

function providerLabel(provider: string): string {
  if (provider === "system") return "Workspace notice";
  if (provider === "offline") return "Offline mode";
  if (provider === "fixture") return "Preview";
  if (provider === "nvidia") return "NVIDIA";
  return provider;
}

export function ChatPanel({
  conversations,
  activeConversationId,
  messages,
  loading,
  sending,
  disabled = false,
  error,
  draft,
  onDraftChange,
  onSend,
  onSelectConversation,
  onNewConversation,
}: ChatPanelProps) {
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = listRef.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [messages]);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!sending && draft.trim()) onSend();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (!sending && draft.trim()) onSend();
    }
  }

  const controlsDisabled = loading || sending || disabled;

  return (
    <div className="ws-chat-panel">
      <header className="ws-chat-header">
        <div>
          <span className="ws-eyebrow">Conversation</span>
          <h2 className="ws-chat-title">AI assistant</h2>
        </div>
        <button
          type="button"
          className="ws-button ws-button-small"
          onClick={onNewConversation}
          disabled={controlsDisabled}
        >
          New conversation
        </button>
      </header>

      <div className="ws-chat-toolbar">
        <label htmlFor="ws-conversation-select" className="ws-sr-only">Conversation</label>
        <select
          id="ws-conversation-select"
          className="ws-select"
          value={activeConversationId ?? ""}
          disabled={controlsDisabled || conversations.length === 0}
          onChange={(event) => {
            if (event.target.value) onSelectConversation(event.target.value);
          }}
        >
          {activeConversationId === undefined ? (
            <option value="">New conversation</option>
          ) : null}
          {conversations.map((conversation) => (
            <option key={conversation.id} value={conversation.id}>
              {conversation.title}
            </option>
          ))}
        </select>
      </div>

      <div className="ws-message-list" ref={listRef} aria-live="polite" aria-busy={loading}>
        {loading ? (
          <p className="ws-chat-empty">Loading conversation…</p>
        ) : disabled ? (
          <div className="ws-chat-empty">
            <p className="ws-chat-empty-title">No project selected</p>
            <p>Select a project in the sidebar, or create one, to see its saved conversations and start chatting.</p>
          </div>
        ) : messages.length === 0 ? (
          <div className="ws-chat-empty">
            <p className="ws-chat-empty-title">Start a conversation about this project</p>
            <p>
              Ask what is saved in the product profile, or tell the assistant what you want to explore. Every turn is
              persisted to this project workspace.
            </p>
            <p className="ws-chat-example">Try: “What do you know about my product?”</p>
          </div>
        ) : (
          messages.map((message) => (
            <article key={message.id} className={`ws-message ws-message-${message.role}`}>
              <div className="ws-message-meta">
                <span>{message.role === "user" ? "You" : message.role === "assistant" ? "Tracer" : "System"}</span>
                {message.role === "assistant" && message.provider ? (
                  <span className="ws-badge">{providerLabel(message.provider)}</span>
                ) : null}
              </div>
              <p className="ws-message-content">{message.content}</p>
            </article>
          ))
        )}
      </div>

      <form className="ws-composer" onSubmit={handleSubmit}>
        {error ? <div className="ws-chat-error" role="alert">{error}</div> : null}
        <label htmlFor="ws-composer-input" className="ws-sr-only">Message</label>
        <textarea
          id="ws-composer-input"
          className="ws-input ws-composer-input"
          value={draft}
          rows={3}
          maxLength={4000}
          placeholder={disabled ? "Select a project to start chatting…" : "Ask about this project…"}
          disabled={sending || disabled}
          onChange={(event) => onDraftChange(event.target.value)}
          onKeyDown={handleKeyDown}
        />
        <div className="ws-composer-actions">
          <span className="ws-composer-hint">Enter to send · Shift+Enter for a new line</span>
          <button
            type="submit"
            className="ws-button ws-button-primary"
            disabled={sending || disabled || !draft.trim()}
          >
            {sending ? "Sending…" : "Send"}
          </button>
        </div>
      </form>
    </div>
  );
}
