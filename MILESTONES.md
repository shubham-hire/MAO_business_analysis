# Project Milestones — Comprehensive Documentation

**Project:** Tracer — Evidence-First Multi-Agent Product Feasibility & Market Intelligence Platform
**Last updated:** Milestone 4 A–H & Milestone 5 A/D/compare-UI complete
**Companion documents:** [`DEVELOPMENT.md`](./DEVELOPMENT.md), [`ARCHITECTURE.md`](./ARCHITECTURE.md), [`REQUIREMENT_ANALYSIS.md`](./REQUIREMENT_ANALYSIS.md), [`PRD.md`](./PRD.md), [`DESIGN.md`](./DESIGN.md), [`CHANGELOG.md`](./CHANGELOG.md)

---

## 1. Milestone overview

| Milestone | Name | Status | Exit criterion | Git / version reference |
|---|---|---|---|---|
| **M0** | Evidence-First Research Control Plane | **Completed** | A user completes a research run end-to-end: intake → confirmed market definition → 3 concurrent agents → verified claims → 7-dimension assessment → cited report + PDF | `0.1.0`–`0.6.0`, commits through `bb3f463` |
| **M1** | Conversational Workspace Foundation | **Completed** | Users manage projects, product profiles and persisted conversations with bounded memory, intent routing and honest capability notices; `/briefs` preserved | `a016628`, `e925b3f` |
| **M2** | Research Orchestration & Project-Linked Memory | **Completed** | Conversational research requests create project-linked draft runs; validated plans, registered/temporary task agents, parallel dependency-aware execution, SSE progress, cancel/retry, and research-memory-grounded chat answers | `backend/app/research/`, `frontend/src/features/workspace/ResearchPanel.tsx` |
| **M3** | Dynamic Dashboards & Persistent Agent Builder | **Completed** | One validated, versioned dashboard per project rendered by reusable React components with conversational partial edits and exact rollback; persistent versioned user agents with vetted tool permissions and sandboxed execution | `backend/app/dashboards/`, `backend/app/agent_builder/`, `frontend/src/features/workspace/{DashboardsPanel,AgentsPanel}.tsx` |
| **M4** | Production Hardening & Evaluation | **In progress (A–H complete)** | Migrations, audit logs, RBAC, rate limits, Redis workers, observability, prompt-injection screening & FR-16 run comparison (A–H done); evaluation/pilot trials and isolated tool sandbox (I–J remaining) | Working tree on top of `94d7035` |
| **M5** | Production Experience & Release Readiness | **In progress (A, B, D + eval tooling complete)** | Admin/approval UI, FR-16 comparison UI & single-dashboard `run_comparison` widget, unified worker dispatch, `worker_heartbeat_age_seconds`, GitHub Actions CI, live-run eval exporter/scorer and PRD/DESIGN status notes done; local Docker Compose smoke test & human grading pass remaining (single dashboard locked; diagrams/pgvector/org-RBAC deferred) | Working tree on top of `94d7035` |

**Standing policy across every milestone:** after each milestone, run a thorough unit + integration test pass (schema contracts, edge cases, provider failures/fallbacks, tenant isolation, service flows, real FastAPI HTTP routes against SQLite including restart persistence, and frontend journeys), then `make test`, `make typecheck`, `make lint`, `make build`. Bugs found must receive regression tests that fail without the fix.

---

## 2. Milestone 0 — Evidence-First Research Control Plane (Completed)

### 2.1 Goal
Build the deterministic backend and `/briefs` frontend that produce **auditable, source-linked market feasibility research** without fabricated findings. Language models perform bounded tasks; Python code owns control flow, verification and scoring.

