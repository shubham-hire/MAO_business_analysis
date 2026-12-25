# Application Architecture

**Product:** AI-Powered Multi-Agent System for Cross-Market Competitor Intelligence  
**Status:** Implementation baseline  
**Related documents:** [`PRD.md`](./PRD.md), [`DESIGN.md`](./DESIGN.md)

## 1. Decision summary

The system will use a **deterministic Python orchestrator** to control a set of specialized research agents. The orchestrator is ordinary application code, not an AI model.

Language models are used only inside bounded agent tasks such as extraction, classification, evidence support judgment and assessment drafting. The model provider is accessed through an adapter so the project can use one hosted model during development and optionally switch to a local open-weight model later.

```text
Responsive web client
        |
        v
FastAPI API server
        |
        v
Deterministic research orchestrator
        |
        +--> Market statistics task      -+
        +--> Competitor research task     +--> run concurrently
        +--> Customer voice task         -+
        +--> Claim extraction task
        +--> Evidence verification task
        +--> Assessment task
        |
        v
PostgreSQL/Supabase run snapshots and report artifacts
```

## 2. Why the orchestrator is not an AI model

The product's main differentiator is traceability and repeatability. The workflow must therefore be controlled by code with explicit rules.

The orchestrator decides:

- Which stage runs next.
- Which stages can run in parallel.
- When a human confirmation is required.
- How many retries are allowed.
- Which time and cost budgets apply.
- When a result is partial or failed.
- Which artifacts are stored.
- Whether a report is eligible for publication.

These decisions must not be delegated to a language model. If an AI model controlled the workflow, the system could skip verification, exceed a budget, change its process between runs or include unsupported claims.

The model performs bounded work inside a stage. It does not control the system's state machine.

## 3. Responsibilities by layer

### Web client

The web client is responsible for:

- Authentication screens.
- Intake and market-definition editing.
- Live run progress.
- Report and evidence views.
- Run comparison.
- PDF export initiation.
- Admin views for authorized users.

The web client never calls search or language-model providers directly. Secrets and cost controls stay on the server.

### API server

The API server is responsible for:

- Authentication and ownership checks.
- Request validation.
- Run creation and retrieval.
- Market-definition confirmation.
- Starting and retrying orchestration stages.
- Streaming run events.
- Returning report and evidence data.
- Enforcing user and administrator permissions.

### Orchestrator

The orchestrator is responsible for the controlled pipeline. It should be a testable application service with no UI concerns and no provider-specific prompt logic.

### Agent tasks

An agent task is a focused module with:

- A typed input schema.
- A typed output schema.
- A narrow responsibility.
- A configured budget.
- A timeout.
- Structured errors.
- No authority to advance the global pipeline.

### Verification and policy components

Deterministic components handle rules that should not depend on model interpretation:

- Exact and fuzzy excerpt matching.
- Required numeric fields.
- Stale-data age checks.
- Conflict grouping.
- Duplicate source detection.
- Claim and evidence constraints.
- Report eligibility.

## 4. Controlled research workflow

```text
CREATE RUN
    |
    v
VALIDATE INTAKE
    |
    v
PROPOSE MARKET DEFINITION
    |
    v
WAIT FOR USER CONFIRMATION
    |
    v
FAN OUT RESEARCH TASKS
    |-----------------------------|
    v                             v
MARKET STATISTICS          COMPETITOR PRODUCTS
    |                             |
    |                         CUSTOMER VOICE
    |-----------------------------|
                  |
                  v
          NORMALIZE AND DEDUPLICATE
                  |
                  v
            EXTRACT STRUCTURED CLAIMS
                  |
                  v
             VERIFY CLAIM EVIDENCE
                  |
                  v
              BUILD ASSESSMENT
                  |
                  v
             GENERATE REPORT
                  |
                  v
             STORE IMMUTABLE SNAPSHOT
```

