# Requirement Analysis

## 1. Project overview

The project is a web-based market-feasibility intelligence platform. It accepts a product idea, researches public market and competitor evidence, verifies claims, and presents traceable results to the user.

The system is designed as a client-server application:

```text
User -> React frontend -> FastAPI backend -> Deterministic pipeline
                                             |-> Search provider
                                             |-> Language-model provider
                                             `-> Evidence and run storage
```

The analysis below is divided into the three review areas: functional requirements, non-functional requirements, and interfaces.

## 2. Functional requirements

Functional requirements describe what the system must do.

| ID | Requirement | Input | Output / acceptance criterion | Current status |
|---|---|---|---|---|
| FR-01 | Product intake | Product description, target customer, region, price range and optional competitors | The system validates the form and creates a research run | Implemented |
| FR-02 | Input validation | User-provided text and numeric values | Empty required fields, invalid prices and malformed data are rejected | Implemented |
| FR-03 | Market definition | Product intake data | The system proposes a category, included boundaries, excluded boundaries and competitor list | Implemented in the control-plane slice |
| FR-04 | Market confirmation | User edits or confirms the proposal | Research is allowed to proceed only after confirmation | Implemented |
| FR-05 | Market research | Confirmed market definition and region | Sources related to market size, growth, regional relevance and demand are collected | Implemented with offline/Tavily providers |
| FR-06 | Competitor research | User-listed and discovered competitors | Structured observations containing identity, features, positioning, pricing and regional availability | Implemented |
| FR-07 | Bounded agent execution | Agent budget configuration | Agents stop at iteration, query, model-call, source or timeout limits | Implemented |
| FR-08 | Parallel research | Market, competitor and customer-voice tasks | Three research agents run concurrently and one failure does not erase the other results | Implemented |
| FR-09 | Claim extraction | Stored source snapshots | Claims contain text, subject, attribute, source ID and optional numeric metadata | Implemented |
| FR-10 | Evidence verification | Claims and source text | Evidence is classified as exact, fuzzy or missing; claims are verified, unsupported or unchecked | Implemented in deterministic verification |
| FR-11 | Source provenance | Source metadata and excerpts | Each claim links to its source and publisher/independence group | Implemented |
| FR-12 | Run history | Run ID and owner identity | Users can retrieve only their own runs and view stage events | Implemented in the current API slice |
| FR-13 | Partial-result handling | Provider or stage failure | The system preserves usable results and marks the run partial instead of fabricating evidence | Implemented |
| FR-14 | Assessment | Verified claims | Seven feasibility dimensions receive ratings and recommendations | Implemented; ratings and roll-up are deterministic rules over verified claims only, with mandatory claim citations |
| FR-15 | Report generation | Completed assessment | A report and evidence explorer are generated | Implemented; deterministic report artifact with per-dimension sections, citations, data gaps and disclaimer, served by `GET /runs/{id}/report` and rendered in the frontend Report/Evidence tabs |
| FR-16 | Run comparison | Two run snapshots | Changed claims, figures and ratings are displayed | Planned |
| FR-17 | Customer voice research | Confirmed market definition | Public feedback sources are collected concurrently with the other agents and grouped into themes with verified mention counts | Implemented; themes are refused below a 3-source sample or 2 verified mentions |
| FR-18 | User accounts | Email and password | Users register and sign in; runs are owned by the authenticated user | Implemented; JWT bearer tokens, bcrypt password hashes |
| FR-19 | Report export | Completed report artifact | The report downloads as a PDF with ratings, citations and disclaimer | Implemented; `GET /runs/{id}/export`, ReportLab rendering |
| FR-20 | Run retry | Partial or failed run | The run is re-queued with stage states reset and a fresh research attempt | Implemented; `POST /runs/{id}/retry`, restricted to partial/failed runs |
| FR-21 | Evidence grading | Verified evidence | Evidence receives grade A–D from deterministic source-domain tier rules | Implemented; A for official/academic domains, B for established publishers, C otherwise |
| FR-22 | Claim quality | Source snapshots | Claims are verbatim excerpts with numeric metadata where present, extracted by the LLM in bounded batches with deterministic fallback | Implemented |

### Functional workflow

```text
Submit intake
    -> Validate input
    -> Propose market definition
    -> User confirms market definition
    -> Run market, competitor and customer-voice research concurrently
    -> Store source snapshots
    -> Extract claims
    -> Verify evidence
    -> Build assessment (deterministic rules over verified claims)
    -> Generate report artifact with citations