### 2.2 Delivered capabilities
- **Intake & validation:** `ProductIntake` / `PriceRange` Pydantic contracts (product description ≥10 chars, target customer, region, price range, optional competitors max 20) and `MarketDefinitionProposal` with category, included/excluded boundaries and competitor reasons.
- **Confirmation gate:** `DRAFT → AWAITING_MARKET_CONFIRMATION → QUEUED → RUNNING → COMPLETED | PARTIAL | FAILED | CANCELLED` state machine (`RunStatus`, `ALLOWED_TRANSITIONS`); research only starts after the user confirms the market definition.
- **Three concurrent bounded research agents:**
  - `MarketResearchAgent` — market size, growth, regional demand.
  - `CompetitorResearchAgent` — features, positioning, pricing, availability; distinguishes user-listed vs discovered competitors; unpublished pricing remains `unknown`.
  - `CustomerVoiceAgent` — public feedback themes with deterministic mention accounting; refuses themes below 3 sources or 2 verified mentions.
  - Shared bounded loop (`ResearchAgentBase`), per-agent `AgentBudget` / `AgentBudgetLedger` (iterations, queries, model calls, sources, timeout), coverage review and failure isolation.
- **Evidence pipeline:** `ClaimExtractionAgent` (LLM structured batches with deterministic fallback), deterministic `verify_claims` (exact/fuzzy/missing excerpt match), `Claim` types (`source_reported_fact`, `calculation`, `inference`, `hypothesis`), verification status (`verified`, `unsupported`, `unchecked`), A–D `EvidenceGrade` from deterministic source-domain tier rules.
- **Deterministic assessment & report:** `assess_feasibility` rates 7 dimensions over verified claims only with mandatory claim citations; `generate_report` assembles cited `ReportArtifact` (sections, voice themes, data gaps, warnings, partial flag, decision-support disclaimer).
- **Persistence & auth:** `RunRepository` protocol, `MemoryRunRepository` and `SqliteRunRepository` (JSON snapshot rows + indexed `events` table for `?after=` cursor), JWT HS256 auth (`/auth/register`, `/auth/login`), bcrypt hashes, owner-scoped run routes and error envelope.
- **Artifacts & operations:** `GET /runs/{id}/events`, `GET /runs/{id}/report`, `GET /runs/{id}/export` (ReportLab PDF), `POST /runs/{id}/retry` (partial/failed only), `POST /runs/{id}/refinements`, `make live-run` / `make live-run-offline`.
- **Providers:** offline provider by default; `TavilySourceProvider` (`SOURCE_PROVIDER=tavily`, server-side `TAVILY_API_KEY`), `NvidiaLLMProvider` (`LLM_PROVIDER=nvidia`, `NVIDIA_API_KEY`) with bounded retries/timeout; secrets never sent to the browser.
- **Frontend (`/briefs`):** responsive landing page, auth screens, intake form, market-definition confirmation, run dashboard with progress/agent trace, Report tab, Evidence tab, PDF export and retry actions; fixture-backed API adapter when `VITE_API_BASE_URL` is unset.

### 2.3 Traceability to requirements
Covers FR-01–FR-15, FR-17–FR-22 and NFR-01–NFR-15 in `REQUIREMENT_ANALYSIS.md`; PRD Phases 0–4 (foundations, intake/statistics, verification/competitors, customer voice, assessment/interface). FR-16 (run comparison) remains for M4.

### 2.4 Status & known limitations
Complete and tested. Remaining from this baseline: PostgreSQL/Supabase migration, run comparison, administrator tools, durable worker queue, richer RBAC.

---

## 3. Milestone 1 — Conversational Workspace Foundation (Completed)

### 3.1 Goal
Convert the run-only application into a **conversational product workspace** where users save product profiles and hold persisted, trustworthy conversations — while keeping the existing `/briefs` research flow intact.

### 3.2 Backend (`backend/app/workspace/`)
| Module | Responsibility |
|---|---|
| `schemas.py` | CamelCase-alias Pydantic contracts: `Project`, `ProductProfile`, `PriceRange`, `Conversation`, `Message`, `ChatRequest`/`ChatResponse`, `IntentClassification`, `ConversationIntent`. |
| `repository.py` | `WorkspaceRepository` protocol, `MemoryWorkspaceRepository` and `SqlWorkspaceRepository` (SQLAlchemy Core; `organizations`, `organization_members`, `projects`, `product_profiles`, `conversations`, `messages`); all queries tenant-scoped via organization membership. |
| `context.py` | Bounded memory: recent 8 messages / 4000-char window, deterministic rolling summary (max 1200 chars), explicit `format_project_memory`; full history never sent to a model. |
| `chat.py` | Deterministic intent rules floor + optional validated LLM structured classification override; grounded `generate_reply` for `INFORMATION_QUERY`/`GENERAL_CONVERSATION`; explicit `provider: "system"` capability notices for unsupported intents. |
| `service.py` | `WorkspaceService`: project/conversation CRUD, message send flow (classify → persist user message → generate reply → persist assistant message → auto-title → refresh rolling summary), `ProjectNotFound`/`ConversationNotFound`. |
| `routes.py` | Bearer-auth project-scoped routes. |