The customer voice task is optional and may be skipped when the feature is disabled or no permitted source is available. A skipped optional task must be visible in the run output.

## 5. Run and stage state machines

### Run states

```text
DRAFT
AWAITING_MARKET_CONFIRMATION
QUEUED
RUNNING
PARTIAL
COMPLETED
FAILED
CANCELLED
```

Allowed high-level transitions:

```text
DRAFT -> AWAITING_MARKET_CONFIRMATION
AWAITING_MARKET_CONFIRMATION -> QUEUED
QUEUED -> RUNNING
RUNNING -> PARTIAL
RUNNING -> COMPLETED
RUNNING -> FAILED
RUNNING -> CANCELLED
PARTIAL -> QUEUED       (retry or rerun)
FAILED -> QUEUED        (retry when allowed)
```

### Stage states

```text
PENDING
RUNNING
COMPLETED
PARTIAL
FAILED
RETRYING
SKIPPED
```

Every state transition should record:

- Run ID.
- Stage name.
- Previous state.
- New state.
- Timestamp.
- User or system actor.
- Error code, when applicable.
- Source or artifact counts, when available.

## 6. Specialized agent tasks

### 6.1 Market definition task

**Input:** product description, target customer, region, price range and known competitors.

**Output:** proposed category, market boundaries, exclusions, competitors, reasons and assumptions.

This task proposes a definition only. It cannot start research or bypass the user-confirmation gate.

### 6.2 Market statistics task

**Responsibilities:**

- Discover public statistics sources.
- Extract numeric figures.
- Capture value, unit, currency, year and period.
- Capture region and market definition.
- Store source metadata and an exact excerpt.
- Mark unavailable figures as insufficient evidence.

The task must preserve conflicting source-backed values instead of silently averaging them.

### 6.3 Competitor research task

**Responsibilities:**

- Verify competitor identity.
- Collect features, pricing and positioning.
- Collect recent launches where available.
- Capture source-backed excerpts.
- Mark unavailable fields.

Competitors are classified as verified, partially verified or unverified. Unverified suggestions must not be displayed as confirmed competitors.

### 6.4 Customer voice task

This is optional for the MVP. When enabled, it must return:

- Source or platform.
- Collection period.
- Sample size.
- Themes and pain points.
- Representative excerpts.
- Minimum-sample validation result.

The task must refuse to summarize a sample below the configured minimum.

### 6.5 Claim extraction task

The claim extraction task converts collected source material into structured claims.

Claim types:

- `source_reported_fact`
- `calculation`
- `inference`
- `hypothesis`

Every claim requires:

- Stable claim key.
- Claim text.
- Subject.
- Attribute.
- Period or year.
- Type.
- Source reference.
- Evidence excerpt.
- Independence group.

Recommended claim-key format:

```text
<subject>:<attribute>:<period>:<region>
```

The key must be stable enough to compare claims across two runs.

### 6.6 Evidence verification task

Verification is a two-layer process:

```text
Stored source text
        |
        v
Exact or fuzzy excerpt match
        |
        v
Source metadata and claim-field checks
        |
        v
Bounded model support judgment
        |
        v
Verification status and evidence grade
```

Statuses:

- `verified`
- `unsupported`
- `unchecked`

Evidence grades:

- `A`: primary source with a verified excerpt — government, statistical agency, intergovernmental body or academic institution domains (any `gov.*`, `edu.*`, `ac.*`, `int`, `mil` segment, or an allowlist such as `worldbank.org`, `oecd.org`, `imf.org`).
- `B`: strong published source with a verified excerpt — established research firms and major publishers (for example `statista.com`, `grandviewresearch.com`, `reuters.com`, `gartner.com`), including their subdomains.
- `C`: weaker or indirect source — any other domain whose stored text verifies the excerpt.
- `D`: unverified or inferred.

Grades are assigned deterministically from the source URL's domain tier in `verify_claims`; the model judgment is not involved and never overrides a missing excerpt or missing required numeric metadata. The tier lists live in `backend/app/orchestration/stages.py`.

