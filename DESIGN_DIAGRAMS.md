# System Design Diagrams

**Project:** Market Feasibility Intelligence  
**Notation:** Mermaid  
**Scope:** The diagrams describe the current FastAPI/React implementation: three concurrent research agents, deterministic claim verification, assessment and report stages, JWT authentication and SQLite persistence behind the `RunRepository` protocol. Per-change history is kept in [`CHANGELOG.md`](./CHANGELOG.md).

## 1. Use-case diagram

```mermaid
flowchart LR
    Founder([Founder / Product Manager / Analyst])
    Admin([Administrator])
    Tavily([Tavily Search Provider])
    NVIDIA([NVIDIA LLM Provider])
    System((Market Feasibility
    Intelligence))

    Founder --> U1[Register / sign in]
    Founder --> U2[Create research run]
    Founder --> U3[Review and confirm market definition]
    Founder --> U4[Monitor run progress]
    Founder --> U5[View sources, claims and evidence]
    Founder --> U6[Compare previous runs]
    Admin --> U7[Approve users]
    Admin --> U8[View usage and cost]
    System -. includes .-> U1
    System -. includes .-> U2
    System -. includes .-> U3
    System -. includes .-> U4
    System -. includes .-> U5
    System -. includes .-> U6
    System -. includes .-> U7
    System -. includes .-> U8
    U2 -->|bounded research requests| Tavily
    U2 -->|optional structured planning/extraction| NVIDIA
```

## 2. Component / deployment view

```mermaid
flowchart TB
    Browser[React + Vite Web Client]
    Auth[JWT bearer token
    login / register screens]
    API[FastAPI API Server]
    Service[RunService
    validation, ownership, state transitions]
    Runner[RunRunner
    background execution]
    Pipeline[DeterministicPipeline]
    Market[MarketResearchAgent]
    Competitor[CompetitorResearchAgent]
    Voice[CustomerVoiceAgent
    themes with verified mention counts]
    Claims[ClaimExtractionAgent]
    Verify[Deterministic Evidence Verification]
    Assess[Deterministic Assessment
    seven feasibility dimensions]
    Report[Deterministic Report Assembly]
    Source[SourceProvider adapter]
    LLM[LLMProvider adapter]
    Repo[(RunRepository protocol:
    memory or SQLite snapshots + events)]
    Users[(User store:
    memory or SQLite)]
    Search[(Tavily API)]
    Model[(NVIDIA API / future local model)]

    Browser -->|HTTP JSON + Bearer token| API
    Browser --> Auth
    Auth --> Users
    API --> Service
    API --> Runner
    Service --> Repo
    Runner --> Pipeline
    Pipeline --> Market
    Pipeline --> Competitor
    Pipeline --> Voice
    Pipeline --> Claims
    Pipeline --> Verify
    Pipeline --> Assess
    Pipeline --> Report
    Market --> Source
    Competitor --> Source
    Voice --> Source
    Market --> LLM
    Competitor --> LLM
    Voice --> LLM
    Claims --> LLM
    Source --> Search
    LLM --> Model
    Pipeline --> Repo
    API -->|run summaries, details, events, reports| Browser
```

## 3. Class diagram — run control and pipeline

```mermaid
classDiagram
    class RunService {
      +create_run(intake, user_id) RunSummary
      +list_runs(user_id) list~RunSummary~
      +get_run(run_id, user_id) RunDetail
      +get_report(run_id, user_id) ReportArtifact
      +confirm_market_definition(run_id, user_id, definition) RunSummary
    }
    class RunRunner {
      +run(run_id, user_id) None
    }
    class DeterministicPipeline {
      +run(run: RunSnapshot) PipelineResult
    }
    class RunRepository {
      <<protocol>>
      +create(run)
      +get(run_id, owner_id)
      +list(owner_id)
      +save(run)
      +events(run_id, owner_id, after)
    }
    class AuthService {
      +register(email, password) AuthSession
      +login(email, password) AuthSession
      +issue_token(user_id) str
      +verify_token(token) str
    }
    class ResearchAgentBase {
      <<shared loop machinery>>
      #call_llm(...)
      #collect(...)
    }
    class AgentTask {
      <<protocol>>
      +run(context, budget) AgentResult
    }
    class MarketResearchAgent
    class CompetitorResearchAgent
    class CustomerVoiceAgent
    class ClaimExtractionAgent
    class SourceProvider {
      <<protocol>>
      +search(query) list~SourceSnapshot~
    }
    class LLMProvider {
      <<protocol>>
      +generate_structured(prompt, schema) BaseModel
    }
    class RunSnapshot {
      +run_id: str
      +owner_id: str
      +state: RunState
      +intake: ProductIntake
      +market_definition: MarketDefinitionProposal
      +assessment: AssessmentArtifact
      +report: ReportArtifact
      +voice_themes: list
    }
    class PipelineResult {
      +outcome: completed|partial|failed
      +sources: list
      +claims: list
      +evidence: list
      +observations: list
      +voice_themes: list
      +assessment: AssessmentArtifact
      +report: ReportArtifact
      +warnings: list
    }

    AgentTask <|.. MarketResearchAgent
    AgentTask <|.. CompetitorResearchAgent
    AgentTask <|.. CustomerVoiceAgent
    AgentTask <|.. ClaimExtractionAgent
    ResearchAgentBase <|-- MarketResearchAgent
    ResearchAgentBase <|-- CompetitorResearchAgent
    ResearchAgentBase <|-- CustomerVoiceAgent
    RunService --> RunSnapshot : creates/updates
    RunService --> RunRepository
    RunRunner --> RunService
    RunRunner --> DeterministicPipeline
    DeterministicPipeline --> AgentTask
    DeterministicPipeline --> PipelineResult
    MarketResearchAgent --> SourceProvider
    CompetitorResearchAgent --> SourceProvider
    CustomerVoiceAgent --> SourceProvider
    MarketResearchAgent --> LLMProvider
    CompetitorResearchAgent --> LLMProvider
    CustomerVoiceAgent --> LLMProvider
    ClaimExtractionAgent --> LLMProvider
```

