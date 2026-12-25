# Changelog

All notable changes to the Market Feasibility Intelligence project are documented here. The format is inspired by [Keep a Changelog](https://keepachangelog.com/); versions refer to development milestones, not published releases.

## [0.11.0] — Unreleased (M4-G/H + M5-A, B, D + eval tooling)

### Added

- **Live-run evaluation scripts** (`backend/scripts/eval_export.py`, `backend/scripts/eval_score.py`): deterministic claim-sampling CSV exporter from persisted completed/partial runs and honest scorer (counts blank/invalid labels explicitly, optional `run_metrics` stage averages).
- **`run_comparison` dashboard widget, pinning, export & chat action** (`backend/app/dashboards/`, `backend/app/workspace/actions.py`, `DashboardsPanel.tsx`, `RunComparisonPanel.tsx`): 9th fixed widget kind inside the single project dashboard, "Pin to dashboard" & "Export Markdown" buttons, and chat command to pin the latest two terminal runs.
- **Project audit tab** (`frontend/src/features/workspace/ProjectAuditPanel.tsx`): owner-scoped `Audit` tab in `/workspace` backed by `GET /projects/{id}/audit-logs`.
- **Compose smoke script** (`backend/scripts/smoke_compose.py`): repeatable end-to-end live-stack verifier covering health, readiness, auth, research + SSE, comparison, dashboard pin + rollback, audit logs, and optional admin/metrics checks.
- **PRD/DESIGN status sync**: added implementation notes aligning `PRD.md` and `DESIGN.md` with M0–M5 reality (diagrams deferred, single dashboard per project locked).

- **Prompt-injection defenses** (`backend/app/security/prompt_injection.py`): deterministic screening, zero-width stripping, delimiter/fence neutralization and warning flags wired into `ClaimExtractionAgent` and `research/memory.py` without altering stored source/evidence text.
- **FR-16 run comparison** (`backend/app/research/comparison.py`, `GET /projects/{id}/research/compare`): deterministic verified-claim diff with semantic fallback matching, numeric conflict flags, 7-dimension rating transitions, tenant isolation and `422 same_run_comparison`.
- **Admin & governance UI** (`frontend/src/features/admin/`): role-gated `/admin` console (Users & Approvals, Audit Logs, Usage & Health + `/readyz`), pending/rejected approval gate, `ApiError` with `Retry-After` messages for `429` responses, and admin-only sidebar link.
- **Run comparison UI** (`frontend/src/features/workspace/RunComparisonPanel.tsx`): `Compare` tab with base/target selectors, dimension diff table, filterable claim diffs, numeric delta badges and source links.
- **Ops & CI**: `worker_heartbeat_age_seconds` metric emitted from Redis `worker:*` keys, and `.github/workflows/ci.yml` running offline backend tests, Alembic idempotency checks, and frontend typecheck/lint/test/build.

### Fixed

- Legacy `/runs/{id}/market-definition` and `/runs/{id}/retry` now dispatch through `JobDispatcher` in Redis mode, and `RunService.ensure_plan` attaches a deterministic plan/task rows so workers execute legacy snapshots cleanly instead of treating missing tasks as cancellation.
- Retry dispatch passes `attempt=result.updated_at.isoformat()` so retries are not swallowed by the initial run idempotency key.
- `WorkspacePage` now aborts prior research SSE streams when switching runs or projects.

### Tests

Added `test_prompt_injection.py` (5), `test_run_comparison.py` (3), heartbeat & legacy Redis dispatch tests, `AdminPage.test.tsx` (2), and `RunComparisonPanel.test.tsx` (2).

## [0.10.0] — Unreleased (Milestone 4, Subgoals A–F)

### Added

- **Shared metadata & Alembic migrations** (`backend/app/infrastructure/metadata.py`, `backend/migrations/`): 23-table shared SQLAlchemy `MetaData` and additive revisions `0001_baseline`, `0002_hardening`, and `0003_pgvector` (PostgreSQL + `PGVECTOR_ENABLED=true` only).
- **Append-only audit logs** (`backend/app/audit/`): secret-redacted audit events across auth, runs, dashboards, agents, executions, rate limits, workers and admin denials with salted IP hashing.
- **RBAC, approvals & JWT rotation** (`backend/app/auth.py`, `backend/app/admin/`, `backend/scripts/make_admin.py`): `role`/`approval_status`, opt-in `REQUIRE_APPROVAL`, `ADMIN_EMAILS` bootstrap, `AUTH_PREVIOUS_SECRETS` grace window, `/admin/users`, `/admin/users/{id}/approval`, `/admin/audit-logs`, `/admin/usage`, `/admin/health` and `/projects/{id}/audit-logs`.
- **Rate limiting** (`backend/app/security/rate_limit.py`): sliding-window memory and Redis Lua limiters across `api`, `chat`, `dashboard`, `runs`, `agent_exec` and `auth` buckets returning `429 rate_limit_exceeded` with `Retry-After` and `X-RateLimit-*` headers.
- **Durable Redis workers & SSE fan-out** (`backend/app/workers/`, `backend/app/worker.py`, `docker-compose.yml`): Redis Streams queue, consumer groups, idempotency keys, stale-lease recovery, dead-letter stream, Redis event notifications, and full local Compose stack (`postgres`, `redis`, `backend`, `worker`, `frontend`).
- **Observability & runbooks** (`backend/app/observability/`, `docs/operations.md`, `docs/runbooks/`): `/readyz`, admin-gated Prometheus `/metrics`, `run_metrics` stage telemetry with honest `cost_basis`, `RedactingJSONFormatter` (`JSON_LOGS`), and configurable `CORS_ORIGINS`.

### Fixed

- Inline `key=value` / `key: value` secrets and `Bearer` tokens are now redacted inside string values in `audit/schemas.py` (`test_json_formatter_redacts_secrets`).
- `/readyz` no longer fails with `503 degraded` when Redis is healthy and returns a numeric `checks["queue_depth"]`.
- `/admin/usage` now uses repository `count()` queries (SQL `COUNT(*)`) instead of capping counts at 500.
- `worker.py` reuses `app.state.job_queue`, and `WorkerLoop.run_forever` tracks and drains in-flight tasks on shutdown.
- `0003_pgvector.py` skips `CREATE EXTENSION IF NOT EXISTS vector` unless `PGVECTOR_ENABLED=true`, preventing startup failures on stock `postgres:16-alpine`.
- Updated `docs/runbooks/deployment.md` to reference implemented `queue_depth` and `/admin/health` `workerMode`.

### Tests

Added `test_migrations.py` (4), `test_audit.py` (3), `test_rbac.py` (3), `test_rate_limit.py` (5), `test_worker_queue.py` (5) and `test_observability.py` (7). Verified: **254 backend tests, 78 frontend tests**; frontend `typecheck`, `lint` and `build` pass.

## [0.9.0] — 2026-12-24

### Added — Milestone 3: Dynamic Dashboards & Persistent Agent Builder

- **Validated dashboard engine** (`backend/app/dashboards/`): one structured,
  versioned dashboard per project with eight fixed widget kinds, project/owner
  run and verified-claim binding validation, deterministic baseline generation,
  server-frozen presentation snapshots, transactional partial edits with
  optimistic version checks, exact rollback and SQLite/memory persistence.
- **Persistent user agent registry** (`backend/app/agent_builder/`): organization-scoped
  declarative versions of the seven vetted templates with capability tags,
  focus terms, permissions, budget ceilings, memory scope, immutable versions,
  exact rollback and `/agent-templates` presets.
- **Vetted tool sandbox and execution history**: fixed `TOOL_REGISTRY`, fail-closed
  permission provider proxies, `ToolAudit`, shared `StageExecutor` extracted
  from M2 orchestration, focus/memory-scope-aware execution, bounded
  budgets/timeouts, ordered events, typed artifacts, cancellation and persisted
  history under `/agent-executions`.
- **Conversational coverage**: `DASHBOARD_MODIFICATION` and all four `AGENT_*`
  intents now perform validated operations via deterministic commands or strict
  LLM proposals; `ChatResponse` adds `dashboard`, `agent` and `agentExecution`
  actions; ambiguous/invalid requests never mutate state.
- **Minimal UI**: Dashboard and Agents tabs with fixed React widget renderers,
  citations, version restore, template-backed creation form, execution controls
  and tool-audit history; preview-only fixture adapter stays honest.

### Tests

Incremental passes per subgoal: `test_dashboard_contracts.py` (6),
`test_dashboard_api.py` (2), `test_agent_builder_api.py` (3),
`test_agent_execution.py` (4), `test_m3_chat_actions.py` (3), plus
`DashboardsPanel.test.tsx` (3), `AgentsPanel.test.tsx` (3),
`M3Workspace.test.tsx` (2), `api.test.ts` (+2) and updated M1/M2 expectations.
Final: 227 backend + 78 frontend tests; `make test`, `make typecheck`,
`make lint`, `make build` pass.

## [0.8.0] — 2026-12-23

### Added — Milestone 2: Research Orchestration & Project-Linked Memory

- **Validated research package** (`backend/app/research/`): strict camelCase Pydantic contracts for plans, tasks, budgets, agent definitions and task state with cycle/unknown-dependency checks; seven built-in `AgentDefinition` entries with capabilities, permissions, allowed templates, retry limits and budget ceilings stricter than schema maxima; deterministic planner plus optional strictly validated LLM proposal with warning-bearing fallback.
- **Run state extensions**: `RunSnapshot` stores optional `project_id`, `conversation_id`, `research_request`, `research_plan` and `research_tasks`; `RunEvent` carries `task_id`/`agent_key`; SQLite dump/load is backward-compatible with legacy snapshots. `run_state` allows cancellation from awaiting/queued/running, and `RunService` adds `create_planned_run`, project-scoped listing/get, `cancel_run`, `update_task_state`, `record_research_event`, task reset on retry, a mutation lock and terminal guards against late background overwrites.
- **Dependency-aware orchestrator**: topological batches run independent tasks concurrently using the existing specialist agents and deterministic downstream stages under registry-validated budgets, timeouts and retries; cancellation checked between batches; `PipelineResult` covers all seven stage names for `finish_pipeline`.
- **Research service and HTTP/SSE API** under `/projects/{project_id}/research`: draft creation with profile preflight (`422 research_profile_incomplete` + `missingFields`), confirm/queue, cancel, retry, detail/report, cursor events and SSE stream with heartbeats and deterministic `event: done`; `require_project` enforces 404 before body validation.
- **Chat integration and research memory**: `NEW_RESEARCH_REQUEST` creates a linked draft and returns `ChatResponse.researchRun` (or an honest missing-profile notice); `INFORMATION_QUERY` uses bounded verified-claim-first research memory with fenced untrusted excerpts and a deterministic source citation footer.
- **Simple frontend Research panel**: Overview/Research tabs, draft objective input, run list, plan/task states, confirm/cancel/retry, live events and report summary; SSE frame parser with polling fallback; fixture adapter remains preview-only and never fabricates runs.

### Tests

Incremental unit and integration passes per subgoal: `test_research_planning.py` (8), `test_research_state.py` (11), `test_research_api.py` (5), `test_research_memory.py` (5), plus `api.test.ts`, `ResearchPanel.test.tsx`, `ResearchWorkspace.test.tsx` and updated M1 expectations. Final: 209 backend + 68 frontend tests; `make test`, `make typecheck`, `make lint`, `make build` pass.

## [0.7.0] — 2026-10-26

### Added

- **Live-run tooling** (`backend/scripts/live_run.py`, `make live-run` / `make live-run-offline`): executes one full research run against the configured providers (or forced offline) and prints stage budgets/usage, claim verification rates, the assessment and the report — no frontend needed for provider inspection.
- **PDF export**: `GET /runs/{id}/export` (owner-scoped) renders the report artifact to PDF with ReportLab — ratings, per-dimension sections, citations with source URLs, voice themes, data gaps, warnings and disclaimer. Frontend "Download PDF" button on runs with a report.
- **Retry**: `POST /runs/{id}/retry` re-queues a partial or failed run (stage states reset, market confirmation is not bypassed) and fires a fresh pipeline run in the background; frontend "Retry research" button on partial/failed runs.
- **Evidence grades A–D** assigned deterministically by source-domain tier in `verify_claims` (previously hardcoded C). Grade A: government/statistical/academic domains; B: established research firms and major publishers; C: any other verifying source. Tier rules documented in ARCHITECTURE.md.
- **Hybrid claim→dimension classification**: a single bounded LLM call classifies verified claims into feasibility dimensions before rating; on any provider failure the documented keyword mapping is used. Ratings, roll-up and citations remain deterministic either way.
- `CLAIM_AGENT_MAX_MODEL_CALLS` setting for the claim-extraction budget.

### Changed

- **Claim extraction is batched and quality-focused**: sources are chunked (8 per call, 2500 chars each) instead of one giant prompt; the prompt requires verbatim excerpts, skips page boilerplate ("Download PDF", cookie notices, FAQ headings) and captures numeric metadata (value, unit, currency, year, region). Failed chunks fall back to deterministic extraction individually.
- **NVIDIA provider resilience**: transient failures (429/502/503/504 worker exhaustion, timeouts, malformed JSON) are retried with exponential backoff; auth errors fail fast. `max_tokens` raised to 4096 so claim batches are not truncated.
- Default `NVIDIA_MODEL` switched to `nvidia/nemotron-3.5-bolt-e4b` — the previously configured reasoning model returned intermittent 503s and 20s+ latencies for this account; bolt is ~3× faster and produced materially better structured output in live validation.
- `customer_voice` stage starts as `pending` like every other stage (it is a real agent, no longer optional/skipped).

### Validated live (Tavily + NVIDIA, one run)

27 sources collected by the three concurrent agents; 58 claims extracted by the LLM (50 verified, 8 honestly unsupported when excerpts did not match verbatim); 6 of 7 dimensions rated with citations; a customer-voice theme reported with verified mention counts; evidence grades A/B assigned from source domains.

## [0.6.0] — 2026-10-25

### Added

- **Unit and integration test suites.** Backend grew from 60 to 102 tests, frontend from 22 to 26:
  - Unit suites for the run state machine (full transition matrix), the assessment rating rules (all four ratings, evidence-confidence boundaries, overall roll-up cap), report assembly (citations, partial flag, voice notes), auth primitives (bcrypt, JWT issue/verify/expiry) and the deterministic stage functions.
  - Backend integration test driving the real FastAPI app over a SQLite file: register → create → confirm → background pipeline → detail/report/events → ownership isolation, then a **restart check** that reopens the same database in a fresh app instance and verifies runs, reports and user accounts survive.
  - Frontend integration tests driving the dashboard and run-detail flows through the real fixture adapters, including the Report/Evidence tab walk-through and the error/retry state.

### Fixed

- `assess_feasibility` crashed with a schema violation when claims were extracted but none verified: the evidence-confidence item rated itself `unfavourable` while having no verified claim to cite, violating the mandatory-citation rule. It now rates `insufficient_evidence` with an explicit data gap, and the pipeline no longer fails such runs.

## [0.5.0] — 2026-10-25

### Added

- **Customer Voice Agent — the third concurrent research agent** (`backend/app/agents/customer_voice.py`). Runs the same bounded loop as the market agent (LLM query planning, Tavily collection, LLM coverage review, optional second round) over public feedback queries, and produces customer-voice themes with honest sample accounting:
  - `sample_size` is the number of retained voice sources; `mention_count` is computed deterministically by verifying each excerpt against stored source text — a model proposes themes but never counts.
  - Refusal rules: fewer than 3 retained sources → no themes (warning instead); fewer than 2 verified mentions → theme dropped; fabricated excerpts are discarded.
  - Offline fallback: deterministic keyword-bucket themes (pricing, delivery, support, quality, ease of use).
- The pipeline now gathers market, competitor and customer-voice agents **concurrently** with per-agent failure isolation (`customer_voice_failed` preserves the other agents' artifacts).
- `ResearchAgentBase` (`app/agents/agent_support.py`): shared bounded-loop machinery (LLM calls, deadline handling, usage/warning bookkeeping) extracted from the market agent, which now inherits it.
- Voice themes flow through the run snapshot, the SQLite round-trip, the report artifact and executive summary, and are rendered in the frontend summary panel and report view.
- `CUSTOMER_AGENT_*` budget settings mirroring `MARKET_AGENT_*`, wired into `config.py`, `docker-compose.yml` and `.env.example`; customer-voice fallback queries in `build_search_queries`.

## [0.4.0] — 2026-10-25

### Added

- **JWT authentication.** `POST /auth/register` and `POST /auth/login` issue HS256 tokens (bcrypt password hashes, `AUTH_SECRET`/`AUTH_TOKEN_HOURS` settings, memory or SQLite user store). A `get_current_user` dependency replaces the development `X-User-ID` header on every run route; 401/409/422 responses follow the existing error envelope.
- **Frontend auth**: login/register page gating the workspace when `VITE_API_BASE_URL` is set, bearer token attached in the shared `request()` adapter, sign-out in the app shell. Fixture mode stays open for offline UI development.

## [0.3.0] — 2026-10-25

### Added

- **SQLite persistence.** A `RunRepository` protocol formalises the owner-scoped persistence contract; `SqliteRunRepository` stores each run as a JSON snapshot row plus a separate indexed event table for the `?after=` cursor. `DATABASE_URL` selects `memory` (default) or any SQLAlchemy URL; docker-compose persists to a mounted volume.

## [0.2.0] — 2026-10-25

### Added

- **Feasibility assessment stage.** Seven documented dimensions (market size & growth, competitive intensity, pricing viability, customer demand, differentiation opportunity, market access, evidence confidence) rated by deterministic rules over **verified claims only**, with mandatory claim citations enforced by the `AssessmentItem` schema validator. The overall roll-up caps at `mixed` when fewer than three dimensions are scored. Dimension names and rules documented in `ARCHITECTURE.md`.
- **Report stage.** Deterministic report assembly: per-dimension sections with verified-claim citations (source title, URL, excerpt, grade), data gaps, warnings, partial flag and a decision-support disclaimer. `GET /runs/{id}/report` serves the owner-scoped artifact; `report.ready` and `assessment.ready` events are emitted.
- Runs can now reach `completed` when every stage finishes cleanly; partial stages keep the run `partial` while the report still carries the honest ratings and warnings.
- **Frontend**: the run-detail tab strip is functional — a Report tab (ratings, citations, disclaimer) and an Evidence tab (claims with verification status and evidence records).

## [0.1.1] — 2026-10-25

### Fixed

- Removed the broken `MATHEMATICS.md` link and the reference to the deleted landing-page zip from the readme; committed `REQUIREMENT_ANALYSIS.md`, `DESIGN_DIAGRAMS.md` and `skills-lock.json`.

## [0.1.0] — baseline before this changelog

Run control plane (intake, validation, market-definition confirmation gate, run state machine, event replay), two concurrent bounded research agents (market statistics, competitor research), claim extraction, deterministic evidence verification, offline/Tavily/NVIDIA providers, fixture-backed React frontend with landing page and runs dashboard, Docker/compose packaging, and a fully offline test suite.