### 6.7 Assessment task

The assessment task receives verified claims, evidence grades, conflicts, stale flags and data gaps. It returns:

- One rating per feasibility dimension.
- Plain-language explanation.
- Supporting claim IDs.
- Contradicting claim IDs, when applicable.
- Data gaps.
- Recommendation.
- Confidence or evidence note.

It must reject an assessment item or recommendation that has no verified claim ID.

The seven feasibility dimensions are:

1. `market_size_and_growth` — verified market size, value or growth claims.
2. `competitive_intensity` — verified competitor, market-share or rivalry claims.
3. `pricing_viability` — verified pricing, cost or margin claims.
4. `customer_demand` — verified demand, adoption or preference claims.
5. `differentiation_opportunity` — verified gap, positioning or differentiation claims.
6. `market_access` — verified channel, availability or regulatory claims.
7. `evidence_confidence` — the verified share of all extracted claims.

Ratings are `favourable | mixed | unfavourable | insufficient_evidence` and are produced by the deterministic rules in `backend/app/orchestration/assessment.py` (keyword claim mapping, evidence-relation roll-up, and the documented overall averaging rule that caps the overall rating at `mixed` when fewer than three dimensions are scored). The stage never uses a language model.

## 7. Agent contract

Each task should follow a common contract:

```python
class AgentTask(Protocol):
    name: str

    async def run(
        self,
        context: RunContext,
        budget: AgentBudget,
    ) -> AgentResult:
        ...
```

The implementation should use Pydantic models for all task inputs and outputs. A task result should contain:

```python
class AgentResult(BaseModel):
    status: Literal["completed", "partial", "failed"]
    artifacts: list[ArtifactRef]
    warnings: list[RunWarning]
    usage: UsageSummary
    error: AgentError | None = None
```

The orchestrator handles the result. An agent cannot mutate another agent's state or advance the run directly.

## 8. Model provider abstraction

The application should use one provider interface so the orchestrator and agents are independent of the selected model.

```python
class LLMProvider(Protocol):
    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_content: str,
        output_model: type[BaseModel],
        budget: ModelBudget,
    ) -> BaseModel:
        ...
```

Possible implementations:

```text
HostedProvider
LocalOllamaProvider
OpenAICompatibleProvider
```

Agents should receive an `LLMProvider` through dependency injection. They should not import a specific vendor SDK directly.

### Recommended initial strategy

Start with one hosted, low-cost provider behind the adapter to validate the complete workflow. Use the same provider for the specialized roles, with separate prompts and output schemas.

Later, add a local open-weight provider through Ollama if local development, cost control or offline demonstrations justify it.

The first release does not need multiple different models. Multiple specialized agent tasks using one model provider is sufficient for a multi-agent architecture.

## 9. Model boundaries

### Model may perform

- Market-definition proposal.
- Structured source extraction.
- Competitor feature extraction.
- Customer-feedback theme classification.
- Claim extraction.
- Bounded evidence support judgment.
- Plain-language assessment drafting from verified claims.

### Model may not control

- Pipeline order.
- Stage transitions.
- User confirmation requirements.
- Retry count.
- Timeouts.
- Cost limits.
- Currency/unit/date normalization rules.
- Stale-data rules.
- Conflict-preservation rules.
- Authentication or permissions.
- Final claim eligibility.

## 10. Budgets and retries

The orchestrator enforces budgets at run and task level.

### Run budget

- Maximum runtime.
- Maximum search requests.
- Maximum model calls.
- Maximum model tokens.
- Maximum estimated cost.
- Maximum concurrent tasks.

### Task budget

- Request timeout.
- Retry limit.
- Backoff policy.
- Maximum sources.
- Maximum excerpt length.
- Maximum output records.

An agent must receive a budget object and must return usage information. The orchestrator records actual usage even when a task fails.