### 3.3 HTTP API (M1)
```text
GET    /projects                 POST   /projects
GET    /projects/{project_id}    PATCH  /projects/{project_id}
GET    /projects/{project_id}/conversations
POST   /projects/{project_id}/conversations
GET    /projects/{project_id}/conversations/{conversation_id}
POST   /projects/{project_id}/conversations/{conversation_id}/messages
```
All routes require `Authorization: Bearer <jwt>`; cross-tenant/cross-project IDs return `404` with the standard error envelope.

### 3.4 LLM & chat providers
- Added `ChatCompletionProvider.generate_text` to `providers/protocols.py`; `NvidiaLLMProvider` implements both structured and text generation (`CHAT_MAX_TOKENS`, default 900, max 4096). Intent classification reuses structured generation with `max_attempts=1`.
- Offline replies (`provider: "offline"`) are explicitly labelled and grounded in saved project memory; unsupported intents return `provider: "system"` notices rather than fake execution.

### 3.5 Frontend (`frontend/src/features/workspace/`)
- Routes `/workspace` and `/workspace/:projectId`, auth-guarded when `authEnabled`, deep-link aware.
- Three-pane workspace: sidebar (projects, New project, Briefs link, sign-out), main product-profile overview with inline `ProductProfileForm` and Briefs handoff, assistant panel (conversation switcher, lazy conversation creation on first send, provider badges, scroll anchoring, Enter-to-send / Shift+Enter newline, draft preserved on failure).
- Shared plain-CSS dark tokens (`workspace.css` matching `briefs.css`); no new UI libraries.
- `api.ts` adapter: `httpWorkspaceApi` with `VITE_API_BASE_URL`, otherwise an in-memory fixture adapter labelled as preview data (`provider: "fixture"`).

### 3.6 Key decisions
- SQLAlchemy Core with `create_all`; migrations deferred (Alembic in M4). `DATABASE_URL=memory` for tests/offline dev.
- Separate `ChatCompletionProvider` protocol rather than widening `LLMProvider`.
- Deterministic intent rules as floor, validated LLM override only; only two intents produce model replies.
- Profile validation parity: required text trims to `""`, optional fields to `None`; competitors dedupe case-insensitively, capped at 20 in backend and frontend form.
- `/briefs` flow preserved; `/runs...` canonicalizes to `/briefs...`.

### 3.7 Verification
- `backend/tests/test_workspace.py` and `backend/tests/test_workspace_api.py` plus `frontend/src/features/workspace/*.test.tsx`, `api.test.ts`, `profileForm.test.ts`, `integration.test.tsx`.
- **179 backend tests, 59 frontend tests**; `make test`, `make typecheck`, `make lint`, `make build` pass.
- Committed as `e925b3f Harden workspace validation and expand test coverage` and pushed to `origin/main`.

### 3.8 Known limitations
Research runs are not yet linked to workspace projects/conversations; `NEW_RESEARCH_REQUEST`, `DASHBOARD_MODIFICATION` and `AGENT_*` intents return honest capability notices; research memory explicitly reports no linked runs.

---

## 4. Milestone 2 — Research Orchestration & Project-Linked Memory (Completed)

### 4.1 Goal
Make the workspace's **research and information intents real**, backed by a structured, dependency-aware orchestrator and project-linked evidence memory. Per user direction: **keep the UI simple; focus on backend depth and completeness.**

### 4.2 Approved design decisions
- Keep the draft → **Confirm & start** gate (market definition confirmation required before execution).
- Built-in registered agents plus **run-scoped temporary task specs** only; persistent user-created agent builder deferred to M3.
- Reuse the existing market, competitor and customer-voice specialists plus deterministic claim/verification/assessment/report stages.
- Surface **financial and regulatory evidence gaps as explicit warnings/gaps** rather than adding dedicated new agents in M2.
- `WorkspaceService` without a research service attached may keep the honest "isn't available yet" capability notice; production app wiring attaches `ResearchService`.