The assessment (`assess_feasibility`) and report (`generate_report`) stages are pure functions over the pipeline artifacts — no LLM, no budget — and are invoked directly by `DeterministicPipeline` after evidence verification.

## 4. Sequence diagram — create, confirm and execute a run

```mermaid
sequenceDiagram
    actor User
    participant UI as React Client
    participant API as FastAPI
    participant Auth as AuthService
    participant Service as RunService
    participant Runner as RunRunner
    participant Pipeline as DeterministicPipeline
    participant Search as SourceProvider
    participant Store as Run Repository

    User->>UI: Enter product, customer, region and price range
    UI->>API: POST /auth/register or /auth/login
    API->>Auth: verify credentials, issue JWT
    API-->>UI: token (attached as bearer by the frontend)
    User->>UI: Enter product, customer, region and price range
    UI->>API: POST /runs (Bearer token)
    API->>Service: validate intake + create draft
    Service->>Store: persist run
    Store-->>Service: run snapshot
    Service-->>API: proposed market definition
    API-->>UI: 201 RunSummary (awaiting confirmation)
    User->>UI: Confirm/edit market definition
    UI->>API: POST /runs/{id}/market-definition
    API->>Service: confirm definition and transition to queued
    Service->>Store: record state/event
    API->>Runner: schedule background run
    API-->>UI: 202 RunSummary
    Runner->>Pipeline: run(snapshot)
    par Market research
        Pipeline->>Search: bounded queries
        Search-->>Pipeline: source snapshots
    and Competitor research
        Pipeline->>Search: bounded queries
        Search-->>Pipeline: competitor sources + observations
    and Customer voice research
        Pipeline->>Search: feedback queries
        Search-->>Pipeline: voice sources + verified themes
    end
    Pipeline->>Pipeline: extract claims
    Pipeline->>Pipeline: verify excerpts and metadata
    Pipeline->>Pipeline: assess seven dimensions (rules over verified claims)
    Pipeline->>Pipeline: assemble report artifact with citations
    Pipeline->>Store: save artifacts + stage events (assessment.ready, report.ready)
    UI->>API: GET /runs/{id}/events
    API-->>UI: replayable progress events
    UI->>API: GET /runs/{id}/report
    API-->>UI: report artifact
    Pipeline-->>Runner: completed or partial result
    Runner->>Store: persist final run state
```

## 5. Activity / pipeline diagram

```mermaid
flowchart TD
    A([Start]) --> B[Validate product intake]
    B --> C[Propose market definition and competitors]
    C --> D{User confirms definition?}
    D -- No --> C
    D -- Yes --> E[Queue run]
    E --> F{{Run market, competitor and customer-voice agents concurrently}}
    F --> G[Normalize and deduplicate sources]
    G --> H{Any sources available?}
    H -- Yes --> I[Extract structured claims]
    H -- No --> J[Skip claim extraction and add warning]
    I --> K{Any claims available?}
    K -- Yes --> L[Verify excerpts and claim metadata]
    K -- No --> M[Skip evidence verification and add warning]
    L --> N[Assess seven feasibility dimensions from verified claims]
    M --> N
    J --> N
    N --> O[Assemble report artifact with citations]
    O --> P[Store immutable snapshot]
    P --> Q([Publish final state and events])
```