Retries should be bounded and should not duplicate stored claims or sources. A retry gets a new attempt identifier while the run retains the history of previous attempts.

## 11. Failure and partial-result policy

One agent failure must not destroy successful results from other agents.

Example:

```text
Market statistics       completed
Competitor research     completed
Customer voice          failed: source unavailable
Claim extraction        completed for available artifacts
Verification            completed
Assessment              partial
Report                  available with warning
```

When a stage fails, the system must:

1. Preserve successful artifacts.
2. Record the failing stage and source.
3. Explain how completeness is affected.
4. Offer a retry when the failure is retryable.
5. Mark the run as partial when the report is usable but incomplete.

The frontend should never show a partial report as an unqualified completed report.

## 12. Source and run snapshots

The system stores an immutable snapshot for every run:

```text
Run
 ├── Intake snapshot
 ├── Confirmed market definition
 ├── Source snapshots
 ├── Normalized records
 ├── Claims
 ├── Evidence records
 ├── Verification results
 ├── Assessment
 └── Report artifact
```

Source snapshots should include:

- URL.
- Publisher.
- Publication date.
- Retrieval date.
- Content hash.
- Stored text or permitted excerpt.

Run snapshots are required for reproducibility and run comparison. A rerun creates a new snapshot rather than overwriting an old result.

## 13. Orchestrator events

The API should publish structured events for the frontend through the run events endpoint.

Example event types:

```text
run.created
market_definition.proposed
market_definition.confirmed
stage.queued
stage.started
stage.progressed
stage.completed
stage.partial
stage.failed
source.failed
claim.verified
assessment.ready
report.ready
run.completed
run.partial
run.failed
```

Event payloads should include:

- Event ID.
- Run ID.
- Stage name, when applicable.
- Timestamp.
- Human-readable message.
- Machine-readable status.
- Counts or warning details.

The frontend must be able to reconnect and fetch the current run state so that a temporary WebSocket failure does not lose progress.

## 14. Frontend implications

The interface should expose orchestration without exposing private prompts or hidden reasoning.

### Dashboard

Show:

- Run status.
- Last update time.
- Completed stages.
- Partial-result warning.
- Report availability.

### Progress page

Render the stage state machine:

```text
01 Market statistics       Complete
02 Competitor research     Complete
03 Customer feedback       Partial
04 Claim extraction        Complete
05 Evidence verification   Running
06 Assessment              Pending
07 Report generation       Pending
```

### Report

Show:

- Which dimensions have sufficient verified evidence.
- Which dimensions have limited evidence.
- Which sources failed.
- Which figures are stale or conflicting.

The product should provide traceable outcomes, not transcripts of model reasoning.

## 15. Proposed backend structure

```text
backend/
  api/
    auth.py
    runs.py
    reports.py
    claims.py
    admin.py

  orchestration/
    orchestrator.py
    state_machine.py
    events.py
    budgets.py
    retry_policy.py

  agents/
    market_definition.py
    market_statistics.py
    competitors.py
    customer_voice.py
    claim_extraction.py
    assessment.py

  verification/
    excerpt_matcher.py
    claim_judge.py
    evidence_grader.py

  pipeline/
    normalize.py
    deduplicate.py
    conflict_detection.py
    snapshot.py

  providers/
    base.py
    hosted.py
    ollama.py

  schemas/
    runs.py
    sources.py
    claims.py
    evidence.py
    assessments.py
```

The initial implementation can use Python `asyncio` and FastAPI background execution. A persistent task queue can be introduced when measured concurrency requires it; it should not be added only for architectural appearance.

## 16. MVP implementation boundary

The first end-to-end implementation should include:

1. Deterministic run state machine.
2. Market-definition task.
3. Market statistics task.
4. Competitor research task.
5. Claim extraction task.
6. Deterministic excerpt matching.
7. Bounded model evidence judgment.
8. Assessment task using verified claims only.
9. Report and progress events.
10. Immutable run snapshot.