### 4.3 Planned backend architecture
1. **`backend/app/research/` package (started):**
   - `schemas.py` *(draft written, needs clean validator rewrite before use)*: `ResearchTaskStatus`, `AgentKind`, `AgentTemplate`, `AgentPermission`, `TEMPLATE_STAGE`, `PREREQUISITE_TEMPLATES`, `TaskBudget`, `AgentDefinition`, `ResearchTaskSpec`, `ResearchPlan`, `ResearchPlanDraft`, `ResearchTaskState`, `ResearchRequest`, `ResearchDraftCreate`, `ResearchRunSummary`, `ResearchRunDetail`.
   - `registry.py`: built-in agent definitions with stage/template allowlists, capability tags, permissions, default/max budget caps, retries, memory scope, version, enabled flag; helper to validate a task against registry caps.
   - `planner.py`: deterministic dependency-ordered `ResearchPlan` (market/competitor/customer voice in parallel → claim extraction → verification → assessment → report, with explicit financial/regulatory gap warning); optional strictly validated LLM `ResearchPlanDraft` proposal with deterministic fallback + warning on any invalid or failed output.
   - `orchestrator.py`: topological batches, parallel independent tasks via existing agents, scoped objective/focus, bounded budgets/timeouts/retries, cooperative cancellation, locked snapshot updates, ordered task/run events, aggregation into `PipelineResult` covering all 7 `STAGE_NAMES`, then `RunService.finish_pipeline` with partial/failure warnings.
   - `service.py` + `routes.py`: `ResearchService`, profile preflight, lifecycle operations, SSE stream.
2. **Run persistence extensions:**
   - `RunSnapshot`: optional `project_id`, `conversation_id`, `research_request`, `research_plan`, `research_tasks`; `RunEvent`: optional `task_id`, `agent_key` (safe defaults for legacy snapshots).
   - `sqlite_repository.py` `dump_run`/`load_run`: backward-compatible optional fields (`.get` defaults for old rows); separate events table unchanged.
   - `run_state.py` / `run_service.py`: cancel transitions from `AWAITING_MARKET_CONFIRMATION`, `QUEUED`, `RUNNING`; terminal-state guards so cancelled/completed runs cannot be overwritten by late background work; task-state reset on retry; project-scoped run listing/detail.
3. **Research HTTP API** (bearer-auth, tenant/project scoped; foreign project/run → `404`):
   ```text
   POST   /projects/{project_id}/research                  create draft (proposed market + plan)
   GET    /projects/{project_id}/research                  list project runs
   GET    /projects/{project_id}/research/{run_id}         detail
   POST   /projects/{project_id}/research/{run_id}/confirm confirm & queue background orchestration
   POST   /projects/{project_id}/research/{run_id}/cancel  cancel active/draft run
   POST   /projects/{project_id}/research/{run_id}/retry   re-queue partial/failed run
   GET    /projects/{project_id}/research/{run_id}/events?after=   cursor event page
   GET    /projects/{project_id}/research/{run_id}/events/stream   SSE (Last-Event-ID/after, heartbeats, terminal close)
   ```
   Profile preflight returns `422 research_profile_incomplete` with missing field names when description/target customer/region/price range are not captured.
4. **Chat & research memory:**
   - `ChatResponse.research_run` optional field.
   - `NEW_RESEARCH_REQUEST`: profile preflight → create linked draft run (with `project_id`, `conversation_id`) and system reply describing the plan/confirmation step; if profile incomplete, no run and a system notice listing missing fields.
   - `INFORMATION_QUERY`: bounded `ResearchMemory` from linked terminal runs — verified claims first with claim type/verification/grade, source title/URL/publisher/retrieval timestamp, bounded excerpts, report summary/recommendation/data gaps/warnings, latest few runs; untrusted source text fenced as data; deterministic source citation footer; honest "no linked runs" when none.
   - `main.py` wires `ResearchService` into `create_app` and attaches it to `WorkspaceService`; registers new exception handlers.

