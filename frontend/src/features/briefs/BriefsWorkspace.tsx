import { useCallback, useEffect, useMemo, useState } from "react";
import { getUserInitials } from "../auth/auth";
import { runsApi, runCreationApi, runDetailApi } from "../runs/api";
import type { RunCreationApi, RunDetailApi, RunsApi } from "../runs/api";
import type { MarketDefinitionProposal, ProductIntake, RunDetail, RunEvent, RunSummary } from "../runs/models";
import { BriefRail } from "./BriefRail";
import { BriefLibrary } from "./BriefLibrary";
import { BriefCanvas } from "./BriefCanvas";
import { Icon } from "../../components/Icon";
import { emptyBriefValues, type BriefExample, type BriefMode, type BriefValues, type TabId } from "./briefsTypes";

type BuildResult = { ok: true; input: ProductIntake } | { ok: false; error: string };

type BriefsWorkspaceProps = {
  runId?: string;
  userEmail?: string;
  onLogout?: () => void;
  onOpenBriefs: () => void;
  onOpenBrief: (runId: string) => void;
  onOpenWorkspace?: () => void;
  runsApiProp?: RunsApi;
  detailApiProp?: RunDetailApi;
  creationApiProp?: RunCreationApi;
};

export function BriefsWorkspace({
  runId,
  userEmail,
  onLogout,
  onOpenBriefs,
  onOpenBrief,
  onOpenWorkspace,
  runsApiProp = runsApi,
  detailApiProp = runDetailApi,
  creationApiProp = runCreationApi,
}: BriefsWorkspaceProps) {
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [runsLoading, setRunsLoading] = useState(true);
  const [runsError, setRunsError] = useState("");
  const [search, setSearch] = useState("");
  const [detail, setDetail] = useState<RunDetail>();
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [loadedRunId, setLoadedRunId] = useState<string>();
  const [detailError, setDetailError] = useState("");
  const [activeTab, setActiveTab] = useState<TabId>("market");
  const [prompt, setPrompt] = useState("");
  const [showDetails, setShowDetails] = useState(false);
  const [values, setValues] = useState<BriefValues>(emptyBriefValues);
  const [mode, setMode] = useState<BriefMode>("quick");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [confirmError, setConfirmError] = useState("");
  const [refining, setRefining] = useState(false);
  const [refinementError, setRefinementError] = useState("");
  const [refinementText, setRefinementText] = useState("");
  const [actionBusy, setActionBusy] = useState(false);
  const [actionError, setActionError] = useState("");

  const loadRuns = useCallback(async () => {
    try {
      setRuns(await runsApiProp.listRuns());
      setRunsError("");
    } catch {
      setRunsError("We could not load your briefs.");
    } finally {
      setRunsLoading(false);
    }
  }, [runsApiProp]);

  useEffect(() => {
    // Fetching is the project's one legitimate source-to-state sync.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadRuns();
  }, [loadRuns]);

  const fetchRun = useCallback(async (id: string, reset = true) => {
    try {
      const [nextDetail, nextEvents] = await Promise.all([detailApiProp.getRun(id), detailApiProp.getEvents(id)]);
      setDetail(nextDetail);
      setEvents(nextEvents);
      setLoadedRunId(id);
      setDetailError("");
      if (reset) {
        setActiveTab("market");
        setConfirmError("");
        setRefinementError("");
        setActionError("");
      }
    } catch {
      setDetailError("We could not load this brief. It may have been removed or the API is unavailable.");
    }
  }, [detailApiProp]);

  useEffect(() => {
    if (!runId) return;
    // Fetching is the project's one legitimate source-to-state sync.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void fetchRun(runId, true);
  }, [runId, fetchRun]);

  useEffect(() => {
    if (!detail || !["queued", "running"].includes(detail.status) || !runId) return;
    const timer = window.setInterval(() => { void fetchRun(runId, false); }, 3000);
    return () => window.clearInterval(timer);
  }, [detail, runId, fetchRun]);

  const filteredRuns = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) return runs;
    return runs.filter((run) => [run.productName, run.region, run.marketDefinition].some((value) => value.toLowerCase().includes(query)));
  }, [runs, search]);

  const startExample = useCallback((example: BriefExample) => {
    setSubmitError("");
    if (example.kind === "sample") {
      const sample = runs.find((run) => run.productName === "TrailMate Go") ?? runs[0];
      if (sample) onOpenBrief(sample.id);
      else setSubmitError("The sample brief is not available yet.");
      return;
    }
    setPrompt(example.prompt);
    setValues(example.values);
    setShowDetails(true);
  }, [runs, onOpenBrief]);

  const handleBlank = useCallback(() => {
    setPrompt("");
    setValues(emptyBriefValues);
    setShowDetails(false);
    setSubmitError("");
  }, []);

  const buildInput = useCallback((): BuildResult => {
    const description = values.description.trim() || prompt.trim();
    if (description.length < 3) return { ok: false, error: "Describe the market you are testing first." };

    const minimumRaw = values.minimumPrice.trim();
    const maximumRaw = values.maximumPrice.trim();
    let minimum = 0;
    let maximum = 0;
    if (minimumRaw || maximumRaw) {
      minimum = Number(minimumRaw);
      maximum = Number(maximumRaw);
      if (!Number.isFinite(minimum) || !Number.isFinite(maximum) || minimum < 0 || maximum < 0) {
        return { ok: false, error: "Enter valid non-negative prices." };
      }
      if (minimum > maximum) return { ok: false, error: "Minimum price cannot be greater than maximum price." };
    }

    const input: ProductIntake = {
      productName: values.productName.trim().slice(0, 120) || "Untitled brief",
      productDescription: description.slice(0, 5000),
      targetCustomer: values.targetCustomer.trim().slice(0, 500) || "General consumers",
      region: values.region.trim().slice(0, 160) || "Global",
      priceRange: { minimum, maximum, currency: values.currency.trim() || "INR" },
      competitors: values.competitors.split(/[\n,]+/).map((item) => item.trim()).filter(Boolean).slice(0, 20),
      additionalContext: `Brief workspace mode: ${mode}`,
    };
    return { ok: true, input };
  }, [prompt, values, mode]);

  const handleSubmit = useCallback(async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) return;
    const built = buildInput();
    if (!built.ok) {
      setSubmitError(built.error);
      return;
    }
    setSubmitting(true);
    setSubmitError("");
    try {
      // Creating a brief only proposes the market definition. The user reviews
      // and confirms it inside the brief workspace before research is queued.
      const created = await creationApiProp.createRun(built.input);
      void loadRuns();
      onOpenBrief(created.id);
    } catch {
      setSubmitError("We could not create this brief. Your text is still here; try again.");
    } finally {
      setSubmitting(false);
    }
  }, [buildInput, creationApiProp, loadRuns, onOpenBrief, submitting]);

  const handleConfirmDefinition = useCallback(async (definition: MarketDefinitionProposal) => {
    if (!runId || confirming) return;
    setConfirming(true);
    setConfirmError("");
    try {
      await creationApiProp.confirmMarketDefinition(runId, definition);
      await fetchRun(runId, false);
      void loadRuns();
    } catch {
      setConfirmError("We could not confirm this market definition. Try again.");
    } finally {
      setConfirming(false);
    }
  }, [runId, confirming, creationApiProp, fetchRun, loadRuns]);

  const handleRefine = useCallback(async (message: string) => {
    const trimmed = message.trim();
    if (!runId || !trimmed || refining) return;
    setRefining(true);
    setRefinementError("");
    try {
      const event = await detailApiProp.addRefinement(runId, trimmed);
      setEvents((current) => [...current, event]);
      setRefinementText("");
    } catch {
      setRefinementError("We could not save this refinement. Try again.");
    } finally {
      setRefining(false);
    }
  }, [runId, refining, detailApiProp]);

  const handleRetry = useCallback(async () => {
    if (!runId || actionBusy) return;
    setActionBusy(true);
    setActionError("");
    try {
      await detailApiProp.retryRun(runId);
      await fetchRun(runId, false);
      void loadRuns();
    } catch (caught) {
      setActionError(caught instanceof Error ? caught.message : "The run could not be retried.");
    } finally {
      setActionBusy(false);
    }
  }, [runId, actionBusy, detailApiProp, fetchRun, loadRuns]);

  const handleExport = useCallback(async () => {
    if (!runId || actionBusy) return;
    setActionBusy(true);
    setActionError("");
    try {
      const blob = await detailApiProp.exportReport(runId);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `market-feasibility-report-${runId}.pdf`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setActionError(caught instanceof Error ? caught.message : "The report could not be exported.");
    } finally {
      setActionBusy(false);
    }
  }, [runId, actionBusy, detailApiProp]);

  const canvasDetail = runId && detail?.id === runId ? detail : undefined;
  const isCanvasLoading = Boolean(runId) && loadedRunId !== runId;
  const initials = getUserInitials(userEmail);

  return (
    <div className="brief-app">
      <header className="brief-topbar">
        <a className="brief-brand" href="/" aria-label="Tracer landing page">
          <span className="brief-brand-mark" aria-hidden="true">TR</span>
          <div><strong>Tracer</strong><span>Market evidence</span></div>
        </a>
        <nav className="brief-topnav" aria-label="Workspace">
          {onOpenWorkspace ? <button type="button" onClick={onOpenWorkspace}>Product workspace</button> : null}
          <button className={!runId ? "is-active" : ""} type="button" onClick={onOpenBriefs}>Briefs</button>
          <button type="button" onClick={() => { handleBlank(); onOpenBriefs(); }}>New brief</button>
        </nav>
        <button
          className="brief-account"
          type="button"
          aria-label={userEmail ? "Sign out" : "Open account menu"}
          title={userEmail ? `Sign out ${userEmail}` : undefined}
          onClick={onLogout}
        >
          <span className="brief-avatar" aria-hidden="true">{initials}</span>
          <span>{userEmail ? "Sign out" : "Account"}</span>
          <Icon name="chevronDown" />
        </button>
      </header>

      <div className="brief-layout">
        <BriefRail
          runs={filteredRuns}
          selectedRunId={runId}
          search={search}
          onSearchChange={setSearch}
          onOpenBrief={onOpenBrief}
          onOpenBriefs={onOpenBriefs}
          onOpenExample={startExample}
          loading={runsLoading}
          error={runsError}
          onRetry={() => void loadRuns()}
        />

        <main className="brief-main">
          {!runId ? (
            <BriefLibrary
              prompt={prompt}
              onPromptChange={setPrompt}
              showDetails={showDetails}
              onToggleDetails={() => setShowDetails((current) => !current)}
              values={values}
              onFieldChange={(field, fieldValue) => setValues((current) => ({ ...current, [field]: fieldValue }))}
              mode={mode}
              onModeChange={setMode}
              submitting={submitting}
              submitError={submitError}
              onSubmit={handleSubmit}
              onStartExample={startExample}
              onBlank={handleBlank}
            />
          ) : detailError && !canvasDetail ? (
            <div className="brief-centered-message">
              <div className="brief-card">
                <div className="brief-eyebrow">Could not load</div>
                <h2>This brief is unavailable.</h2>
                <p>{detailError}</p>
                <div className="brief-centered-actions">
                  <button className="brief-dark-button" type="button" onClick={() => runId && void fetchRun(runId, true)}>Try again</button>
                  <button className="brief-text-button" type="button" onClick={onOpenBriefs}>Back to briefs</button>
                </div>
              </div>
            </div>
          ) : isCanvasLoading ? (
            <div className="brief-centered-message">
              <div className="brief-card brief-centered-card">
                <span className="brief-loading-mark" aria-hidden="true">…</span>
                <h2>Opening the brief workspace…</h2>
                <p>Preparing the market definition, research stages and agent trace.</p>
              </div>
            </div>
          ) : canvasDetail ? (
            <BriefCanvas
              detail={canvasDetail}
              events={events}
              activeTab={activeTab}
              onTabChange={setActiveTab}
              onBack={onOpenBriefs}
              onOpenBriefs={onOpenBriefs}
              confirming={confirming}
              confirmError={confirmError}
              onConfirmDefinition={(definition) => void handleConfirmDefinition(definition)}
              refinementText={refinementText}
              onRefinementTextChange={setRefinementText}
              onRefine={(message) => void handleRefine(message)}
              refining={refining}
              refinementError={refinementError}
              retryable={["partial", "failed"].includes(canvasDetail.status)}
              actionBusy={actionBusy}
              actionError={actionError}
              onRetry={() => void handleRetry()}
              onExport={() => void handleExport()}
              runs={runs}
            />
          ) : null}
        </main>
      </div>
    </div>
  );
}