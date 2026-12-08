import type { FormEvent } from "react";
import type { RunDetail, RunEvent } from "../runs/models";

type BriefTraceProps = {
  detail: RunDetail;
  events: RunEvent[];
  refinements: RunEvent[];
  text: string;
  onTextChange: (value: string) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onOpenHistory: () => void;
};

const eventLabels: Record<string, string> = {
  "run.status_changed": "Status change",
  "stage.started": "Stage started",
  "stage.completed": "Stage completed",
  "stage.partial": "Stage partial",
  "stage.failed": "Stage failed",
  "stage.skipped": "Stage skipped",
  refinement: "Refinement",
};

const eventClasses: Record<string, string> = {
  "run.status_changed": "status",
  "stage.started": "start",
  "stage.completed": "complete",
  "stage.partial": "partial",
  "stage.failed": "failed",
  "stage.skipped": "skipped",
  refinement: "refinement",
};

export function BriefTrace({ detail, events, refinements, text, onTextChange, onSubmit, onOpenHistory }: BriefTraceProps) {
  const ordered = [...refinements, ...[...events].reverse()];
  const sourceCount = detail.sources.length;
  const claimCount = detail.claims.length;
  const isLive = detail.status === "queued" || detail.status === "running";

  return (
    <aside className="brief-trace" aria-label="Agent trace">
      <div className="brief-trace-head">
        <div>
          <div className="brief-eyebrow">AGENT TRACE</div>
          <h2>Tracer</h2>
        </div>
        <span className={`brief-trace-state ${isLive ? "is-live" : ""}`}>
          <span aria-hidden="true" />
          {isLive ? "Running" : "Offline slice"}
        </span>
      </div>

      <div className="brief-trace-stats">
        <span><strong>{sourceCount}</strong> sources</span>
        <span><strong>{claimCount}</strong> claims</span>
        <span><strong>{detail.evidence.length}</strong> evidence</span>
      </div>

      <div className="brief-trace-list" role="list">
        {ordered.length === 0 ? (
          <div className="brief-trace-empty">
            <span aria-hidden="true">◇</span>
            <p>Agent events will appear here as the run moves through its pipeline.</p>
          </div>
        ) : ordered.map((event) => <TraceRow key={event.id} event={event} />)}
      </div>

      <div className="brief-trace-foot">
        <button type="button" onClick={onOpenHistory}>View full history</button>
        <span>Refinements in this session are local and are not persisted to the run.</span>
      </div>

      <form className="brief-trace-composer" onSubmit={onSubmit}>
        <input
          value={text}
          onChange={(event) => onTextChange(event.target.value)}
          placeholder="Ask Tracer or refine this brief"
          aria-label="Ask Tracer or refine this brief"
        />
        <button type="submit" disabled={!text.trim()} aria-label="Send refinement">↑</button>
      </form>
      <div className="brief-trace-note">Local prototype · refinements are shown in this session only.</div>
    </aside>
  );
}

function TraceRow({ event }: { event: RunEvent }) {
  const typeClass = event.type === "refinement" ? "refinement" : eventClasses[event.type] ?? "other";
  const label = event.type === "refinement" ? "Your refinement" : eventLabels[event.type] ?? event.type.replaceAll(".", " ");
  const isLatest = event.type !== "refinement" && event.actor === "system";

  return (
    <div className={`brief-trace-item ${typeClass}`} role="listitem">
      <div className="brief-trace-marker" aria-hidden="true">{event.type === "refinement" ? "✎" : isLatest ? "●" : "○"}</div>
      <div className="brief-trace-body">
        <div className="brief-trace-topline">
          <span>{label}</span>
          <time dateTime={event.timestamp}>{formatDateTime(event.timestamp)}</time>
        </div>
        <p>{event.message}</p>
        <div className="brief-trace-meta">
          {event.stage ? <span>Stage: {formatStage(event.stage)}</span> : null}
          {event.iteration ? <span>Round {event.iteration}</span> : null}
          {event.queryCount !== null && event.queryCount !== undefined ? <span>{event.queryCount} queries</span> : null}
          {event.modelCallCount !== null && event.modelCallCount !== undefined ? <span>{event.modelCallCount} model calls</span> : null}
          {event.sourceCount !== null && event.sourceCount !== undefined ? <span>{event.sourceCount} sources</span> : null}
          {event.actor ? <span>Actor: {event.actor}</span> : null}
        </div>
        {event.coverage && (event.coverage.coveredDimensions.length > 0 || event.coverage.missingDimensions.length > 0) ? (
          <div className="brief-trace-coverage">
            <span>Coverage: {event.coverage.summary}</span>
            {event.coverage.missingDimensions.length > 0 ? <span>Missing: {event.coverage.missingDimensions.map(formatDimension).join(", ")}</span> : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}

function formatStage(value: string) {
  return value.replaceAll("_", " ");
}

function formatDimension(value: string) {
  return value.replaceAll("_", " ");
}

function formatDateTime(value: string) {
  return new Intl.DateTimeFormat("en", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}