```

### Milestone 2 additions

The workspace chat and Research panel now create project-linked drafts from
`NEW_RESEARCH_REQUEST` intents, validate an optional LLM plan proposal against
strict schemas and the built-in agent registry, and execute a dependency-aware
plan in parallel batches with bounded budgets, timeouts, retries, cancellation
and SSE/cursor events. `INFORMATION_QUERY` replies use bounded research memory
built from verified claims plus a deterministic source citation footer, with
quoted source excerpts fenced as untrusted data. Profile preflight returns
`422 research_profile_incomplete` with `missingFields`. Financial modelling,
regulatory review and run comparison (FR-16) remain planned for later milestones.

### Milestone 3 additions

Each project now has one validated, versioned dashboard rendered by fixed React
widgets from server-frozen, evidence-bound views; conversational partial edits
preserve untouched sections and rollback restores exact prior versions.
Persistent user agents are versioned declarative configurations of the seven
vetted research templates with permissions, budget ceilings, memory scope and
capability tags; execution uses a fixed vetted tool registry with fail-closed
permission proxies and bounded timeouts, never user-authored code. All
`DASHBOARD_MODIFICATION` and `AGENT_*` chat intents perform real validated
operations or honest no-change notices.

### Milestone 4 additions (Subgoals A–F complete; G–J remaining)

Shared SQLAlchemy metadata with additive Alembic migrations (`0001_baseline`,
`0002_hardening`, `PGVECTOR_ENABLED`-gated `0003_pgvector`), append-only
secret-redacted audit logs, RBAC with opt-in approval (`REQUIRE_APPROVAL`) and
JWT rotation, sliding-window rate limiting (memory/Redis Lua), durable Redis
Streams workers with stale-lease recovery and SSE fan-out, and observability
(`/readyz`, admin-gated `/metrics`, `run_metrics`, redacted JSON logs via
`JSON_LOGS`, runbooks) are implemented. Prompt-injection defenses (M4-G), run
comparison / FR-16 (M4-H), labelled evaluation and pilot trials (M4-I), and
isolated sandboxes for user-authored tools (M4-J) remain planned.

## 3. Non-functional requirements

Non-functional requirements define the quality and operating constraints of the system.

| ID | Requirement | Target / rule | Verification method |
|---|---|---|---|
| NFR-01 | Reproducibility | The project must rebuild on a clean machine using pinned runtime and lockfiles | Docker build and documented setup commands |
| NFR-02 | Determinism | Pipeline order, budgets, retries and verification rules are controlled by Python code, not by a language model | Unit and integration tests |
| NFR-03 | Traceability | Every material finding must link to a claim and supporting evidence | Schema validation and citation-coverage tests |
| NFR-04 | Data integrity | Numeric claims require value, unit, time period and region | Pydantic validation tests |
| NFR-05 | Availability of partial results | A provider failure must preserve successful stages | Orchestration failure-isolation tests |
| NFR-06 | Security | Provider API keys remain on the server and are never sent to the browser | Configuration review and frontend inspection |
| NFR-07 | Authorisation | A user can access only runs owned by that user; admin operations require admin access | API ownership tests |
| NFR-08 | Performance | Research is bounded by query, source, model-call and timeout budgets | Budget-ledger tests and timing checks |
| NFR-09 | Scalability | Market and competitor research can execute concurrently | Async orchestration design and tests |
| NFR-10 | Usability | A user can move from intake to evidence in a clear, responsive interface | Frontend component tests and usability evaluation |
| NFR-11 | Maintainability | Provider-specific code is hidden behind provider interfaces and typed schemas | Architecture review and type checking |
| NFR-12 | Portability | The application runs offline with deterministic providers for development and testing | Offline test suite |
| NFR-13 | Auditability | Run snapshots and structured events preserve what happened during a run | Event replay and snapshot tests |
| NFR-14 | Privacy | Secrets, credentials and private configuration are excluded from committed files | `.env.example`, `.gitignore` and repository review |
| NFR-15 | Cost control | Each run has explicit limits on external searches and model calls | Agent budget configuration and usage records |

## 4. Interfaces

### 4.1 User interface

The frontend provides:

- public landing page;
- sign-in and registration screens (shown when the API is configured);
- product-intake form;
- market-definition confirmation screen;
- run dashboard;
- run status and progress display;
- competitor observation cards;
- customer-voice theme summaries with mention/sample counts;
- report tab with per-dimension ratings, verified-claim citations and disclaimer;
- evidence tab listing claims with verification status and evidence records;
- warnings and partial-result states.

The frontend communicates with the backend through JSON APIs. It does not call Tavily or NVIDIA directly.

### 4.2 REST API interface

Current endpoints include:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/healthz` | Health check |
| POST | `/auth/register` | Create an account and receive a JWT |
| POST | `/auth/login` | Exchange credentials for a JWT |
| GET | `/runs` | List runs belonging to the current user |
| POST | `/runs` | Create a new run from validated product intake |
| GET | `/runs/{id}` | Retrieve run status, artifacts, assessment and report availability |
| POST | `/runs/{id}/market-definition` | Confirm or edit market definition (starts the pipeline) |
| GET | `/runs/{id}/events` | Retrieve structured run events with an `after` cursor |
| GET | `/runs/{id}/report` | Retrieve the report artifact for the run |
| GET | `/runs/{id}/export` | Download the report as a PDF |
| POST | `/runs/{id}/retry` | Re-queue a partial or failed run for a fresh attempt |
| GET/POST/PATCH | `/projects/...` | Workspace projects, profiles, conversations, chat |
| GET/POST | `/projects/{id}/research/...` | Project-linked research runs, confirm/cancel/retry, events & SSE |
| GET/POST | `/projects/{id}/dashboard/...` | Versioned evidence-bound dashboard, partial edits, rollback |
| GET/POST | `/projects/{id}/agents/...` | Persistent declarative agents, versions, execution & audit |
| GET/POST | `/admin/...` | Admin user approvals, audit logs, usage & health |
| GET | `/readyz`, `/metrics` | Readiness probe and admin-gated Prometheus metrics |