### 4.4 Planned minimal UI
Extend `frontend/src/features/workspace/api.ts` (`WorkspaceApi` research methods, HTTP adapter with SSE `ReadableStream` parser + polling fallback, honest preview-only fixture adapter) and add a simple Research section/panel in `WorkspacePage.tsx`: draft list, create/start request, confirm, live events, cancel/retry, evidence/report view, plus a `researchRun` action rendered in chat. Plain minimal CSS.

### 4.5 Status and test pass (complete)
All five subgoals were built and tested incrementally:

| Subgoal | Delivered | Tests |
|---|---|---|
| A | `schemas.py`, `registry.py`, `planner.py` | `test_research_planning.py` (8) |
| B | `RunSnapshot`/`RunEvent`/`run_state`/`sqlite_repository`/`RunService` extensions | `test_research_state.py` (11) |
| C | `orchestrator.py`, `service.py`, `routes.py` + SSE, `main.py` wiring | `test_research_api.py` (5) |
| D | `memory.py`, chat research drafts, grounded memory in prompts/replies | `test_research_memory.py` (5) |
| E | `api.ts` research/SSE/polling, `ResearchPanel.tsx`, `WorkspacePage.tsx` tabs | `api.test.ts`, `ResearchPanel.test.tsx`, `ResearchWorkspace.test.tsx`, updated `WorkspacePage.test.tsx` (9 new frontend tests) |

Final verification: **209 backend tests, 68 frontend tests**; `make test`,
`make typecheck`, `make lint`, `make build` pass. Updated M1 tests whose
expectations changed with live research chat (`test_workspace.py`,
`test_workspace_api.py`). Details and incremental notes are in
`DEVELOPMENT.md` and `ARCHITECTURE.md` §19.

### 4.6 Acceptance criteria & test plan
- Strict plan/registry validation: unknown templates, cycles, invalid dependencies, budget caps, LLM proposal failure → safe deterministic fallback.
- Preflight missing-profile error and chat notice; no fabricated run.
- Cancellation from awaiting/queued/running; terminal guards; retry resets stages and task states.
- Legacy snapshot loading + SQLite persistence across restart; tenant isolation across projects/users.
- SSE event ordering, cursor replay, heartbeats, terminal closure; polling fallback.
- Chat draft creation + grounded follow-up with citations and injection fencing; `/briefs` regression suite stays green.
- Update M1 tests whose expectations change (`test_workspace.py`, `test_workspace_api.py`), add M2 unit/integration suites and frontend tests; update `DEVELOPMENT.md`/`ARCHITECTURE.md`; full `make test/typecheck/lint/build` before commit.

---

## 5. Milestone 3 — Dynamic Dashboards & Persistent Agent Builder (Planned)

### 5.1 Goal
Allow users to shape **editable, evidence-backed dashboards conversationally** and create/manage **reusable persistent agents** safely.

### 5.2 Scope
- **Dashboard engine:** validated structured dashboard schema (sections, widgets, metrics bound to run/claim IDs), reusable React renderers — **never arbitrary LLM-generated frontend code**; conversational partial edits with version history and rollback; dashboard persistence per project.
- **Agent builder:** persistent user-created agents with versioning, model config, tool/I/O schemas, capability tags, permissions, budgets and memory config; sandbox custom tools so user code never executes in the backend process; agent registry backed by persistence; conversational `AGENT_CREATION`, `AGENT_MODIFICATION`, `AGENT_EXECUTION`, `AGENT_REGISTRY_QUERY` wired to real operations.
- **Intent coverage complete:** `DASHBOARD_MODIFICATION` and all `AGENT_*` intents move from capability notices to real curated/validated actions.

### 5.3 Status and test pass (complete)

All six subgoals were built and tested incrementally:

| Subgoal | Delivered | Tests |
|---|---|---|
| A | `dashboards/{schemas,builder,validator}.py` | `test_dashboard_contracts.py` (6) |
| B | `dashboards/{repository,service,routes}.py` + app wiring | `test_dashboard_api.py` (2) |
| C | `agent_builder/{schemas,repository,service,routes}.py` + `/agent-templates` | `test_agent_builder_api.py` (3) |
| D | `tools.py`, shared `research/execution.py`, `runtime.py`, execution history/routes | `test_agent_execution.py` (4) |
| E | `workspace/{actions,action_schemas}.py`, intent priority, chat response actions | `test_m3_chat_actions.py` (3), updated `test_workspace_api.py` |
| F | `DashboardsPanel.tsx`, `AgentsPanel.tsx`, four-tab `WorkspacePage`, CSS, docs | `DashboardsPanel.test.tsx` (3), `AgentsPanel.test.tsx` (3), `M3Workspace.test.tsx` (2), `api.test.ts` (+2), updated `WorkspacePage.test.tsx` |

