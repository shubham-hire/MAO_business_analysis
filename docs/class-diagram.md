# MAO_Business_Analysis — Class Diagram

Scope: the backend domain model and runtime in `backend/app/`. The diagrams are generated from the current source (`schemas.py`, `domain/run_snapshot.py`, `domain/run_state.py`, `domain/run_service.py`, `orchestration/`, `agents/`, `providers/`, `infrastructure/`).

The reference image could not be read in this session: the vision model returned a credits/model-availability error. The diagram below is therefore derived from the repository code. If the image specified a different scope or visual style, re-upload it and the diagram can be adjusted.

**Viewing:** GitHub and VS Code render Mermaid. For a standalone image, paste either diagram into [mermaid.live](https://mermaid.live) and export PNG/SVG.

**PNG exports:** [Domain model](class-diagram-domain.png) · [Runtime](class-diagram-runtime.png) · [Frontend type mirror](class-diagram-frontend.png).

**Notation:** solid composition/composition-like lines show ownership; dashed lines show interfaces/implementations or dependencies. `?` marks optional fields. `StageSnapshot` is a backwards-compatible alias for `StageResult`.

## 1. Domain model

```mermaid
classDiagram
    direction TB

    class ApiModel {
        <<abstract>>
        +model_config
    }

    class RunStatus {
        <<enumeration>>
        DRAFT
        AWAITING_MARKET_CONFIRMATION
        QUEUED
        RUNNING
        PARTIAL
        COMPLETED
        FAILED
        CANCELLED
    }

    class StageState {
        <<enumeration>>
        PENDING
        RUNNING
        COMPLETED
        PARTIAL
        FAILED
        SKIPPED
    }

    class ClaimType {
        <<enumeration>>
        SOURCE_REPORTED_FACT
        CALCULATION
        INFERENCE
        HYPOTHESIS
    }

    class VerificationStatus {
        <<enumeration>>
        VERIFIED
        UNSUPPORTED
        UNCHECKED
    }

    class EvidenceGrade {
        <<enumeration>>
        A
        B
        C
        D
    }

    class PriceRange {
        +float minimum
        +float maximum
        +String currency
        +validate_order()
    }

    class ProductIntake {
        +String? product_name
        +String product_description
        +String target_customer
        +String region
        +PriceRange price_range
        +String[] competitors
        +String? additional_context
        +trim_required_text()
        +normalize_competitors()
    }

    class MarketDefinitionProposal {
        +String category
        +String included_boundaries
        +String excluded_boundaries
        +String[] competitors
        +Map competitor_reasons
        +trim_text()
        +normalize_names()
    }

    class RunWarning {
        +String? stage
        +String? source
        +String message
    }

    class SourceSnapshot {
        +String id
        +String title
        +String url
        +String publisher
        +DateTime? publication_date
        +DateTime retrieval_date
        +String content_hash
        +String? stored_text
        +String? permitted_excerpt
        +String origin
        +String provider
    }

    class EvidenceRecord {
        +String id
        +String claim_id
        +String source_id
        +String excerpt
        +int? start_offset
        +int? end_offset
        +String relation
        +String excerpt_match
    }

    class Claim {
        +String id
        +String stable_key
        +String text
        +String subject
        +String attribute
        +String? period
        +int? year
        +String? region
        +ClaimType claim_type
        +String[] source_ids
        +String[] evidence_ids
        +String? independence_group
        +VerificationStatus verification_status
        +EvidenceGrade? evidence_grade
        +double? value
        +String? unit
        +String? currency
        +validate_numeric_context()
    }

    class CoverageSnapshot {
        +String summary
        +String[] covered_dimensions
        +String[] missing_dimensions
    }

    class CompetitorObservation {
        +String competitor_name
        +String source_type
        +String identity
        +String target_customer
        +String[] features
        +String positioning
        +String published_pricing
        +String pricing_status
        +String billing_period
        +String currency
        +String regional_availability
        +String[] source_ids
        +VerificationStatus verification_status
        +name()
        +origin()
        +source_kind()
        +is_user_listed()
        +pricing()
    }

    class StageResult {
        +String name
        +StageState state
        +int attempt
        +DateTime? started_at
        +DateTime? completed_at
        +String? provider
        +String[] source_ids
        +String[] claim_ids
        +String[] evidence_ids
        +int source_count
        +int claim_count
        +int evidence_count
        +String? warning
        +String? error_code
        +int iterations
        +int query_count
        +int model_call_count
        +Map usage
        +CoverageSnapshot? coverage
        +bool budget_exhausted
        +CompetitorObservation[] observations
    }

    class RunEvent {
        +String id
        +String run_id
        +String type
        +DateTime timestamp
        +String message
        +String status
        +String actor
        +String? stage
        +int? iteration
        +int? query_count
        +int? model_call_count
        +int? source_count
        +bool? budget_exhausted
        +CoverageSnapshot? coverage
    }

    class RunSummary {
        +String id
        +String product_name
        +String region
        +String market_definition
        +DateTime created_at
        +DateTime updated_at
        +RunStatus status
        +int evidence_count
        +int source_count
        +int claim_count
        +int verified_claim_count
        +bool report_available
        +RunWarning[] warnings
        +MarketDefinitionProposal? proposed_market_definition
        +MarketDefinitionProposal? confirmed_market_definition
    }

    class RunDetail {
        +StageResult[] stages
        +ProductIntake intake
        +SourceSnapshot[] sources
        +Claim[] claims
        +EvidenceRecord[] evidence
        +CompetitorObservation[] competitor_observations
    }

    class RunSnapshot {
        +String id
        +String owner_id
        +DateTime created_at
        +DateTime updated_at
        +RunStatus status
        +String market_definition
        +MarketDefinitionProposal? proposed_market_definition
        +MarketDefinitionProposal? confirmed_market_definition
        +int evidence_count
        +bool report_available
        +RunWarning[] warnings
        +StageSnapshot[] stages
        +RunEvent[] events
        +SourceSnapshot[] sources
        +Claim[] claims
        +EvidenceRecord[] evidence
        +CompetitorObservation[] competitor_observations
    }

    ApiModel <|-- PriceRange
    ApiModel <|-- ProductIntake
    ApiModel <|-- MarketDefinitionProposal
    ApiModel <|-- RunWarning
    ApiModel <|-- SourceSnapshot
    ApiModel <|-- EvidenceRecord
    ApiModel <|-- Claim
    ApiModel <|-- CoverageSnapshot
    ApiModel <|-- CompetitorObservation
    ApiModel <|-- StageResult
    ApiModel <|-- RunEvent
    ApiModel <|-- RunSummary
    ApiModel <|-- RunDetail
    RunDetail --|> RunSummary

    ProductIntake "1" *-- "1" PriceRange : price_range
    RunSummary "1" *-- "0..*" RunWarning : warnings
    RunSummary "1" o-- "0..1" MarketDefinitionProposal : proposed
    RunSummary "1" o-- "0..1" MarketDefinitionProposal : confirmed
    StageResult "1" o-- "0..1" CoverageSnapshot : coverage
    StageResult "1" *-- "0..*" CompetitorObservation : observations
    Claim "1" o-- "0..*" SourceSnapshot : source_ids
    Claim "1" o-- "0..*" EvidenceRecord : evidence_ids
    EvidenceRecord "1" o-- "0..1" SourceSnapshot : source_id
    RunEvent "1" o-- "0..1" CoverageSnapshot : coverage
    RunDetail "1" *-- "0..*" StageResult : stages
    RunDetail "1" *-- "1" ProductIntake : intake
    RunDetail "1" *-- "0..*" SourceSnapshot : sources
    RunDetail "1" *-- "0..*" Claim : claims
    RunDetail "1" *-- "0..*" EvidenceRecord : evidence
    RunSnapshot "1" *-- "1" ProductIntake : intake
    RunSnapshot "1" *-- "0..*" StageResult : stages
    RunSnapshot "1" *-- "0..*" RunEvent : events
    RunSnapshot "1" *-- "0..*" SourceSnapshot : sources
    RunSnapshot "1" *-- "0..*" Claim : claims
    RunSnapshot "1" *-- "0..*" EvidenceRecord : evidence
    RunSnapshot "1" *-- "0..*" CompetitorObservation : competitor_observations
    RunSnapshot "1" o-- "0..*" RunWarning : warnings
```

## 2. Runtime

```mermaid
classDiagram
    direction LR

    class TracerAPI {
        <<FastAPI routes>>
        +list_runs()
        +create_run()
        +get_run()
        +confirm_market_definition()
        +get_events()
    }

    class RunService {
        +create_run(intake, owner_id) RunSummary
        +list_runs(owner_id) list
        +get_run(run_id, owner_id) RunDetail
        +confirm_market_definition(run_id, owner_id, definition) RunSummary
        +append_warning(run_id, owner_id, warning) None
        +start_running(run_id, owner_id) RunSnapshot
        +fail_pipeline(run_id, owner_id, message, error_code) RunSummary
        +finish_pipeline(run_id, owner_id, result) RunSummary
        -_get(run_id, owner_id) RunSnapshot
        -_ensure_status(run, expected) None
        -_change_status(run, target, actor, message) None
        -_propose_market(intake) MarketDefinitionProposal
        -_summary(run) RunSummary
        -_detail(run) RunDetail
    }

    class MemoryRunRepository {
        +create(run) None
        +get(run_id, owner_id) RunSnapshot?
        +list(owner_id) list
        +save(run) None
        +events(run_id, owner_id, after) list
    }

    class RunRunner {
        +run(run_id, owner_id) None
    }

    class DeterministicPipeline {
        +run(run) PipelineResult
        -_provider_name() String
        -_llm_name() String
        -_agent_stage_output(agent, name, provider) StageOutput
        -_failed_agent_result(name, error) AgentResult
        -_add_agent_warnings(result, agent) None
    }

    class DemoPipeline {
        <<inherits run() from DeterministicPipeline>>
    }

    class PipelineResult {
        +outcome
        +StageOutput[] stage_results
        +SourceSnapshot[] sources
        +Claim[] claims
        +EvidenceRecord[] evidence
        +CompetitorObservation[] observations
        +String[] warnings
        +bool report_available
        +completed()
        +warning()
    }

    class StageOutput {
        +name
        +state
        +started_at
        +completed_at
        +provider
        +SourceSnapshot[] sources
        +Claim[] claims
        +EvidenceRecord[] evidence
        +warning
        +error_code
        +iterations
        +query_count
        +model_call_count
        +usage
        +coverage
        +budget_exhausted
        +observations
    }

    class MarketResearchAgent {
        +run(context, budget) AgentResult
        -_plan_queries(context)
        -_decide_coverage(context)
        -_collect(context)
        -_call_llm(context)
        -_deterministic_coverage(context)
        -_result(context)
    }

    class CompetitorResearchAgent {
        +run(context, budget) AgentResult
        -_plan_queries(context)
        -_decide_coverage(context)
        -_collect(context)
        -_call_llm(context)
        -_deterministic_coverage(context)
        -_merge_observations(context, observations)
        -_merge_observation(existing, incoming)
        -_normalize_pricing(text)
        -_result(context)
    }

    class ClaimExtractionAgent {
        +run(context, budget) AgentResult
        -_deterministic_fallback(context)
        -_claims_from_batch(context, batch)
    }

    class AgentTask {
        <<Protocol>>
        +name: String
        +run(context, budget) AgentResult
    }

    class AgentContext {
        +RunSnapshot run
        +SourceProvider source_provider
        +LLMProvider? llm_provider
        +SourceSnapshot[] sources
        +Claim[] claims
    }

    class AgentBudget {
        +int max_iterations
        +int max_queries
        +int max_model_calls
        +int max_sources
        +float timeout_seconds
    }

    class AgentBudgetLedger {
        +AgentBudget budget
        +float started_monotonic
        +int query_count
        +int model_call_count
        +int source_count
        +remaining_queries()
        +remaining_model_calls()
        +remaining_sources()
        +remaining_seconds()
        +deadline()
        +expired()
        +record_queries(n)
        +record_model_calls(n)
        +record_sources(n)
    }

    class AgentResult {
        +status
        +SourceSnapshot[] sources
        +Claim[] claims
        +CompetitorObservation[] observations
        +RunWarning[] warnings
        +usage
        +error_code
        +iterations
        +started_at
        +completed_at
        +query_count
        +model_call_count
        +source_count
        +coverage
        +budget_exhausted
        +competitor_observations()
    }

    class SourceProvider {
        <<Protocol>>
        +collect(run, stage) ProviderResponse[SourceSnapshot]
    }

    class LLMProvider {
        <<Protocol>>
        +generate_structured(system_prompt, user_content, output_model, max_attempts) ProviderResponse
    }

    class ProviderResponse {
        +status
        +provider
        +value
        +warning
        +error_code
        +attempts
        +usage
    }

    class TavilySourceProvider {
        +__init__(settings, client)
        +collect(run, stage) ProviderResponse
        +collect_queries(run, stage, queries, ...) ProviderResponse
        -_search(query, ...) Mapping
    }

    class StaticFixtureSourceProvider {
        +__init__(sources, warning)
        +collect(run, stage) ProviderResponse
    }

    class UnavailableSourceProvider {
        +__init__(warning)
        +collect(run, stage) ProviderResponse
    }

    class NvidiaLLMProvider {
        +__init__(settings, client)
        +generate_structured(...) ProviderResponse
        -_request(...)
        -_parse_payload(payload, output_model)
        -_usage(payload)
    }

    class Settings {
        +String source_provider
        +String llm_provider
        +String tavily_api_key
        +String nvidia_api_key
    }

    class RunState {
        <<enumeration>>
        DRAFT
        AWAITING_MARKET_CONFIRMATION
        QUEUED
        RUNNING
        PARTIAL
        COMPLETED
        FAILED
        CANCELLED
    }

    class MissingRun {
        <<exception>>
    }

    class InvalidTransition {
        <<exception>>
    }

    TracerAPI --> RunService : uses
    RunService --> MemoryRunRepository : uses
    RunService --> RunSnapshot : creates/updates
    RunRunner --> RunService : drives
    RunRunner --> DeterministicPipeline : runs
    RunRunner --> MemoryRunRepository : loads/saves
    DeterministicPipeline --> PipelineResult : returns
    DeterministicPipeline --> MarketResearchAgent : runs
    DeterministicPipeline --> CompetitorResearchAgent : runs
    DeterministicPipeline --> ClaimExtractionAgent : runs
    DeterministicPipeline --> StageOutput : builds
    DeterministicPipeline --> SourceProvider : uses
    DeterministicPipeline --> LLMProvider : optional
    MarketResearchAgent ..|> AgentTask : implements
    CompetitorResearchAgent ..|> AgentTask : implements
    ClaimExtractionAgent ..|> AgentTask : implements
    MarketResearchAgent --> AgentContext : uses
    CompetitorResearchAgent --> AgentContext : uses
    ClaimExtractionAgent --> AgentContext : uses
    MarketResearchAgent --> AgentBudget : bounded by
    CompetitorResearchAgent --> AgentBudget : bounded by
    ClaimExtractionAgent --> AgentBudget : bounded by
    AgentContext --> RunSnapshot : contains
    AgentContext --> SourceProvider : contains
    AgentContext --> LLMProvider : optional
    AgentBudgetLedger --> AgentBudget : tracks
    AgentResult --> SourceSnapshot : returns
    AgentResult --> Claim : returns
    AgentResult --> CompetitorObservation : returns
    AgentResult --> RunWarning : returns
    AgentResult --> CoverageSnapshot : optional
    TavilySourceProvider ..|> SourceProvider : implements
    StaticFixtureSourceProvider ..|> SourceProvider : implements
    UnavailableSourceProvider ..|> SourceProvider : implements
    NvidiaLLMProvider ..|> LLMProvider : implements
    TavilySourceProvider --> Settings : configured by
    NvidiaLLMProvider --> Settings : configured by
    Settings --> SourceProvider : factory returns
    Settings --> LLMProvider : factory returns
    RunService --> RunState : enforces transitions
    RunService --> MissingRun : raises
    RunService --> InvalidTransition : raises
```

`Settings` is a frozen dataclass; `build_source_provider()` and `build_llm_provider()` are module-level factory functions in `backend/app/config.py`, not methods on `Settings`.

## 3. Frontend type mirror

`frontend/src/features/runs/models.ts` mirrors the backend schemas for the runs UI. The briefs workspace has its own feature modules (`BriefLibrary`, `BriefRail`, `BriefCanvas`, `BriefTrace`) and consumes the same fetch/state patterns.

```mermaid
classDiagram
    direction TB

    class RunSummary {
        +String id
        +String product_name
        +String region
        +String market_definition
        +DateTime created_at
        +DateTime updated_at
        +RunStatus status
        +int evidence_count
        +bool report_available
        +RunWarning[] warnings
        +MarketDefinitionProposal? proposed_market_definition
        +MarketDefinitionProposal? confirmed_market_definition
    }

    class RunDetail {
        +StageResult[] stages
        +ProductIntake intake
        +SourceSnapshot[] sources
        +Claim[] claims
        +EvidenceRecord[] evidence
        +CompetitorObservation[] competitor_observations
    }

    class StageResult {
        +String name
        +StageState state
        +int attempt
        +DateTime? started_at
        +DateTime? completed_at
        +String? provider
        +String[] source_ids
        +String[] claim_ids
        +String[] evidence_ids
        +int source_count
        +int claim_count
        +int evidence_count
        +String? warning
        +String? error_code
        +int iterations
        +int query_count
        +int model_call_count
        +Map usage
        +CoverageSnapshot? coverage
        +bool budget_exhausted
        +CompetitorObservation[] observations
    }

    class Claim {
        +String id
        +String stable_key
        +String text
        +String subject
        +String attribute
        +String? period
        +int? year
        +String? region
        +ClaimType claim_type
        +String[] source_ids
        +String[] evidence_ids
        +String? independence_group
        +VerificationStatus verification_status
        +EvidenceGrade? evidence_grade
        +double? value
        +String? unit
        +String? currency
    }

    class CoverageSnapshot {
        +String summary
        +String[] covered_dimensions
        +String[] missing_dimensions
    }

    RunDetail --|> RunSummary
    RunDetail "1" *-- "0..*" StageResult : stages
    RunDetail "1" *-- "1" ProductIntake : intake
    StageResult "1" o-- "0..1" CoverageSnapshot : coverage
```

## Current-slice notes

- `RunService` is the only writer to the run aggregate. It validates ownership and allowed transitions; `MemoryRunRepository` is an in-memory, copy-on-write store. There is no database or persistence layer in this slice.
- The pipeline runs `market_statistics` and `competitor_research` concurrently, then `claim_extraction`, then deterministic `evidence_verification`. `customer_voice`, `assessment`, and `report_generation` are recorded as skipped in the current slice; no report artifact exists yet.
- `DemoPipeline` performs no network or model calls. `TavilySourceProvider` and `NvidiaLLMProvider` are the external adapters; `UnavailableSourceProvider` and `StaticFixtureSourceProvider` are the offline path used by default.
- `RunDetail` is the API contract and extends `RunSummary`; `RunSnapshot` is the in-memory aggregate. The two are separate representations: `RunService._summary()` and `RunService._detail()` map between them.