Customer Voice should be added after the evidence pipeline works because it introduces additional source, sampling and permission constraints.

## 17. Architecture acceptance criteria

The architecture is ready for implementation when:

- The orchestrator can run the stages in a fixed, testable order.
- Market definition confirmation is a required gate.
- Independent collection tasks can run in parallel.
- Every task has typed input and output models.
- Model calls go through a provider adapter.
- Provider credentials are never sent to the browser.
- The orchestrator enforces time, request and cost limits.
- Retries are bounded and recorded.
- A source failure produces a visible partial-result state.
- Claims retain stable keys across runs.
- Every claim has evidence or is rejected/flagged.
- Numeric claims require unit, year and region.
- Assessment items require verified claim IDs.
- Completed runs retain immutable source and result snapshots.
- The frontend can reconstruct current progress after reconnecting.
- A hosted provider can be replaced by a local provider without changing agent interfaces.

## 18. Milestone 1 workspace foundation (implemented)

The conversational workspace layer is additive to the run pipeline above.

```text
React /workspace UI
  sidebar (projects)  |  main (product profile)  |  assistant (conversations)
          |                     |                           |
          +---------------------+---------------------------+
                                |
                       FastAPI /projects/*
                    bearer auth + org scoping
                                |
                WorkspaceService (intent routing,
                context assembly, auto-title, summary)
                    |                       |
        ChatCompletionProvider      WorkspaceRepository
        (NVIDIA or offline)      (memory or SQLAlchemy Core:
                                  organizations, organization_members,
                                  projects, product_profiles,
                                  conversations, messages)
```

- **Tenant isolation:** every workspace query joins `organization_members` on the
  authenticated user; missing or foreign resources return `404`.
- **Context window:** recent 8 messages / 4000 chars plus a bounded rolling
  summary (1200 chars) and explicit project memory; full history is never sent
  to a model.
- **Intent routing:** deterministic rules are the floor; optional validated LLM
  structured classification can refine them. Only information queries and
  general conversation produce model replies (grounded in saved memory);
  unimplemented capabilities return explicit system notices.
- **Provider safety:** responses are validated, retries are bounded, timeouts
  enforced, and provider errors are never surfaced raw to users.
- **Bridge to the existing pipeline:** `/briefs` remains the evidence-first
  research flow; project-linked research memory, orchestration and dynamic
  dashboards are subsequent milestones.

## 19. Milestone 2 research orchestration (implemented)

Milestone 2 connects the conversational workspace to a validated, dependency-aware
research engine while keeping the UI simple and backend-first.

```text
Chat "research ..." / Research panel
        |
        v
ResearchService (workspace ownership + profile preflight + plan proposal)
        |
        +--> AgentRegistry (7 built-in definitions, budgets, permissions)
        +--> Planner (deterministic + strictly validated optional LLM proposal)
        +--> RunService (project-linked snapshots, task states, cancel/retry)
        +--> ResearchOrchestrator
                |-> topological batches -> concurrent built-in agents
                |-> claim extraction -> verify_claims -> assess_feasibility
                |-> generate_report -> PipelineResult -> finish_pipeline
        +--> SSE / cursor events + ResearchMemory (bounded, cited chat context)
```