The API uses JSON request and response bodies. Pydantic models validate the data, and field aliases support camelCase responses for the frontend.

### 4.3 Authentication and ownership interface

Run routes require a bearer token from `/auth/register` or `/auth/login`. Tokens are HS256 JWTs signed with `AUTH_SECRET` (24-hour default expiry via `AUTH_TOKEN_HOURS`); passwords are hashed with bcrypt and stored in the memory or SQLite user store. The token subject is the user id used as the run `owner_id`, so every run read and mutation is ownership-scoped. There is no header fallback. When the frontend has `VITE_API_BASE_URL` set, the workspace gates on sign-in and attaches the token automatically; fixture mode stays open for offline UI development.

### 4.4 Search-provider interface

The source-provider abstraction allows either:

- an offline provider for deterministic development and tests;
- Tavily for live public web search.

The provider returns source snapshots containing:

```text
source ID, title, URL, publisher, retrieval date,
publication date, content hash, stored text/excerpt and provider name
```

### 4.5 Language-model interface

The language-model adapter is used only for bounded tasks such as:

- query planning;
- coverage review;
- structured claim extraction.

The provider receives a prompt, user content, an output schema and a maximum attempt count. The orchestrator—not the model—controls stage order, budgets and failure states.

### 4.6 Internal pipeline interface

Agents communicate using typed Python contracts:

```text
AgentContext + AgentBudget -> AgentResult
```

An `AgentResult` can contain sources, claims, competitor observations, customer-voice themes, coverage information, usage statistics, warnings and an error code. The bounded-loop machinery shared by the research agents lives in `ResearchAgentBase`; domain agents implement their own prompts, coverage dimensions and result rules. This makes failures inspectable and allows the pipeline to combine successful and partial stage results.

### 4.7 Storage interface

`DATABASE_URL` selects the implementation behind the `RunRepository` protocol: `memory` (the default) keeps runs in-process for tests and offline development; a SQLAlchemy URL (for example `sqlite:///./runs.db`) stores each run as a JSON snapshot row plus a separate indexed event table for the live-update cursor. The same schema maps to PostgreSQL/Supabase later. Users are stored in the matching memory or SQLite user store. Persistent snapshots carry sources, claims, evidence records, stage results, events, competitor observations, customer-voice themes, the assessment artifact and the report artifact.

## 5. Scope limitation

The current implementation provides the research control plane, three concurrent bounded agents (market statistics, competitor research, customer voice), source snapshots, LLM batched claim extraction with deterministic fallback, deterministic evidence verification with A–D domain-tier grades, hybrid claim classification and the deterministic assessment and report stages, PDF export, run retry, JWT authentication and SQLite persistence. Run comparison, administrator tools and the PostgreSQL/Supabase migration remain planned work. A per-change history is kept in [`CHANGELOG.md`](./CHANGELOG.md).
