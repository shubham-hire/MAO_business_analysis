# System Design Diagrams

**Project:** Market Feasibility Intelligence  
**Notation:** Mermaid  
**Scope:** The diagrams describe the current FastAPI/React implementation and the planned evidence-first research workflow. The current backend intentionally stops after evidence verification; assessment and report generation are shown as planned/skipped stages.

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
    API[FastAPI API Server]
    Service[RunService
    validation, ownership, state transitions]
    Runner[RunRunner
    background execution]
    Pipeline[DeterministicPipeline]
    Market[MarketResearchAgent]
    Competitor[CompetitorResearchAgent]
    Claims[ClaimExtractionAgent]
    Verify[Deterministic Evidence Verification]
    Source[SourceProvider adapter]
    LLM[LLMProvider adapter]
    Repo[(Run Repository
    currently in-memory)]
    Search[(Tavily API)]
    Model[(NVIDIA API / future local model)]

    Browser -->|HTTP JSON + X-User-ID| API
    API --> Service
    API --> Runner
    Service --> Repo
    Runner --> Pipeline
    Pipeline --> Market
    Pipeline --> Competitor
    Pipeline --> Claims
    Pipeline --> Verify
    Market --> Source
    Competitor --> Source
    Claims --> LLM
    Source --> Search
    LLM --> Model
    Pipeline --> Repo
    API -->|run summaries, details, events| Browser
```

## 3. Class diagram — run control and pipeline

```mermaid
classDiagram
    class RunService {
      +create_run(intake, user_id) RunSummary
      +list_runs(user_id) list~RunSummary~
      +get_run(run_id, user_id) RunDetail
      +confirm_market_definition(run_id, user_id, definition) RunSummary
    }
    class RunRunner {
      +run(run_id, user_id) None
    }
    class DeterministicPipeline {
      +run(run: RunSnapshot) PipelineResult
    }
    class AgentTask {
      <<protocol>>
      +run(context, budget) AgentResult
    }
    class MarketResearchAgent
    class CompetitorResearchAgent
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
    }
    class PipelineResult {
      +outcome: completed|partial|failed
      +sources: list
      +claims: list
      +evidence: list
      +warnings: list
    }

    AgentTask <|.. MarketResearchAgent
    AgentTask <|.. CompetitorResearchAgent
    AgentTask <|.. ClaimExtractionAgent
    RunService --> RunSnapshot : creates/updates
    RunRunner --> RunService
    RunRunner --> DeterministicPipeline
    DeterministicPipeline --> AgentTask
    MarketResearchAgent --> SourceProvider
    CompetitorResearchAgent --> SourceProvider
    ClaimExtractionAgent --> LLMProvider
    DeterministicPipeline --> PipelineResult
```

## 4. Sequence diagram — create, confirm and execute a run

```mermaid
sequenceDiagram
    actor User
    participant UI as React Client
    participant API as FastAPI
    participant Service as RunService
    participant Runner as RunRunner
    participant Pipeline as DeterministicPipeline
    participant Search as SourceProvider
    participant Store as Run Repository

    User->>UI: Enter product, customer, region and price range
    UI->>API: POST /runs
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
        Search-->>Pipeline: competitor sources
    end
    Pipeline->>Pipeline: extract claims
    Pipeline->>Pipeline: verify excerpts and metadata
    Pipeline->>Store: save artifacts + stage events
    UI->>API: GET /runs/{id}/events
    API-->>UI: replayable progress events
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
    E --> F{{Run market research and competitor research concurrently}}
    F --> G[Optional customer voice stage]
    G --> H[Normalize and deduplicate sources]
    H --> I{Any sources available?}
    I -- Yes --> J[Extract structured claims]
    I -- No --> K[Skip claim extraction and add warning]
    J --> L{Any claims available?}
    L -- Yes --> M[Verify excerpts and claim metadata]
    L -- No --> N[Skip evidence verification and add warning]
    K --> O[Mark run partial]
    N --> O
    M --> P{Assessment/report implemented?}
    P -- No --> O
    P -- Yes --> Q[Build assessment and report]
    Q --> R[Store immutable snapshot]
    O --> R
    R --> S([Publish final state and events])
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
    RUN ||--o{ RUN_EVENT : emits
    USER {
      string id PK
      string role
      string approval_status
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
    RUN_EVENT {
      string id PK
      string run_id FK
      string event_type
      datetime timestamp
    }
```

## Rendering

GitHub, GitLab and many Markdown editors render Mermaid automatically. For local SVG/PNG exports, paste the individual Mermaid blocks into Mermaid Live Editor or use a Mermaid CLI installation. The diagrams intentionally use no secrets or environment-specific paths.
