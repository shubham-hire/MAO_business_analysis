
# Market Feasibility Intelligence

Evidence-first market research for founders, product managers and analysts.

The repository contains a responsive public landing page and the authenticated application foundation. The landing page is implemented as a React view. Its primary CTA opens the briefs workspace, which combines brief intake, the market-definition confirmation flow, report and evidence tabs, and the agent trace in one dashboard.

## Requirements

- Node.js `22.23.3` (see `frontend/.nvmrc`)
- npm 10+
- Python `3.11.2` (see `.python-version`)

## Setup

```bash
make install
```

## Run locally

```bash
make dev
```

Open the Vite URL shown in the terminal, usually `http://localhost:5173`.

Without `VITE_API_BASE_URL` the workspace is fixture-backed through an API adapter (`src/features/runs/api.ts`), including loaded, partial-result, empty, loading and request-error states. With it set, the same components use the FastAPI endpoints.

The public landing page is the default view at `/`. Choose **Open application** or **Start a research run** to enter the conversational product workspace at `/workspace` (projects, saved product profiles, persisted conversations). The evidence-first Briefs flow remains available at `/briefs` and is linked from the workspace sidebar and project overview. The product shell brand link returns to the landing page.

## Backend setup

The backend is a FastAPI run-control plane. It owns intake validation, deterministic market-definition proposals, ownership-scoped run retrieval, confirmation state transitions, structured run events and evidence artifacts. It remains offline by default. An optional Tavily source provider can collect live search results when explicitly enabled.

```bash
make backend-install
cp backend/.env.example backend/.env
make backend-dev
```

The API runs at `http://localhost:8000`. To execute one full research run against the configured providers (or offline) and print the results to the terminal:

```bash
make live-run          # uses backend/.env providers
make live-run-offline  # deterministic providers, no network
```

Useful endpoints:

```text
GET   /healthz
POST  /auth/register
POST  /auth/login
GET   /runs
POST  /runs
GET   /runs/{id}
POST  /runs/{id}/market-definition
GET   /runs/{id}/events
GET   /runs/{id}/report
GET   /runs/{id}/export        # PDF download
POST  /runs/{id}/retry         # re-queue a partial or failed run
POST  /runs/{id}/refinements   # record a user refinement event on the run
```

### Project-linked research (Milestone 2)

The authenticated `/workspace` now has an **Overview / Research** tab switch. Asking the assistant to research a product creates a project- and conversation-linked draft run and returns `researchRun` on `ChatResponse`; an incomplete product profile returns a system notice listing the missing fields instead. Confirm the proposed market definition in the Research tab (or via the API below) to run a validated seven-task, dependency-aware plan with live SSE events, cancellation, retry and cited research memory in follow-up chat answers.

```text
POST   /projects/{project_id}/research                     create a draft with proposed market + validated plan
GET    /projects/{project_id}/research                     list project-linked runs
GET    /projects/{project_id}/research/{run_id}            run detail, tasks, plan and report
POST   /projects/{project_id}/research/{run_id}/confirm    confirm & queue orchestration
POST   /projects/{project_id}/research/{run_id}/cancel     cancel an active or awaiting run
POST   /projects/{project_id}/research/{run_id}/retry      re-queue a partial/failed run
GET    /projects/{project_id}/research/{run_id}/report     cited report artifact
GET    /projects/{project_id}/research/{run_id}/events?after=   cursor event page
GET    /projects/{project_id}/research/{run_id}/events/stream   SSE (Last-Event-ID / after)
```

All research routes require a bearer token and enforce project/user isolation (`404` for foreign projects or runs); incomplete profiles return `422 research_profile_incomplete` with `details.missingFields`. The Research panel streams events with a polling fallback, while the fixture frontend adapter stays preview-only and never fabricates research runs.

### Dynamic dashboards and persistent agents (Milestone 3)

The `/workspace` tabs are now **Overview / Research / Dashboard / Agents**. Ask the assistant to "Create a dashboard", add notes, rename, refresh or restore a version, or use the Dashboard tab directly. Each project has one structured dashboard with immutable versions and exact rollback; every fact widget binds to a project-linked terminal run and verified source-linked evidence. No LLM-generated frontend code or HTML is rendered.

