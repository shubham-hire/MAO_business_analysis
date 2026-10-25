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
| FR-08 | Parallel research | Market and competitor tasks | Independent tasks run concurrently and one failure does not erase the other result | Implemented |
| FR-09 | Claim extraction | Stored source snapshots | Claims contain text, subject, attribute, source ID and optional numeric metadata | Implemented |
| FR-10 | Evidence verification | Claims and source text | Evidence is classified as exact, fuzzy or missing; claims are verified, unsupported or unchecked | Implemented in deterministic verification |
| FR-11 | Source provenance | Source metadata and excerpts | Each claim links to its source and publisher/independence group | Implemented |
| FR-12 | Run history | Run ID and owner identity | Users can retrieve only their own runs and view stage events | Implemented in the current API slice |
| FR-13 | Partial-result handling | Provider or stage failure | The system preserves usable results and marks the run partial instead of fabricating evidence | Implemented |
| FR-14 | Assessment | Verified claims | Seven feasibility dimensions receive ratings and recommendations | Planned; roll-up rules are not implemented yet |
| FR-15 | Report generation | Completed assessment | A report and evidence explorer are generated | Planned |
| FR-16 | Run comparison | Two run snapshots | Changed claims, figures and ratings are displayed | Planned |

### Functional workflow

```text
Submit intake
    -> Validate input
    -> Propose market definition
    -> User confirms market definition
    -> Run market and competitor research
    -> Store source snapshots
    -> Extract claims
    -> Verify evidence
    -> Build assessment
    -> Generate report
```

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
- product-intake form;
- market-definition confirmation screen;
- run dashboard;
- run status and progress display;
- competitor observation cards;
- warnings and partial-result states;
- evidence and source views in the planned report experience.

The frontend communicates with the backend through JSON APIs. It does not call Tavily or NVIDIA directly.

### 4.2 REST API interface

Current control-plane endpoints include:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/healthz` | Health check |
| GET | `/runs` | List runs belonging to the current user |
| POST | `/runs` | Create a new run from validated product intake |
| GET | `/runs/{id}` | Retrieve run status and results |
| POST | `/runs/{id}/market-definition` | Confirm or edit market definition |
| GET | `/runs/{id}/events` | Retrieve structured run events |

The API uses JSON request and response bodies. Pydantic models validate the data, and field aliases support camelCase responses for the frontend.

### 4.3 Authentication and ownership interface

The current development implementation uses the `X-User-ID` request header. The default development identity is `demo-user`.

The production interface is intended to use token-based authentication with user and administrator roles. Every run retrieval and mutation must check ownership.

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

An `AgentResult` can contain sources, claims, competitor observations, coverage information, usage statistics, warnings and an error code. This makes failures inspectable and allows the pipeline to combine successful and partial stage results.

### 4.7 Storage interface

The current slice uses an in-memory repository for local development. The planned production interface is a persistent database storing:

- users;
- runs;
- immutable run snapshots;
- sources;
- claims;
- evidence records;
- stage results;
- events;
- assessment and report artifacts.

## 5. Scope limitation

The current implementation provides the research control plane, bounded agents, source snapshots, claim extraction and deterministic evidence verification. The assessment roll-up, PDF report, run comparison and production authentication interfaces remain planned work.
