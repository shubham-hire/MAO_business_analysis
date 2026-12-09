import { useCallback, useEffect, useState } from "react";
import { Icon } from "../../components/Icon";
import { StatusBadge } from "../../components/runs/StatusBadge";
import { runDetailApi } from "./api";
import type { RunDetailApi } from "./api";
import type { RunDetail as RunDetailModel, RunEvent } from "./models";
import { SectionEmpty, SectionError, SectionLoading } from "./RunSectionState";

type HistoryPageProps = {
  runId: string;
  onBack: () => void;
  onMarket: () => void;
  onCompetitors: () => void;
  api?: RunDetailApi;
};

type EventFilter = "all" | "status" | "stage";

export function HistoryPage({ runId, onBack, onMarket, onCompetitors, api = runDetailApi }: HistoryPageProps) {
  const [detail, setDetail] = useState<RunDetailModel>();
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [error, setError] = useState("");
  const [eventsError, setEventsError] = useState("");
  const [filter, setFilter] = useState<EventFilter>("all");

  const loadDetail = useCallback(async () => {
    try {
      const next = await api.getRun(runId);
      setDetail(next);
      setError("");
    } catch {
      setError("We could not load this run.");
    }
  }, [api, runId]);

  const loadEvents = useCallback(async () => {
    try {
      const next = await api.getEvents(runId);
      setEvents(next);
      setEventsError("");
    } catch {
      setEventsError("We could not load the run events.");
    }
  }, [api, runId]);

  useEffect(() => {
    let active = true;
    api.getRun(runId).then((next) => {
      if (!active) return;
      setDetail(next);
      setError("");
    }).catch(() => {
      if (active) setError("We could not load this run.");
    });
    api.getEvents(runId).then((next) => {
      if (!active) return;
      setEvents(next);
      setEventsError("");
    }).catch(() => {
      if (active) setEventsError("We could not load the run events.");
    });
    return () => {
      active = false;
    };
  }, [api, runId]);

  if (error && !detail) return <main className="run-section-page"><SectionError message={error} onRetry={() => { void loadDetail(); void loadEvents(); }} /></main>;
  if (!detail) return <main className="run-section-page"><SectionLoading label="Loading run history…" /></main>;

  const statusCount = events.filter((event) => event.type === "run.status_changed").length;
  const stageCount = events.filter((event) => event.type.startsWith("stage.")).length;
  const latest = events.reduce<string>(
    (current, event) => (!current || new Date(event.timestamp) > new Date(current) ? event.timestamp : current),
    "",
  );
  const visibleEvents = filter === "status"
    ? events.filter((event) => event.type === "run.status_changed")
    : filter === "stage"
      ? events.filter((event) => event.type.startsWith("stage."))
      : events;
  const orderedEvents = [...visibleEvents].reverse();

  return (
    <main className="run-section-page run-history-page">
      <button className="back-link" type="button" onClick={onBack}><Icon name="arrowLeft" /> Back to run</button>

      <header className="run-section-header">
        <div>
          <div className="section-marker section-marker-dark">006 / Run history</div>
          <h1>{detail.productName}</h1>
          <p>State changes, stage activity and the evidence trail behind this run.</p>
        </div>
        <div className="run-section-status">
          <StatusBadge status={detail.status} />
          <span>{detail.region}</span>
        </div>
      </header>

      <div className="run-section-metrics" aria-label="History summary">
        <Metric label="Events" value={events.length.toString().padStart(2, "0")} />
        <Metric label="Status changes" value={statusCount.toString().padStart(2, "0")} />
        <Metric label="Stage events" value={stageCount.toString().padStart(2, "0")} />
        <Metric label="Latest activity" value={formatDate(latest || detail.updatedAt)} />
      </div>

      {eventsError ? (
        <div className="feedback-panel feedback-error run-section-error" role="alert">
          <span className="feedback-icon" aria-hidden="true">!</span>
          <div>
            <h3>Could not load events</h3>
            <p>{eventsError}</p>
            <button className="button button-dark" type="button" onClick={() => void loadEvents()}>Try again</button>
          </div>
        </div>
      ) : orderedEvents.length === 0 ? (
        <SectionEmpty title="No run events yet">
          State changes and stage updates will appear here as the run moves through its pipeline.
        </SectionEmpty>
      ) : (
        <>
          <div className="history-toolbar">
            <div className="history-filters" role="group" aria-label="Filter events">
              {(["all", "status", "stage"] as const).map((value) => (
                <button
                  key={value}
                  className={`history-filter ${filter === value ? "history-filter-active" : ""}`}
                  type="button"
                  aria-pressed={filter === value}
                  onClick={() => setFilter(value)}
                >
                  {value === "all" ? "All events" : value === "status" ? "Status changes" : "Stage events"}
                </button>
              ))}
            </div>
            <div className="history-links">
              <button className="text-button" type="button" onClick={onMarket}>Market definition</button>
              <button className="text-button" type="button" onClick={onCompetitors}>Competitor research</button>
            </div>
          </div>

          <ol className="event-list">
            {orderedEvents.map((event) => (
              <li className="event-item" key={event.id}>
                <div className={`event-marker event-marker-${eventClass(event.type)}`} aria-hidden="true"><span className="event-dot" /></div>
                <div className="event-body">
                  <div className="event-topline">
                    <span className={`event-type event-type-${eventClass(event.type)}`}>{eventLabel(event.type)}</span>
                    <time dateTime={event.timestamp}>{formatDateTime(event.timestamp)}</time>
                  </div>
                  <p className="event-message">{event.message}</p>
                  <div className="event-meta">
                    {event.stage ? <span>Stage: {formatStage(event.stage)}</span> : null}
                    {event.iteration ? <span>Round {event.iteration}</span> : null}
                    {event.queryCount !== null && event.queryCount !== undefined ? <span>{event.queryCount} queries</span> : null}
                    {event.modelCallCount !== null && event.modelCallCount !== undefined ? <span>{event.modelCallCount} model calls</span> : null}
                    {event.sourceCount !== null && event.sourceCount !== undefined ? <span>{event.sourceCount} sources</span> : null}
                    {event.actor ? <span>Actor: {event.actor}</span> : null}
                  </div>
                  {event.coverage && (event.coverage.coveredDimensions.length > 0 || event.coverage.missingDimensions.length > 0) ? (
                    <div className="event-coverage">
                      <span>Coverage: {event.coverage.summary}</span>
                      {event.coverage.missingDimensions.length > 0 ? (
                        <span>Missing: {event.coverage.missingDimensions.map(formatDimension).join(", ")}</span>
                      ) : null}
                    </div>
                  ) : null}
                  {event.budgetExhausted ? <div className="run-warning"><Icon name="alertTriangle" /><p>Budget exhausted for this stage.</p></div> : null}
                </div>
              </li>
            ))}
          </ol>
        </>
      )}

      <div className="run-section-actions">
        <button className="button button-dark" type="button" onClick={onMarket}>Market definition <Icon name="arrowUpRight" /></button>
        <button className="button button-light" type="button" onClick={onCompetitors}>Competitor research</button>
      </div>
    </main>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="run-section-metric">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function eventLabel(type: string) {
  if (type === "run.status_changed") return "Status change";
  if (type === "stage.started") return "Stage started";
  if (type === "stage.completed") return "Stage completed";
  if (type === "stage.partial") return "Stage partial";
  if (type === "stage.failed") return "Stage failed";
  if (type === "stage.skipped") return "Stage skipped";
  return type.replaceAll(".", " ");
}

function eventClass(type: string) {
  if (type === "run.status_changed") return "status";
  if (type.startsWith("stage.")) return "stage";
  return "other";
}

function formatStage(value: string) {
  return value.replaceAll("_", " ");
}

function formatDimension(value: string) {
  return value.replaceAll("_", " ");
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat("en", { day: "numeric", month: "short", year: "numeric" }).format(new Date(value));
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