- **Plan validation:** `ResearchPlan` enforces unique ids, valid dependencies and
  no cycles (Kahn's algorithm). `AgentRegistry.validate_plan` enforces allowed
  templates, prerequisite dependency edges, retry ceilings and budget caps
  (default/ceiling budgets are stricter than schema maxima). LLM plan proposals
  must pass the same validation or fall back deterministically with a warning.
- **Execution:** `task_batches` produces topological batches; tasks in a batch
  run concurrently via `asyncio.gather` with per-task budgets and
  `asyncio.wait_for` timeouts. Hard failures and transient provider errors are
  retried up to the registry limit; coverage-gap partials are preserved honestly
  rather than retried. Cancellation is checked before each batch and before
  final publication. `PipelineResult` always covers all 7 `STAGE_NAMES`, so
  `RunService.finish_pipeline` keeps its completion/partial/failed rules.
- **State and events:** `RunSnapshot` stores optional `project_id`,
  `conversation_id`, `research_request`, `research_plan` and `research_tasks`;
  `RunEvent` carries optional `task_id`/`agent_key`. Legacy JSON snapshots load
  with defaults. `RunService` guards read-modify-write with a lock and blocks
  late background completion from overwriting cancelled runs. Cancellation is
  allowed from `DRAFT`, `AWAITING_MARKET_CONFIRMATION`, `QUEUED` and `RUNNING`.
- **API:** bearer-auth, tenant/project-scoped `/projects/{project_id}/research`
  endpoints for draft creation, list/detail/report, confirm, cancel, retry,
  cursor events (`?after=`) and SSE (`Last-Event-ID`/`after`, heartbeats,
  timeout guard, deterministic `event: done`). A `require_project` dependency
  enforces 404 before body validation. Incomplete profiles return
  `422 research_profile_incomplete` with `details.missingFields`.
- **Research memory:** `build_research_memory` uses only verified claims from
  the newest terminal runs (max 3 runs / 8 claims / 2200 chars), fences quoted
  source excerpts as untrusted data, and preserves a deterministic source
  citation footer (title, publisher, retrieval date, URL) under truncation.
- **Frontend:** a simple Research tab lists drafts, shows plan/task state and
  live events, offers confirm/cancel/retry and report summary, and opens
  automatically when chat returns `researchRun`. No arbitrary model-generated UI
  code is rendered.

## 20. Milestone 3 dynamic dashboards & persistent agents (implemented)

```text
Chat (DASHBOARD_MODIFICATION, AGENT_*) / Dashboard or Agents tab
        |
        v
WorkspaceService -> workspace/actions.py
        |-> strict LLM proposals OR deterministic command rules
        |   (any invalid/ambiguous request -> no mutation + honest notice)
        |
        +--> DashboardService -> validator/builder -> DashboardRepository
        |       (one versioned document per project; frozen resolved view)
        |
        +--> AgentService -> registry policy + AgentRepository
        |       (immutable versions, exact rollback, org-scoped reuse)
        |
        +--> AgentExecutionManager -> StageExecutor (shared with M2)
                |-> TOOL_REGISTRY + permission-filtered provider proxies
                |-> bounded budget/timeout, typed artifacts + execution events
                +--> AgentExecutionRepository (history + tool audit)
```

- **Dashboard contracts:** `DashboardDocument` has ordered sections and a
  discriminated union of eight fixed widget kinds. Every run-bound widget
  references a project-linked terminal run and verified claim/evidence IDs;
  metric cards also require numeric values, units and a real source citation.
  `resolve_dashboard` freezes the validated presentation data into each
  immutable version, so rollback restores the exact prior document and view
  even if a research run is later retried. No HTML/CSS/JS or executable model
  output is accepted.
- **Partial edits and rollback:** `DashboardEditRequest` carries typed ops
  (section/widget add, remove, reorder, move, update, title, refresh) applied
  transactionally to a copy of the current document; any invalid op aborts the
  whole edit. `baseVersionNumber` guards stale writes (`409
  dashboard_version_conflict`). Rollback appends a new version copying the
  target version exactly rather than deleting history.
- **Persistent agents:** `UserAgentConfig` is a declarative configuration of
  one of the seven vetted `AgentTemplate`s. `AgentService` validates permissions
  as a subset (with template-mandatory permissions retained), budgets against
  built-in ceilings, retries against template limits, and a key reserved from
  built-ins. I/O fields are derived read-only from the built-in definition;
  agents are organization-scoped so they can be reused across that user's
  projects. Edits/rollback create immutable versions with optimistic conflict
  checks.
- **Sandbox/tools:** `TOOL_REGISTRY` declares five vetted tools with typed
  schemas; no user code, dynamic imports, shell or arbitrary network calls are
  possible. `PermittedSourceProvider` and `PermittedLLMProvider` fail closed:
  denied calls never reach external providers and are recorded in a
  `ToolAudit`. `CALL_LLM` is optional for search/analysis templates; removing
  it forces deterministic fallbacks. `focus_terms`, `objective`, and
  `memory_scope=project` genuinely affect query/prompt construction through
  `AgentContext.focus_terms` and `build_search_queries`.
- **Execution lifecycle:** `AgentExecutionManager.create_execution` preflights
  profile or linked-run inputs (`422 agent_execution_missing_inputs`), then
  FastAPI `BackgroundTasks` runs the bounded `StageExecutor` with a locked
  queued → running → terminal state machine, timeout, ordered events, typed
  artifacts and cancel/terminal guards. History is persisted per project/owner.
- **API:** bearer-auth and `require_project` before body validation on
  `/projects/{project_id}/dashboard`, `/dashboard/edits`,
  `/dashboard/rollback`, `/dashboard/versions/{n}`, `/agent-templates`,
  `/agents`, `/agents/{key}/versions`, `/agents/{key}/rollback`,
  `/agents/{key}/execute`, and `/agent-executions[/{id}[/cancel]]`.
- **Frontend:** Dashboard and Agents tabs render only fixed React components
  from validated views (plain text notes, citation links, ratings, metrics,
  evidence tables, competitor/voice/gap widgets), with version restore,
  template-backed agent creation, execute/cancel and tool-audit history. The
  fixture adapter remains preview-only and never fabricates data.

## 21. Milestone 4 hardening, workers & observability (Subgoals A–F implemented)

```text
React client  --->  FastAPI API (CORS_ORIGINS, JSON_LOGS)
                      |-> AuthService (JWT rotation, RBAC, approval status)
                      |-> RateLimitService (memory or Redis Lua sliding window)
                      |-> AuditService (append-only, key + inline secret redaction)
                      |-> Observability (/healthz, /readyz, admin /metrics, run_metrics)
                      |-> JobDispatcher (WORKER_MODE=redis) ---> Redis Streams
                      |                                              |
                      v                                              v
              PostgreSQL / SQLite                           WorkerLoop (leases,
        (shared MetaData + Alembic 0001-0003)              recovery, DLQ, drain)
```

- **Shared metadata & migrations:** `infrastructure/metadata.py` defines all 23
  baseline and hardening tables. Revisions `0001_baseline` and `0002_hardening`
  are additive-only; `0003_pgvector` creates `evidence_embeddings` only on
  PostgreSQL when `PGVECTOR_ENABLED=true`.
- **RBAC, audit & rate limiting:** roles/approval statuses are re-read from the
  user store on every authenticated request; `AUTH_PREVIOUS_SECRETS` enables
  zero-downtime key rotation. Audit records and `RedactingJSONFormatter` logs
  redact both sensitive dict keys and inline `key=value`/`Bearer` secrets.
  Sliding-window rate limits enforce per-user/IP buckets and return `429` with
  `Retry-After`.
- **Durable workers & SSE:** in Redis mode, research runs and agent executions
  enqueue into Redis Streams with idempotency keys, lease heartbeats,
  stale-lease recovery, dead-letter streams and clean in-flight shutdown
  draining. Legacy `/runs` routes still use FastAPI `BackgroundTasks` (planned
  for unification in Milestone 5).
- **Telemetry:** `run_metrics` records per-stage duration, queries and model
  calls with `cost_basis="not_measured"` unless explicit unit prices are
  configured. `/admin/usage` uses SQL `COUNT(*)`. `/readyz` checks `database`
  and (in Redis mode) `redis` without treating informational `queue_depth` as
  a failure.