Persistent user agents are versioned, declarative configurations of the seven vetted research templates, scoped to the user's organization and reusable across projects. Tool access is limited to a fixed vetted registry enforced by fail-closed permission proxies; user code is never executed in the backend process. Conversational `DASHBOARD_MODIFICATION` and `AGENT_*` intents perform validated operations and report honestly when a request cannot be interpreted safely.

```text
GET    /projects/{project_id}/dashboard                          current dashboard + frozen view + history
POST   /projects/{project_id}/dashboard                          create baseline from latest/selected run
POST   /projects/{project_id}/dashboard/edits                    transactional typed partial edit -> new version
POST   /projects/{project_id}/dashboard/rollback                 restore a prior version as a new version
GET    /projects/{project_id}/dashboard/versions/{n}             exact prior version
GET    /projects/{project_id}/agent-templates                    vetted built-in presets
GET    /projects/{project_id}/agents                             list user agents
POST   /projects/{project_id}/agents                             create agent (version 1)
GET    /projects/{project_id}/agents/{key}                       detail + version history
POST   /projects/{project_id}/agents/{key}/versions              create a new immutable version
POST   /projects/{project_id}/agents/{key}/rollback              restore a prior version as a new version
POST   /projects/{project_id}/agents/{key}/execute               queue a bounded execution (202)
GET    /projects/{project_id}/agent-executions                   execution history
GET    /projects/{project_id}/agent-executions/{id}              status, events, artifacts, tool audit
POST   /projects/{project_id}/agent-executions/{id}/cancel      cancel a queued/running execution
```

All routes require a bearer token and `404` on foreign projects, dashboards, agents or executions; stale versions return `409 ..._version_conflict`, invalid bindings/edits return `422`, and policy/permission violations return `422 agent_policy_violation`.

### Production hardening & operations (Milestone 4, Subgoals A–F)

The backend now includes shared SQLAlchemy metadata with additive Alembic migrations (`backend/migrations/`), append-only secret-redacted audit logs (`backend/app/audit/`), RBAC with opt-in approval (`REQUIRE_APPROVAL`) and JWT rotation (`AUTH_PREVIOUS_SECRETS`), sliding-window rate limiting (`backend/app/security/rate_limit.py`), optional durable Redis Streams workers (`WORKER_MODE=redis`, `python -m app.worker`), and observability endpoints (`/readyz`, admin-gated `/metrics`, per-stage `run_metrics`). See [`docs/operations.md`](./docs/operations.md) and [`docs/runbooks/`](./docs/runbooks/) for deployment, backup, secret rotation and tuning guides.

```text
GET   /readyz                         database + Redis readiness probe
GET   /metrics                        Prometheus metrics (admin)
GET   /admin/users                    list accounts (admin)
POST  /admin/users/{id}/approval      approve/reject user (admin)
GET   /admin/audit-logs               filtered audit log query (admin)
GET   /admin/usage                    account, run and audit counts (admin)
GET   /admin/health                   dependency and worker-mode summary (admin)
GET   /projects/{id}/audit-logs       project-scoped audit events (owner)
```

`docker compose up --build` now runs PostgreSQL 16, Redis 7, `backend` (running `alembic upgrade head` on startup), `worker`, and `frontend`. `PGVECTOR_ENABLED=true` opts into creating the `evidence_embeddings` table on PostgreSQL; stock `postgres:16-alpine` skips it safely.

Every run route requires a bearer token from `/auth/register` or `/auth/login` (JWT, signed with `AUTH_SECRET`, 24-hour default expiry via `AUTH_TOKEN_HOURS`). Set `AUTH_SECRET` to a long random value outside local development; if it is unset, the backend generates an ephemeral per-process secret and sessions reset on restart. Runs are owned by the authenticated user id; there is no header fallback. When the frontend has `VITE_API_BASE_URL` set, the workspace gates on sign-in and attaches the token automatically.

Creating a brief proposes a market definition and stops at `awaiting_market_confirmation`; research is queued only after the definition is confirmed from the brief canvas. Refinements submitted from the trace panel are stored as `run.refinement` events on the run and replayed by `GET /runs/{id}/events`.

Runs are held in memory by default. To persist them, set `DATABASE_URL` in `backend/.env` to a SQLAlchemy URL, for example `sqlite:///./runs.db`; runs are stored as snapshot rows with a separate event table for the live-update cursor.

Keep `SOURCE_PROVIDER=offline` for deterministic local development. To enable Tavily, set these values in `backend/.env`:

