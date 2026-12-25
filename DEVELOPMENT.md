# Development Status

**Last updated:** Milestone 4 Subgoals A–H + Milestone 5 Subgoals A, B (comparison UI) & D complete

This document tracks what is built, what is not, the decisions behind the current
implementation, and the next increments. It complements [`ARCHITECTURE.md`](./ARCHITECTURE.md),
which describes the long-term architecture, and [`MILESTONES.md`](./MILESTONES.md),
which documents all milestones (completed, in progress and planned) in detail.

## Completed: Milestone 1 — Workspace Foundation

The first milestone converts the run-only app into a conversational product-workspace
foundation while preserving the existing `/briefs` research workspace.

### Backend (`backend/app/workspace/`)

| Module | Responsibility |
| --- | --- |
| `schemas.py` | Validated, camelCase-alias Pydantic contracts: `Project`, `ProductProfile`, `PriceRange`, `Conversation`, `Message`, `ChatRequest`/`ChatResponse`, `IntentClassification`, `ConversationIntent`. |
| `repository.py` | Tenant-scoped persistence behind a `WorkspaceRepository` protocol: `MemoryWorkspaceRepository` (tests/offline dev) and `SqlWorkspaceRepository` (SQLAlchemy Core; SQLite in dev/tests, URL-compatible with PostgreSQL). Tables: `organizations`, `organization_members`, `projects`, `product_profiles`, `conversations`, `messages`. |
| `context.py` | Bounded context assembly: recent 8 messages / 4000-char window, deterministic rolling summary (max 1200 chars) built from older turns, and explicit `format_project_memory` used as the grounded system context. |
| `chat.py` | Intent classification (`classify_intent_rules` deterministic floor; optional LLM structured classification with rule fallback), honest capability notices for unavailable workflows, and grounded `generate_reply` through a `ChatCompletionProvider`. |
| `service.py` | `WorkspaceService` business logic: project CRUD, conversation CRUD, message send flow (classify → persist user message → generate reply → persist assistant message → auto-title → refresh rolling summary), tenant checks via `ProjectNotFound` / `ConversationNotFound`. |
| `routes.py` | Auth-protected REST endpoints mounted at `/projects` (all project and conversation routes are nested under a project). |

### HTTP API

All workspace routes require the existing bearer-token auth (`Authorization: Bearer <jwt>`)
and are scoped to the caller's organization/user; cross-tenant access returns `404`.

```text
GET    /projects
POST   /projects
GET    /projects/{project_id}
PATCH  /projects/{project_id}
GET    /projects/{project_id}/conversations
POST   /projects/{project_id}/conversations
GET    /projects/{project_id}/conversations/{conversation_id}
POST   /projects/{project_id}/conversations/{conversation_id}/messages
```

### LLM & chat providers

- `ChatCompletionProvider.generate_text` added to `providers/protocols.py`.
- `NvidiaLLMProvider.generate_text` implements plain-text replies with bounded
  retries, timeout handling, response validation, and `CHAT_MAX_TOKENS`
  (`CHAT_MAX_TOKENS`, default 900, max 4096). Existing structured generation is
  reused for intent classification with `max_attempts=1`.
- `build_llm_provider` is reused for both structured and chat calls. When
  `LLM_PROVIDER` is not `nvidia` or `NVIDIA_API_KEY` is missing, providers are
  `None` and the workspace falls back to explicitly labelled deterministic
  replies (`provider: "offline"`). Unavailable-agent intents return
  `provider: "system"` notices. No fake AI replies are produced.

### Frontend (`frontend/src/features/workspace/`)

- Routes: `/workspace` (project list / first project) and `/workspace/:projectId`.
- Three-pane workspace:
  - **Sidebar**: project list, New project, Updated/active state, link to Briefs, account footer.
  - **Main**: product profile overview with inline editing (`ProductProfileForm`,
    client-side validation mirroring backend rules), evidence-first research
    handoff card to Briefs, milestone status card.
  - **Assistant**: conversation switcher, lazy conversation creation on first
    send, persisted messages with provider badges, scroll anchoring, sending and
    error states, Enter-to-send / Shift+Enter newline, draft preserved on failure.
- Routing/auth: landing primary CTA opens `/workspace`; workspace routes are
  auth-guarded when `authEnabled`; post-login redirect honours deep links.
  Existing `/briefs` workspace keeps working and gains a "Product workspace" top-nav link.
- API adapter (`api.ts`): `httpWorkspaceApi` when `VITE_API_BASE_URL` is set;
  otherwise an in-memory fixture adapter that labels messages as preview data.

### Tests