Final verification: **227 backend tests, 78 frontend tests**; `make test`,
`make typecheck`, `make lint`, `make build` pass. Details in `DEVELOPMENT.md`
and `ARCHITECTURE.md` §20.

### 5.4 Acceptance criteria (verified)
Schema validation rejects unknown widgets, unverified/unbound claims and
cross-tenant runs; partial edits preserve unaffected sections; rollback
restores exact prior dashboard/agent versions; user agents cannot exceed
registry budget/permission caps; fail-closed tool proxies, timeouts and
isolation enforced by tests; tenant isolation on every agent/dashboard route;
all `DASHBOARD_MODIFICATION` and `AGENT_*` chat intents perform real validated
actions or report honestly why no change occurred.

---

## 6. Milestone 4 — Production Hardening & Evaluation (In progress)

### 6.1 Goal
Move from single-instance MVP to a reliable, secure, observable deployment and validate quality with real users.

### 6.2 Status

- **Completed (Subgoals A–F):**
  - **A — Shared metadata & Alembic migrations:** `infrastructure/metadata.py` (23 tables), additive revisions `0001_baseline`, `0002_hardening`, and `PGVECTOR_ENABLED`-gated `0003_pgvector`.
  - **B — Append-only audit logs:** `backend/app/audit/` with recursive key + inline secret redaction and salted IP hashing.
  - **C — RBAC, approvals & JWT rotation:** `role`/`approval_status`, opt-in `REQUIRE_APPROVAL`, `AUTH_PREVIOUS_SECRETS`, `/admin/*` routes and `scripts/make_admin.py`.
  - **D — Rate limiting:** sliding-window memory/Redis Lua limiter with `429 Retry-After` and audit events.
  - **E — Durable Redis workers:** `backend/app/workers/` Redis Streams consumer group queue, stale-lease recovery, graceful task draining, SSE notifications and `docker-compose.yml` (`postgres`, `redis`, `backend`, `worker`, `frontend`).
  - **F — Observability & ops:** `/readyz`, admin-gated `/metrics`, `run_metrics` stage telemetry (honest `cost_basis`), `JSON_LOGS` redacted JSON logging, `CORS_ORIGINS`, SQL `COUNT(*)` in `/admin/usage`, `docs/operations.md` and 5 runbooks.
  - Verification: **254 backend tests, 78 frontend tests**; `typecheck`, `lint`, `build` pass.
- **Remaining (Subgoals G–J):**
  - **G:** prompt-injection defenses on retrieved sources.
  - **H:** run comparison (`FR-16`).
  - **I:** labelled evaluation dataset, blind baseline vs generic assistants, and pilot user trials.
  - **J:** isolated sandbox for user-authored executable tools.

### 6.3 Acceptance criteria
Clean PostgreSQL migration path; no lost in-flight jobs on restart; rate limits and audit events verified under load; evaluation metrics reported with honest partial/no-evidence rates; pilot feedback incorporated with regression tests.

---

## 7. Requirement & PRD traceability matrix

| PRD Phase / Requirement | Milestone | Status |
|---|---|---|
| Phase 0 — Foundations & source feasibility | M0 | Completed |
| Phase 1 — Intake, statistics, claim extraction | M0 | Completed |
| Phase 2 — Verification, grading, competitor agent | M0 | Completed |
| Phase 3 — Customer voice themes | M0 | Completed |
| Phase 4 — Assessment, report, PDF, accounts, `/briefs` UI | M0 | Completed |
| FR-01–FR-15, FR-17–FR-22; NFR-01–NFR-15 | M0 | Completed |
| Conversational workspace, bounded memory, intent routing | M1 | Completed (`e925b3f`) |
| FR-16 — Run comparison | M4-H / M5-B | Completed |
| Phase 5 — History & run comparison | M4 | Planned |
| Phase 6 — Labelled evaluation & pilot trials | M4 | Planned |
| Structured research plans, orchestration, SSE, research memory | M2 | Completed (`771fdcd`) |
| Dynamic dashboards, persistent agent builder, vetted/sandboxed tools | M3 | Completed |
| Alembic/Postgres/pgvector, Redis workers, rate limiting, audit logs, RBAC, observability | M4-A–F | Completed |
| Prompt-injection screening & FR-16 run comparison | M4-G–H | Completed |
| Evaluation/pilot trials & isolated user-tool sandbox | M4-I–J | Planned |