```env
SOURCE_PROVIDER=tavily
TAVILY_API_KEY=your-server-side-key
TAVILY_SEARCH_DEPTH=advanced
TAVILY_MAX_RESULTS=5
TAVILY_MAX_QUERIES_PER_STAGE=2
TAVILY_INCLUDE_RAW_CONTENT=true
MARKET_AGENT_MAX_ITERATIONS=2
MARKET_AGENT_MAX_QUERIES=4
MARKET_AGENT_MAX_MODEL_CALLS=4
MARKET_AGENT_MAX_SOURCES=10
MARKET_AGENT_TIMEOUT_SECONDS=120
LLM_PROVIDER=nvidia
NVIDIA_API_KEY=your-server-side-key
NVIDIA_MODEL=nvidia/nemotron-3.5-bolt-e4b
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1
```

The Tavily and NVIDIA keys are server-side only and must never be placed in `frontend/.env`. Three research agents run concurrently — market statistics, competitor research and customer voice — each using NVIDIA for bounded planning and coverage review, Tavily for raw source snapshots, and leaving deterministic Python as the final evidence verifier. The customer voice agent groups public feedback into themes with honest sample accounting: the mention count of a theme is verified against stored source text, and themes are refused when the retained sample is below three sources or a theme has fewer than two verified mentions. Each agent is limited to two research rounds, four queries, four model attempts, ten retained sources and 120 seconds (`CUSTOMER_AGENT_*` env vars mirror the `MARKET_AGENT_*` ones). Competitor observations distinguish user-listed competitors from discovered alternatives and keep unpublished pricing as unknown. When NVIDIA is unavailable, the pipeline falls back to deterministic query, claim and theme extraction. A provider failure produces a partial run with a warning; it does not fabricate evidence.

After evidence verification, a deterministic assessment stage rates seven feasibility dimensions from verified claims only and a report stage assembles a cited decision-support artifact; both are pure Python rules and never call a model. A run whose stages all finish cleanly reaches `completed`; any stage that finishes partial or failed keeps the run `partial` while the report still carries the ratings, citations, data gaps and warnings.

To point the frontend at the backend instead of local fixtures:

```bash
cp frontend/.env.example frontend/.env
```

Then run the frontend and backend together. When `VITE_API_BASE_URL` is present, the dashboard and new-run flow use the FastAPI endpoints. Without it, the frontend stays fixture-backed for offline UI development.

## Checks

```bash
make test
make typecheck
make lint
make build
```

The test command runs both frontend and backend suites offline. Frontend tests cover routing and auth guards, the briefs workspace and its report/evidence tabs, retry and PDF export actions, refinement persistence, the fixture API adapters and the landing page. Backend tests cover intake validation, run creation, ownership isolation, market confirmation, state transitions, event replay, adaptive market and competitor agents, concurrent failure isolation, the honest no-provider pipeline and mocked Tavily/NVIDIA provider behavior. No normal test calls the network.

## Requirement analysis

The review-ready requirement analysis is documented in [`REQUIREMENT_ANALYSIS.md`](./REQUIREMENT_ANALYSIS.md). It covers functional requirements, non-functional requirements, user/API/provider interfaces, implementation status and current scope limitations.

## Changelog

A per-milestone history of notable changes is documented in [`CHANGELOG.md`](./CHANGELOG.md).

## Docker

```bash
docker build -t market-feasibility-frontend .
docker run --rm -p 4173:4173 market-feasibility-frontend
```

Open `http://localhost:4173`.

To run the frontend and backend together:

```bash
docker compose up --build
```

Open `http://localhost:4173`; the frontend is built with the backend API at `http://localhost:8000`. Set `AUTH_SECRET` (for example in a `.env` file next to `docker-compose.yml`) so sessions stay valid across restarts; when unset, the backend uses an ephemeral secret.

## Frontend structure

```text
frontend/
  src/
    app/                 Application composition and client-side routing
    components/          Shared icons and run status badge
    features/
      auth/              Sign-in and registration
      briefs/            Brief workspace: library, canvas, report, and agent trace
      landing/           Public landing page and scoped visual system
      runs/              Run models, fixtures, API adapters and integration tests
    styles/              Design tokens and global styles
    test/                Test setup
  package.json
  package-lock.json
  .nvmrc
```

The fixture API is auto-selected when `VITE_API_BASE_URL` is unset; setting it switches `runsApi`, `runCreationApi` and `runDetailApi` to the HTTP adapters in the same module without changing components.