**Standing policy (applies to every milestone):** after each milestone, run a
thorough unit and integration test pass — not just smoke tests. Cover schema
contracts and edge cases, provider failures/fallbacks, repository tenant
isolation and ordering, service flows, real FastAPI HTTP routes against SQLite
(including restart persistence), and frontend adapter/form/component journeys.
Run `make test`, `make typecheck`, `make lint` and `make build` before
committing. Bugs found during this pass must be fixed with a regression test
that fails without the fix.

Milestone 1 coverage:

- Backend unit tests (`backend/tests/test_workspace.py`): product-profile
  trimming contract (required text fields stay `""`, optional fields become
  `None`), out-of-contract payload rejections (price range, currency, 21
  competitors, unknown fields, length limits, confidence bounds), context
  selection/truncation/summary pairing, rule + LLM intent classification and
  fallbacks, unsupported-intent system notices without chat-provider calls,
  offline/empty/error reply grounding, auto-title once + 60-char truncation,
  partial project updates, 6-turn bounded memory window, and in-memory/SQLite
  repository membership guards and ordering. New `generate_text` provider tests
  live in `backend/tests/test_nvidia_provider.py`.
- Backend HTTP integration tests (`backend/tests/test_workspace_api.py`): real
  FastAPI app + SQLite covering 401 auth on every route, 422 validation matrix
  with no partial persistence, minimal projects with blank profile fields
  surviving restart, conversation title trimming and newest-first ordering,
  404 error-body contract for unknown/cross-project/cross-tenant IDs, and an
  injected-provider chat flow verifying bounded context passed to the model and
  restart persistence of messages/providers.
- Frontend unit tests (`profileForm.test.ts`, `api.test.ts`,
  `WorkspacePage.test.tsx`, `App.test.tsx`): form parsing/validation incl. the
  20-competitor cap and zero prices, fixture adapter CRUD/cloning/errors and
  preview labelling, fetch-mocked `httpWorkspaceApi` paths, methods, bodies,
  bearer header and error handling, UI send/Enter/Shift+Enter, conversation
  switching/lazy creation, failure recovery, deep links, briefs handoff and
  workspace sign-out.
- Frontend integration test (`integration.test.tsx`): full journey on one
  shared fixture adapter — create project, edit profile, send a message
  (preview reply), create a second conversation and switch back.

`make test` (179 backend, 59 frontend), `make typecheck`, `make lint` and
`make build` pass.

## Decisions

- **SQLAlchemy Core, no new dependencies**: the workspace store creates its
  tables from metadata with `create_all`; migrations (Alembic) are deferred
  until schema evolution needs them. `DATABASE_URL=memory` keeps the in-process
  repository for tests/offline dev, matching the existing auth/run stores.
- **Separate `ChatCompletionProvider` protocol** rather than widening the
  structured-only `LLMProvider` contract; `NvidiaLLMProvider` satisfies both.
- **Intent routing**: deterministic keyword rules are the floor; an optional
  LLM classifier result overrides only when validated. `INFORMATION_QUERY` and
  `GENERAL_CONVERSATION` get model replies grounded in saved project memory;
  all other intents return explicit "not available yet" system notices.
- **Memory**: project profile plus rolling summary and bounded recent window
  are sent as context; full history is never sent. Research memory explicitly
  reports that no research runs are linked yet.
- **No new frontend UI libraries**: the workspace follows the existing plain CSS
  dark-theme design tokens in `briefs.css` using a dedicated `workspace.css`.
- **Existing `/briefs` flow preserved**; `/runs` continues to canonicalize to
  `/briefs`.
- **Profile validation parity**: required profile text fields trim to `""`
  (staying non-optional for response/SQLite contracts) while optional fields
  trim to `None`; competitors dedupe case-insensitively and are capped at 20 in
  both the backend schema and the frontend form.

## In progress: Milestone 2 — Research Orchestration

Per user direction, the UI stays simple while backend depth comes first. Each
subgoal has its own unit/integration test pass and documentation update.

### Subgoal A — Validated schemas, registry and planner (complete)