---

## 8. Economic viability & national mission alignment

| Research Cost Savings | Startup & MSME Protection |
|---|---|
| • **70–85% Faster Feasibility Research**<br>• **Saves ₹1.5–₹8 Lakh per market study** by replacing 2–6 weeks of manual research and consultant time with automated, cited reports. | • **25–35% Reduction in Failed Product Bets**<br>• **Protects ₹15–₹50 Lakh per avoided wrong launch** by validating demand, pricing and competition before committing capital. |

| Decision & Compliance Safety | Import Substitution |
|---|---|
| • **90%+ Claims Source-Linked & Verified**<br>• **Early detection of regulatory and evidence gaps** avoids ₹25 Lakh–₹2 Cr in post-launch compliance and rework losses. | • **100% Indigenous Research Platform**<br>• **60–80% Forex savings** versus foreign market-intelligence subscriptions and overseas research consultants. |

**National mission alignment:** Startup India · Digital India · MSME · Aatmanirbhar Bharat.
*Figures are illustrative commercial projections only — not measured results. Per `PRD.md`, this is currently an academic project with no claimed market-size, revenue, or cost-savings outcomes until validated through pilot user studies and before/after benchmarks.*

---

## 9. Feasibility summary & key risks

| Dimension | Rating | Summary |
|---|---|---|
| Technical | **High** | Proven stack, deterministic verification, validated schemas, offline-safe defaults, 305 backend/frontend tests passing at M3. Production DB/queue remain for M4. |
| Operational | **Medium–High** | Clear confirmation-gated workflow, auth/tenant safety, honest failure states; needs monitoring, durable workers, backups and support processes. |
| Fleet Compatibility | **Medium–High** | Built-in and persistent declarative agents with vetted tools are live; arbitrary user-code tools and horizontal scaling come in M4. |
| Commercial Viability | **Medium–High** | Real pain point and evidence-first differentiation with bounded costs; needs billing, privacy/legal readiness and user validation. |

| # | Risk | Mitigation |
|---|---|---|
| 1 | LLM hallucination or invalid structured output | Strict Pydantic validation, deterministic fallbacks, verified-claim-only assessments, explicit no-evidence states |
| 2 | External API failures or rising costs (Tavily/NVIDIA) | Offline default, per-agent budgets/timeouts, retries, partial-run handling, usage monitoring |
| 3 | Prompt injection / untrusted source content | Treat retrieved text as data, fence excerpts, never execute user content, enforce tool permissions and input validation |
| 4 | Scaling and durability limits (SQLite, in-process tasks) | PostgreSQL, Alembic migrations, Redis-backed workers/queue, horizontal app instances |
| 5 | Low commercial trust or adoption | Auditable citations and evidence grades, clear disclaimers, human confirmation gates, early user validation |

---

## 10. Development commands & standards

```bash
make install          # install frontend + backend dependencies from lockfiles
make dev              # run local frontend + backend
make backend-install
make backend-dev
make live-run         # full research run using configured providers
make live-run-offline # deterministic offline run, no network
make test             # frontend vitest + backend pytest (offline)
make typecheck        # tsc --noEmit
make lint             # eslint
make build            # vite production build
```

**Non-negotiable engineering rules:** no fake functionality or hardcoded AI answers; no fabricated findings; no frontend-only features without backend integration; validate all LLM structured output; async long-running research with meaningful progress, errors and retries; never expose provider secrets; don't modify unrelated functionality; ask before destructive migrations, removing functionality, changing architectural foundations, or adding expensive external services.