## 6. State-machine diagram — run lifecycle

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> AWAITING_MARKET_CONFIRMATION : intake accepted
    AWAITING_MARKET_CONFIRMATION --> QUEUED : market confirmed
    QUEUED --> RUNNING : runner starts
    RUNNING --> COMPLETED : all required stages succeed
    RUNNING --> PARTIAL : usable result with warning
    RUNNING --> FAILED : unrecoverable failure
    RUNNING --> CANCELLED : user/system cancellation
    PARTIAL --> QUEUED : retry or rerun
    FAILED --> QUEUED : retry allowed
    COMPLETED --> [*]
    CANCELLED --> [*]
```

## 7. Data-flow diagram — context (Level 0)

```mermaid
flowchart LR
    User[User] -->|intake, confirmation, queries| P0((Market Feasibility
    Intelligence System))
    Admin[Administrator] -->|approval and usage requests| P0
    P0 -->|run status, reports, evidence| User
    P0 -->|user and cost information| Admin
    P0 -->|search queries| Search[Tavily / public sources]
    Search -->|source pages and metadata| P0
    P0 -->|structured prompts| Model[NVIDIA / LLM provider]
    Model -->|bounded structured output| P0
```

## 8. Data-flow diagram — Level 1

```mermaid
flowchart TB
    U[User] --> P1[1. Account and request handling]
    A[Administrator] --> P1
    P1 --> D1[(Users / roles)]
    P1 --> P2[2. Run intake and market confirmation]
    P2 --> D2[(Run snapshots)]
    P2 --> P3[3. Orchestrate research stages]
    P3 --> P4[4. Collect market and competitor sources]
    P4 <--> E1[External search provider]
    P4 <--> E2[External LLM provider]
    P4 --> D3[(Source snapshots)]
    D3 --> P5[5. Extract and verify claims]
    P5 <--> E2
    P5 --> D4[(Claims and evidence)]
    D2 --> P6[6. Progress, report and comparison API]
    D3 --> P6
    D4 --> P6
    P6 --> U
    P6 --> A
    P3 --> D5[(Run events / audit trail)]
    D5 --> P6
```

## 9. Core data model / ER diagram

```mermaid
erDiagram
    USER ||--o{ RUN : owns
    RUN ||--|| INTAKE_SNAPSHOT : contains
    RUN ||--|| MARKET_DEFINITION : confirms
    RUN ||--o{ STAGE_RESULT : records
    RUN ||--o{ SOURCE_SNAPSHOT : stores
    RUN ||--o{ CLAIM : produces
    CLAIM ||--o{ EVIDENCE_RECORD : supported_by
    SOURCE_SNAPSHOT ||--o{ EVIDENCE_RECORD : supplies
    RUN ||--o{ COMPETITOR_OBSERVATION : collects
    RUN ||--o{ CUSTOMER_VOICE_THEME : summarises
    RUN ||--o| ASSESSMENT_ARTIFACT : rated_by
    RUN ||--o| REPORT_ARTIFACT : reported_by
    RUN ||--o{ RUN_EVENT : emits
    USER {
      string id PK
      string email UK
      string password_hash
    }
    RUN {
      string id PK
      string owner_id FK
      string state
      datetime created_at
    }
    INTAKE_SNAPSHOT {
      string run_id FK
      string product_description
      string target_customer
      string region
      string price_range
    }
    MARKET_DEFINITION {
      string run_id FK
      string category
      string boundaries
      string competitors
    }
    STAGE_RESULT {
      string id PK
      string run_id FK
      string stage_name
      string state
      string warning
    }
    SOURCE_SNAPSHOT {
      string id PK
      string run_id FK
      string url
      string content_hash
      datetime retrieved_at
    }
    CLAIM {
      string id PK
      string run_id FK
      string stable_key
      string claim_type
      string verification_status
    }
    EVIDENCE_RECORD {
      string id PK
      string claim_id FK
      string source_id FK
      string grade
      string excerpt
    }
    COMPETITOR_OBSERVATION {
      string competitor_name
      string source_type
      string pricing_status
    }
    CUSTOMER_VOICE_THEME {
      string theme
      int mention_count
      int sample_size
      string sentiment
    }
    ASSESSMENT_ARTIFACT {
      string overall_rating
      string recommendation
    }
    REPORT_ARTIFACT {
      string title
      bool is_partial
      string disclaimer
    }
    RUN_EVENT {
      string id PK
      string run_id FK
      string event_type
      datetime timestamp
    }
```

## Rendering

GitHub, GitLab and many Markdown editors render Mermaid automatically. For local SVG/PNG exports, paste the individual Mermaid blocks into Mermaid Live Editor or use a Mermaid CLI installation. The diagrams intentionally use no secrets or environment-specific paths.