- `backend/app/research/schemas.py`: strict `ApiModel` contracts (camelCase JSON
  aliases, `extra="forbid"`): `TaskBudget`, `AgentDefinition`, `ResearchTaskSpec`,
  `ResearchPlan`, `ResearchPlanDraft`, `ResearchTaskState`, `ResearchRequest`,
  `ResearchDraftCreate`, `ResearchRunSummary`, `ResearchRunDetail`, plus status,
  template and permission enums. `ResearchPlan` validates unique task ids, valid
  dependencies and rejects dependency cycles (Kahn's algorithm).
- `backend/app/research/registry.py`: seven built-in `AgentDefinition` entries
  with allowed templates, capabilities, permissions, input/output fields,
  default and ceiling budgets and retry limits; `AgentRegistry.validate_task`,
  `validate_plan`, `effective_budget` and `agent_budget` enforce these caps for
  every plan before execution. Built-in ceilings are stricter than the schema's
  absolute maxima (3 iterations / 12 queries / 8 model calls / 30 sources /
  240 s), and prerequisite templates must appear as real `depends_on` edges.
- `backend/app/research/planner.py`: `deterministic_plan` produces the fixed
  seven-task dependency graph (market, competitor and customer voice in
  parallel → claim extraction → evidence verification → assessment → report),
  `task_batches` returns topological execution batches, and `propose_plan`
  accepts an LLM `ResearchPlanDraft` only after strict schema, graph and
  registry validation — any failure falls back deterministically with a warning.
- Tests: `backend/tests/test_research_planning.py` (8 unit tests covering
  camelCase/extra-forbid, budget/allowlist validation, cycles/duplicates/unknown
  dependencies, registry caps/retries/prerequisites, batches and LLM fallback).
  Full backend suite: 187 passed.

### Subgoal B — Run state, persistence and lifecycle guards (complete)

- `RunSnapshot` gained backward-compatible optional `project_id`,
  `conversation_id`, `research_request`, `research_plan` and `research_tasks`;
  `RunEvent` gained optional `task_id` and `agent_key`. `ResearchRunSummary` /
  `ResearchRunDetail` extend the existing run contracts so `/runs` stays backward
  compatible.
- `run_state.py` permits cancellation from `DRAFT`,
  `AWAITING_MARKET_CONFIRMATION`, `QUEUED` and `RUNNING`.
- `sqlite_repository.py` `dump_run`/`load_run` round-trip the new fields and
  load legacy JSON snapshots with `.get` defaults.
- `RunService`: `create_planned_run`, project-scoped `list_runs`/`_get`,
  `cancel_run`, `update_task_state`, `record_research_event`, task-state reset on
  `retry_run`, a mutation lock preventing interleaved read-modify-write, and
  terminal guards so late background completion cannot overwrite a cancelled run.
- Tests: `backend/tests/test_research_state.py` (11 unit/integration tests:
  transition matrix, event camelCase/extra-forbid, SQLite round-trip plus legacy
  load, project-scoped listing, ordered task events, cancellation/terminal guard,
  retry reset). Full backend suite: 198 passed.

### Subgoal C — Orchestrator, research service, routes and SSE (complete)

- `backend/app/research/orchestrator.py`: executes `ResearchPlan` in
  topological batches; tasks in a batch run concurrently via `asyncio.gather`
  using the existing registered agents (`MarketResearchAgent`,
  `CompetitorResearchAgent`, `CustomerVoiceAgent`, `ClaimExtractionAgent`) and
  deterministic `verify_claims`, `assess_feasibility`, `generate_report`. Each
  task uses registry-validated budgets and `asyncio.wait_for` timeouts, retries
  hard failures/transient provider errors, preserves honest coverage-gap
  partials, checks cancellation before each batch, and publishes a
  `PipelineResult` covering all 7 `STAGE_NAMES` through
  `RunService.finish_pipeline`. Every task transition emits an ordered event
  with `taskId`/`agentKey`.
- `backend/app/research/service.py`: `ResearchService` validates project
  ownership and profile preflight (`ResearchProfileIncomplete` → 422
  `research_profile_incomplete` with `missingFields`), converts
  `ProductProfile` → `ProductIntake`, proposes a validated plan, and exposes
  create-draft / list / detail / report / confirm / cancel / retry / events /
  execute.
- `backend/app/research/routes.py`: bearer-auth, tenant/project-scoped routes
  with a `require_project` dependency that enforces 404 before body validation;
  `GET .../events/stream` provides SSE with `?after=` / `Last-Event-ID` cursor,
  heartbeats, timeout guard and deterministic `event: done` closure.
- `backend/app/main.py`: wires `ResearchService` into `create_app`, attaches it
  to `WorkspaceService`, registers the exception handler and mounts the router.
- Tests: `backend/tests/test_research_api.py` (5 unit/integration tests:
  orchestrator plan execution, ordered events/cursor, transient retry, preflight,
  cancellation stop, full HTTP lifecycle, SSE closure, tenant isolation,
  SQLite restart). Full backend suite: 203 passed.

### Subgoal D — Chat research requests and bounded research memory (complete)

- `backend/app/research/memory.py`: `build_research_memory` reads the project's
  newest terminal research runs (max 3), includes verified claims first with
  claim type, verification status, evidence grade, fenced untrusted excerpts,
  deterministic source citations (title, publisher, retrieval date, URL), report
  summary/recommendation/data gaps and warnings, bounded to 2200 chars with a
  citation footer that survives truncation. Empty case keeps the honest
  "No research runs are linked to this project yet." line.
- `workspace/context.py`, `workspace/chat.py`: `ConversationContext` and
  `format_project_memory` accept optional research memory; chat system prompt
  treats quoted source excerpts as untrusted data and restricts citations to the
  deterministic footer. Rule intent priority refined so recall questions like
  "What do you know from the research?" are not misclassified as new research.
- `WorkspaceService.send_message`: attaches `ResearchService.research_memory`
  to the bounded context; `NEW_RESEARCH_REQUEST` creates a project/conversation
  linked draft run, returns `ChatResponse.research_run` and a system message
  describing the awaiting-confirmation gate, or a system notice listing missing
  profile fields via `ResearchProfileIncomplete` (no run created).
- `ChatResponse` gained optional `research_run: ResearchRunSummary | None`.
- Tests: `backend/tests/test_research_memory.py` (5 unit/integration tests:
  empty/honest memory, verified-claim-only bounded formatting and footer
  survival under truncation, missing-profile chat guard, chat draft creation,
  grounded offline + LLM replies, full HTTP chat→research→follow-up). Updated
  `test_workspace.py` intent matrix and `test_workspace_api.py` research chat
  expectations. Full backend suite: 209 passed.

### Subgoal E — Minimal frontend Research panel and adapter (complete)

- `frontend/src/features/workspace/api.ts`: `WorkspaceApi` research contracts,
  `httpWorkspaceApi` methods for draft/list/detail/report/confirm/cancel/retry,
  cursor event pages and SSE `ReadableStream` frame parsing with polling
  fallback. `createFixtureWorkspaceApi` stays honest: no fabricated runs, and
  research mutations throw an explicit preview-only error.
- `frontend/src/features/workspace/ResearchPanel.tsx`: simple plain-CSS panel
  with draft objective input, run list, status badges, plan/task states,
  confirmation gate, confirm/cancel/retry actions, warnings, report summary and
  live event log. `WorkspacePage.tsx` adds Overview/Research tabs, streams
  updates, and switches to the Research tab when chat returns `researchRun`.
- `ProjectOverview.tsx` copy updated to describe the live Research tab and next
  milestone.
- Tests: `api.test.ts` (research endpoints, SSE frames, polling fallback,
  fixture honesty), `ResearchPanel.test.tsx` (4 tests) and
  `ResearchWorkspace.test.tsx` (2 integration tests), plus updated
  `WorkspacePage.test.tsx` mocks. Frontend suite: 68 passed; `typecheck`,
  `lint`, `build` clean.

## Completed: Milestone 2 — Research Orchestration & Project-Linked Memory

Milestone 2 is complete with unit and integration tests at every subgoal:
`test_research_planning.py` (8), `test_research_state.py` (11),
`test_research_api.py` (5), `test_research_memory.py` (5), plus updated M1
tests. Final check: **209 backend tests, 68 frontend tests**; `make test`,
`make typecheck`, `make lint`, `make build` pass. See
[`MILESTONES.md`](./MILESTONES.md) for the complete milestone record and
[`ARCHITECTURE.md`](./ARCHITECTURE.md) §19 for the M2 architecture.

## Milestone 3 — Dynamic Dashboards & Persistent Agent Builder

Confirmed scope: **one dashboard per project** with immutable versions; persistent
agents are declarative, versioned configurations of the seven vetted templates
with fail-closed permission proxies and no user-authored executable code.

### Subgoal A — Dashboard contracts, builder and validation (complete)

- `backend/app/dashboards/schemas.py`: strict camelCase Pydantic contracts for
  `DashboardDocument`, ordered sections, a discriminated union of eight fixed
  widget kinds (`rating_overview`, `metric_card`, `claim_list`,
  `evidence_table`, `competitor_table`, `voice_themes`, `gap_list`, `note`),
  partial edit ops, and frozen `DashboardView` presentation data. Unknown
  fields, duplicate IDs, over-limit documents and payload/kind mismatches are
  rejected.
- `builder.py`: deterministic baseline generated from a terminal research run;
  only verified numeric claims with real citations can become metric cards, and
  an honest system note is shown when no verified claims exist.
- `validator.py`: enforces project/owner run ownership, terminal run status,
  verified claims and source citations; freezes resolved data per version so
  later run retries cannot rewrite historical dashboards.
- Tests: `test_dashboard_contracts.py` (6).

### Subgoal B — Dashboard persistence, partial edits, rollback and API (complete)

- `repository.py`: memory + SQLAlchemy `dashboards` / `dashboard_versions`
  tables with backward-compatible additive `create_all`.
- `service.py`: create baseline, transactional typed partial edits
  (add/remove/reorder sections, add/remove/move/update/refresh widgets,
  rename), optimistic `baseVersionNumber` conflict checks, exact rollback as a
  new version, mutation lock and project/tenant scoping.
- `routes.py` + `main.py`: `/projects/{project_id}/dashboard` CRUD/action routes
  with `require_project` before body validation and structured error codes.
- Tests: `test_dashboard_api.py` (2 HTTP/SQLite restart integration tests).

### Subgoal C — Persistent agent contracts, versioning and registry API (complete)

- `backend/app/agent_builder/schemas.py`, `repository.py`, `service.py`,
  `routes.py`: workspace/organization-scoped user agents with immutable
  versions, `baseVersionNumber` conflict checks, exact rollback, read-only
  template-derived input/output fields, reserved built-in keys, mandatory
  permission checks and budget ceilings enforced by `AgentRegistry`.
- `GET /projects/{project_id}/agent-templates` publishes the vetted built-in
  presets for the UI; all registry routes enforce tenant isolation.
- Tests: `test_agent_builder_api.py` (3).

### Subgoal D — Vetted tools, safe execution runtime and history (complete)

- `tools.py`: fixed declarative `TOOL_REGISTRY`, `ToolAudit`, and fail-closed
  `PermittedSourceProvider` / `PermittedLLMProvider` proxies. No dynamic
  imports, eval, shell or user code; `CALL_LLM` removal forces deterministic
  fallback and records a denial.
- `research/execution.py`: extracted shared `StageExecutor` / `ExecutionState`
  from the M2 orchestrator; M2 orchestration regression suite stays green.
  `focus_terms` and `objective` genuinely influence search queries and prompts;
  `memory_scope=project` adds bounded project profile focus.
- `runtime.py`, `execution_repository.py`, `execution_schemas.py`,
  `execution_routes.py`: queued/running/completed/partial/failed/cancelled
  executions with bounded budgets/timeouts, typed artifacts, ordered events,
  tool-audit trail, cancel/terminal guards and SQLite history.
- Tests: `test_agent_execution.py` (4).

### Subgoal E — Conversational M3 intents (complete)

- `workspace/actions.py`, `action_schemas.py`, `schemas.py`, `service.py`,
  `chat.py`, `routes.py`: `DASHBOARD_MODIFICATION` and all four `AGENT_*`
  intents now perform real validated operations via deterministic command
  rules and optional strict LLM proposals (`DashboardEditProposal`,
  `AgentDraftProposal`, `AgentEditProposal`). Invalid or ambiguous requests
  mutate nothing and say why. `ChatResponse` adds optional `dashboard`,
  `agent` and `agentExecution` action fields; chat execution uses FastAPI
  `BackgroundTasks`.
- Updated intent priority so recall questions, modification focus phrases and
  dashboard commands route correctly.
- Tests: `test_m3_chat_actions.py` (3), plus updated
  `test_workspace_api.py` structured-call expectation.

### Subgoal F — Minimal UI, documentation and final checks (complete)

- `frontend/src/features/workspace/api.ts`: M3 types, HTTP methods, template
  preset listing and preview-only fixture rejections (no fabricated data).
- `DashboardsPanel.tsx`: fixed React widget renderer with citations, plain-text
  notes (no `dangerouslySetInnerHTML`), partial/gap warnings, version history
  and exact restore.
- `AgentsPanel.tsx`: template-backed create form, registry list, versions,
  rollback, execution controls and tool-audit/history view.
- `WorkspacePage.tsx`: four plain-CSS tabs (Overview / Research / Dashboard /
  Agents), loaders, actions and chat action auto-navigation.
- Tests: `DashboardsPanel.test.tsx` (3), `AgentsPanel.test.tsx` (3),
  `M3Workspace.test.tsx` (2), `api.test.ts` (+2), updated
  `WorkspacePage.test.tsx` mocks. Frontend suite: 78 passed; `typecheck`,
  `lint`, `build` clean.

## Completed: Milestone 3 — Dynamic Dashboards & Persistent Agent Builder

Final verification: **227 backend tests, 78 frontend tests**; `make test`,
`make typecheck`, `make lint`, `make build` pass. See
[`MILESTONES.md`](./MILESTONES.md) for the full milestone record and
[`ARCHITECTURE.md`](./ARCHITECTURE.md) §20 for the M3 architecture.

## Not yet implemented (Milestone 4+)

- User-authored executable custom tools in an isolated sandbox (M3 supports
  declarative, vetted tools only; no user code runs in the backend process).
- Multiple dashboards per project, richer manual dashboard editor widgets.
- Run comparison (FR-16), Alembic migrations and PostgreSQL/pgvector
  verification.
- Rate limiting, persistent audit logs, and additional RBAC roles beyond the
  existing single-owner organization model.

## Known limitations

- The in-memory repositories do not survive restart; use a SQLAlchemy
  `DATABASE_URL` for persistence.
- Live LLM replies, LLM-proposed edits and live search require
  `LLM_PROVIDER=nvidia`, `NVIDIA_API_KEY`, `SOURCE_PROVIDER=tavily` and
  `TAVILY_API_KEY`; offline deterministic commands and providers remain safe.
- Financial modelling and regulatory review are surfaced as explicit gaps, not
  dedicated agents.
- SSE uses cursor-based polling over the persisted event table (no pub/sub yet);
  the frontend falls back to polling if streaming is unavailable.
- Agent executions run in bounded FastAPI background tasks; durable workers
  and crash recovery are Milestone 4.
- The fixture frontend adapter is preview-only and clearly labelled.

## Milestone 4 — Production Hardening & Evaluation (in progress)

Confirmed scope: local PostgreSQL + Redis + worker services; self-registration
approved by default with approval opt-in; live external evaluation calls off by
default; **automatic isolated sandbox** for user-authored executable tools in
addition to the vetted declarative tool registry.

### Subgoal A — Shared metadata & additive Alembic migrations (complete)

- `backend/app/infrastructure/metadata.py`: single SQLAlchemy `MetaData` owning
  all M0–M3 baseline tables (exact legacy column definitions) plus additive M4
  hardening tables (`audit_logs`, `rate_limit_overrides`, `worker_jobs`,
  `run_metrics`, `analytics_events`, `evaluation_runs`, `evaluation_results`,
  `sandbox_tools`, `sandbox_executions`). All repositories now import their
  tables from this module; `DATABASE_URL=memory` behavior is unchanged.
- `backend/alembic.ini`, `backend/migrations/`: `0001_baseline` adopts legacy
  schemas (`alembic stamp 0001_baseline`), `0002_hardening` adds RBAC columns and
  hardening tables, `0003_pgvector` provisions `evidence_embeddings` only on
  PostgreSQL. All revisions are additive-only; no drop/delete operations.
- Pinned `alembic==1.14.1`, `redis==5.2.1`, `psycopg[binary]==3.2.3` in
  requirements; added M4 DB/worker config to `Settings` and `.env.example`.
- Tests: `test_migrations.py` (4: fresh upgrade + idempotency, legacy stamp with
  preserved rows, non-destructive assertion, SQLite pgvector no-op). Full
  backend suite: 231 passed; frontend: 78 passed.

### Subgoal B — Persistent audit logs (complete)

- `backend/app/audit/`: `AuditRecord` + recursive `redact()` (passwords, tokens,
  secrets, API keys, authorization headers, long strings/list caps), append-only
  memory/SQL repositories, `AuditService` with salted IP hashing.
- `AuditEmitter` mixin attached to `AuthService`, `RunService`,
  `DashboardService`, `AgentService` and `AgentExecutionManager`; emits auth,
  run, dashboard, agent and execution events with secret-free details.
- Tests: `test_audit.py` (3: redaction, filters/SQL persistence/append-only,
  HTTP action coverage). Backend: 234 passed.

### Subgoal C — RBAC, approval status & JWT rotation (complete)

- `AuthService`/`UserRepository` extended with `role`, `approval_status`,
  `created_at`, `AuthPrincipal`, `ADMIN_EMAILS` bootstrap, `REQUIRE_APPROVAL`
  opt-in (self-registration approved by default), `AUTH_PREVIOUS_SECRETS`
  rotation grace, and fresh role/status checks on every request.
- `backend/app/admin/routes.py`: `/admin/users`, `/admin/users/{id}/approval`,
  `/admin/audit-logs`, `/admin/usage`, `/admin/health` plus owner-scoped
  `/projects/{id}/audit-logs`; `403 account_not_approved` / `403 admin_required`
  with `security.permission_denied` audit events. `backend/scripts/make_admin.py`
  CLI for explicit admin bootstrap.
- Tests: `test_rbac.py` (3: approval workflow/admin/audit, rotation & revocation,
  default approved registration). Backend: 237 passed; frontend: 78 passed.

### Subgoal D — Rate limiting (complete)

- `backend/app/security/rate_limit.py`: sliding-window `MemoryRateLimiter` and
  atomic Redis Lua `RedisRateLimiter`, `RateLimitService` with per-path buckets
  (`api`, `chat`, `dashboard`, `runs`, `agent_exec`, `auth`) and env-tunable
  limits. Bearer routes enforce per-user limits in `current_principal`; auth
  routes use client IP. `429 rate_limit_exceeded` includes `Retry-After` and
  `X-RateLimit-*` headers and emits `security.rate_limited` audit events.
  Health endpoints are exempt.
- Tests: `test_rate_limit.py` (5). Backend: 242 passed.

### Subgoal E — Durable Redis workers, recovery & SSE fan-out (complete)

- `backend/app/workers/`: `WorkerJobRecord` + memory/SQL `WorkerJobRepository`
  with unique idempotency keys, lease/heartbeat/expiry tracking; `InMemoryJobQueue`
  and `RedisStreamJobQueue` (Streams consumer groups, `XACK`, dead-letter
  stream, event notification stream); `JobDispatcher` and `WorkerLoop`
  (`python -m app.worker`) with stale-lease recovery and audit events.
- `RunService.event_notifier` publishes change notifications in Redis mode;
  `research/routes.py` SSE waits on Redis notifications (with heartbeats and
  deterministic `event: done`) while the DB event table remains the ordered
  source of truth; inline mode keeps existing DB polling and BackgroundTasks.
- `docker-compose.yml` now runs local PostgreSQL 16, Redis 7, `backend`
  (applies `alembic upgrade head` on start), `worker`, and `frontend`.
- Tests: `test_worker_queue.py` (5: queue ack/idempotency/fail, stale lease
  recovery, worker dispatch, Redis stream API + pub/sub, HTTP Redis-mode
  enqueue + worker execution + SSE). Backend: 247 passed; frontend: 78 passed.

### Subgoal F — Observability, telemetry, ops runbooks & hardening fixes (complete)

- `backend/app/observability/`: `/readyz` database/Redis readiness check
  (`503` when degraded; `checks["queue_depth"]` informational and no longer
  breaks readiness when Redis is healthy), admin-gated Prometheus `/metrics`,
  `RunMetricRecorder` persisting per-stage `run_metrics` with honest
  `cost_basis="not_measured"` unless `COST_ESTIMATE_ENABLED=true`, and
  `RedactingJSONFormatter` wired via `JSON_LOGS=true`.
- Secret redaction in `audit/schemas.py` now masks inline `key=value` /
  `key: value` secrets and `Bearer <token>` values inside string messages as
  well as dictionary keys.
- `Settings` adds `JSON_LOGS` and `CORS_ORIGINS` (replacing hardcoded CORS
  origins in `main.py`).
- `admin/routes.py` `/admin/usage` now uses repository `count()` queries
  (SQL `COUNT(*)`) instead of capping at `limit=500`.
- `worker.py` reuses `app.state.job_queue`, and `WorkerLoop.run_forever`
  tracks and drains in-flight tasks on shutdown.
- `0003_pgvector.py` gates `CREATE EXTENSION IF NOT EXISTS vector` on
  `PGVECTOR_ENABLED=true` so stock `postgres:16-alpine` migrates cleanly.
- Ops documentation: `docs/operations.md` and five runbooks under
  `docs/runbooks/` (`deployment.md`, `worker-down.md`, `database-restore.md`,
  `secret-rotation.md`, `rate-limit-tuning.md`).
- Tests: `test_observability.py` (7: Prometheus rendering, JSON log redaction,
  inline bearer/secret redaction, `/metrics` admin gate + stage telemetry,
  `/readyz` degraded Redis, `/readyz` healthy Redis with `queue_depth`,
  `JSON_LOGS`/`CORS_ORIGINS` parsing). Final: **254 backend tests, 78 frontend
  tests**; frontend `typecheck`, `lint` and `build` pass.

## Next steps

1. **Docker Compose live smoke test** (run locally outside sandbox): boot
   `postgres:16-alpine` + `redis:7-alpine` + `backend` + `worker` + `frontend`
   and verify `alembic upgrade head`, Redis Streams execution, SSE, `/readyz`,
   `/metrics`, and `/admin`.
2. **Live-run team evaluation**: execute 5–10 real product ideas, export via
   `scripts/eval_export.py`, label manually (`supported | partial | unsupported`),
   and compute metrics with `scripts/eval_score.py`.
3. **Deferred by choice**: single dashboard per project is locked (no
   multi-dashboard migration); diagram regeneration, `pgvector` embeddings,
   multi-member org RBAC, and arbitrary-code sandboxes are deferred.

## Completed in this increment (eval scripts + `run_comparison` widget + docs sync)

- **Live-run evaluation harness (`backend/scripts/eval_export.py`,
  `backend/scripts/eval_score.py`):** exports deterministically sampled
  verified claims from real completed/partial runs into a blank human grading
  CSV (`supported | partial | unsupported`), then scores graded rows honestly
  (never assuming blank labels) alongside partial-run rate and optional
  `run_metrics` stage durations. Tests: `test_eval_scripts.py` (1).
- **`run_comparison` widget, pinning, export & chat action:** added
  `WidgetKind.RUN_COMPARISON` / `RunComparisonWidget` (`base_run_id` +
  `run_id`, validated same-project, terminal, distinct runs, frozen diff),
  rendered in `DashboardsPanel.tsx`; added **"Pin to dashboard"** and
  **"Export Markdown"** in `RunComparisonPanel.tsx`; added chat command support
  (*"pin a comparison of the last two runs to the dashboard"*) in
  `workspace/chat.py` and `workspace/actions.py`. Locked to **one dashboard per
  project**.
- **Owner-scoped Project Audit tab:** added `listProjectAuditLogs` to
  `admin/api.ts` and `ProjectAuditPanel.tsx` as the `Audit` tab in
  `WorkspacePage.tsx`.
- **Live Compose smoke script (`backend/scripts/smoke_compose.py`):**
  end-to-end verifier against a live stack (`/healthz`, `/readyz`, register,
  project, 2 runs + SSE `event: done`, `/compare`, dashboard pin + rollback,
  project audit logs, optional admin health/usage/`/metrics`). Tested via
  `test_smoke_script.py` (1).
- **PRD & DESIGN status notes:** added historical-baseline implementation notes
  to `PRD.md` and `DESIGN.md` (no diagram regeneration).

## Completed in this increment (M4-G/H + M5-A/B-compare/D)

- **M4-G — Prompt-injection defenses (`backend/app/security/prompt_injection.py`):**
  deterministic zero-width stripping, delimiter/fence neutralization, and
  pattern flagging applied at prompt/memory assembly time (without altering
  stored verbatim source/evidence text) in `ClaimExtractionAgent` and
  `research/memory.py`. Flags emit `RunWarning` entries. Tests:
  `test_prompt_injection.py` (5).
- **M4-H — FR-16 run comparison (`backend/app/research/comparison.py`):**
  deterministic verified-claim diff engine with semantic fallback matching
  (for LLM claims whose `stable_key` embeds `source_id`), numeric conflict
  flags, 7-dimension rating transitions, partial/non-terminal warnings, and
  `GET /projects/{project_id}/research/compare?base=...&target=...`
  (tenant-scoped, `404` foreign, `422 same_run_comparison`). Tests:
  `test_run_comparison.py` (3).
- **M5-D — Unified dispatch, heartbeat metric & CI:** legacy `/runs`
  confirm/retry routes now dispatch through `JobDispatcher` when
  `WORKER_MODE=redis` (with `RunService.ensure_plan` attaching a deterministic
  plan + pending task rows for legacy snapshots so Redis workers finish cleanly
  instead of cancelling). `/metrics` emits `worker_heartbeat_age_seconds` from
  Redis `worker:*` keys. Added `.github/workflows/ci.yml` (offline pytest,
  Alembic idempotency check, frontend typecheck/lint/test/build).
- **M5-A — Admin, approval & rate-limit UI (`frontend/src/features/admin/`):**
  role-gated `/admin` console (Users & Approvals, Audit Log Explorer, Usage &
  Health + `/readyz`), `role`/`approvalStatus` session persistence in
  `auth.ts`, pending/rejected approval gate in `App.tsx`, `ApiError` with
  `Retry-After` messages for `429` responses in `workspace/api.ts`, and
  admin-only sidebar link. Tests: `AdminPage.test.tsx` (2).
- **M5-B (comparison UI) — `RunComparisonPanel.tsx`:** new `Compare` tab in
  `WorkspacePage` with base/target run selectors, overall & per-dimension
  rating table, filterable claim diffs (`all`/`changed`/`added`/`removed`)
  with numeric delta badges and source links, plus `streamAbortRef` cleanup for
  SSE streams. Tests: `RunComparisonPanel.test.tsx` (2).

## Commands

```bash
make test        # frontend vitest + backend pytest
make typecheck   # tsc --noEmit
make lint        # eslint
make build       # vite production build
```
