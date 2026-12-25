from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass, field
from typing import Mapping

from app.providers.offline import UnavailableSourceProvider
from app.providers.protocols import LLMProvider, SourceProvider

_logger = logging.getLogger(__name__)


def _ephemeral_auth_secret() -> str:
    """Return a random signing secret so no well-known default can be used."""
    return secrets.token_urlsafe(32)


def _positive_int(value: str | None, default: int, maximum: int) -> int:
    try:
        parsed = int(value or "")
    except ValueError:
        return default
    return min(max(parsed, 1), maximum)


def _positive_float(value: str | None, default: float, maximum: float) -> float:
    try:
        parsed = float(value or "")
    except ValueError:
        return default
    return min(max(parsed, 0.1), maximum)


def _nonnegative_float(value: str | None, default: float, maximum: float) -> float:
    try:
        parsed = float(value or "")
    except ValueError:
        return default
    return min(max(parsed, 0.0), maximum)


def _flag(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """Runtime settings with an offline-safe default provider."""

    source_provider: str = "offline"
    llm_provider: str = "offline"
    tavily_api_key: str | None = None
    tavily_project_id: str | None = None
    tavily_search_depth: str = "advanced"
    tavily_max_results: int = 5
    tavily_max_queries_per_stage: int = 2
    tavily_timeout_seconds: float = 30.0
    tavily_include_raw_content: bool = True
    tavily_live_smoke: bool = False
    market_agent_max_iterations: int = 2
    market_agent_max_queries: int = 4
    market_agent_max_model_calls: int = 4
    market_agent_max_sources: int = 10
    market_agent_timeout_seconds: float = 120.0
    customer_agent_max_iterations: int = 2
    customer_agent_max_queries: int = 4
    customer_agent_max_model_calls: int = 4
    customer_agent_max_sources: int = 10
    customer_agent_timeout_seconds: float = 120.0
    claim_agent_max_model_calls: int = 4
    nvidia_api_key: str | None = None
    nvidia_model: str = "nvidia/nemotron-3.5-bolt-e4b"
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_timeout_seconds: float = 60.0
    nvidia_max_retries: int = 2
    chat_max_tokens: int = 900
    database_url: str = "memory"
    db_echo: bool = False
    db_pool_size: int = 5
    pgvector_enabled: bool = False
    alembic_lock_timeout: int = 30
    redis_url: str = "redis://localhost:6379/0"
    worker_mode: str = "inline"
    auth_secret: str = field(default_factory=_ephemeral_auth_secret)
    auth_previous_secrets: tuple[str, ...] = ()
    auth_token_hours: int = 24
    require_approval: bool = False
    admin_emails: tuple[str, ...] = ()
    rate_limit_enabled: bool = True
    rate_limit_api_per_minute: int = 600
    rate_limit_chat_per_minute: int = 120
    rate_limit_dashboard_edits_per_minute: int = 60
    rate_limit_runs_per_hour: int = 30
    rate_limit_agent_executions_per_hour: int = 40
    rate_limit_login_per_minute: int = 30
    metrics_enabled: bool = True
    json_logs: bool = False
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://localhost:4173")
    cost_estimate_enabled: bool = False
    tavily_search_cost_inr: float = 0.0

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if environ is None else environ
        depth = env.get("TAVILY_SEARCH_DEPTH", "advanced").strip().lower()
        if depth not in {"ultra-fast", "fast", "basic", "advanced"}:
            depth = "advanced"
        auth_secret = (env.get("AUTH_SECRET") or "").strip()
        if not auth_secret:
            auth_secret = _ephemeral_auth_secret()
            _logger.warning(
                "AUTH_SECRET is not set; using an ephemeral signing secret. "
                "Sessions will not survive a restart or be shared across workers."
            )
        return cls(
            source_provider=env.get("SOURCE_PROVIDER", "offline").strip().lower() or "offline",
            llm_provider=env.get("LLM_PROVIDER", "offline").strip().lower() or "offline",
            tavily_api_key=env.get("TAVILY_API_KEY") or None,
            tavily_project_id=env.get("TAVILY_PROJECT_ID") or None,
            tavily_search_depth=depth,
            tavily_max_results=_positive_int(env.get("TAVILY_MAX_RESULTS"), 5, 20),
            tavily_max_queries_per_stage=_positive_int(env.get("TAVILY_MAX_QUERIES_PER_STAGE"), 2, 5),
            tavily_timeout_seconds=_positive_float(env.get("TAVILY_TIMEOUT_SECONDS"), 30.0, 120.0),
            tavily_include_raw_content=_flag(env.get("TAVILY_INCLUDE_RAW_CONTENT"), True),
            tavily_live_smoke=_flag(env.get("TAVILY_LIVE_SMOKE")),
            market_agent_max_iterations=_positive_int(env.get("MARKET_AGENT_MAX_ITERATIONS"), 2, 5),
            market_agent_max_queries=_positive_int(env.get("MARKET_AGENT_MAX_QUERIES"), 4, 20),
            market_agent_max_model_calls=_positive_int(env.get("MARKET_AGENT_MAX_MODEL_CALLS"), 4, 10),
            market_agent_max_sources=_positive_int(env.get("MARKET_AGENT_MAX_SOURCES"), 10, 50),
            market_agent_timeout_seconds=_positive_float(env.get("MARKET_AGENT_TIMEOUT_SECONDS"), 120.0, 300.0),
            customer_agent_max_iterations=_positive_int(env.get("CUSTOMER_AGENT_MAX_ITERATIONS"), 2, 5),
            customer_agent_max_queries=_positive_int(env.get("CUSTOMER_AGENT_MAX_QUERIES"), 4, 20),
            customer_agent_max_model_calls=_positive_int(env.get("CUSTOMER_AGENT_MAX_MODEL_CALLS"), 4, 10),
            customer_agent_max_sources=_positive_int(env.get("CUSTOMER_AGENT_MAX_SOURCES"), 10, 50),
            customer_agent_timeout_seconds=_positive_float(env.get("CUSTOMER_AGENT_TIMEOUT_SECONDS"), 120.0, 300.0),
            claim_agent_max_model_calls=_positive_int(env.get("CLAIM_AGENT_MAX_MODEL_CALLS"), 4, 10),
            nvidia_api_key=env.get("NVIDIA_API_KEY") or None,
            nvidia_model=env.get("NVIDIA_MODEL", "nvidia/nemotron-3.5-bolt-e4b").strip(),
            nvidia_base_url=env.get("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1").rstrip("/"),
            nvidia_timeout_seconds=_positive_float(env.get("NVIDIA_TIMEOUT_SECONDS"), 60.0, 180.0),
            nvidia_max_retries=_positive_int(env.get("NVIDIA_MAX_RETRIES"), 2, 5),
            chat_max_tokens=_positive_int(env.get("CHAT_MAX_TOKENS"), 900, 4096),
            database_url=(env.get("DATABASE_URL") or "memory").strip(),
            db_echo=_flag(env.get("DB_ECHO")),
            db_pool_size=_positive_int(env.get("DB_POOL_SIZE"), 5, 100),
            pgvector_enabled=_flag(env.get("PGVECTOR_ENABLED")),
            alembic_lock_timeout=_positive_int(env.get("ALEMBIC_LOCK_TIMEOUT"), 30, 600),
            redis_url=(env.get("REDIS_URL") or "redis://localhost:6379/0").strip(),
            worker_mode=(env.get("WORKER_MODE") or "inline").strip().lower(),
            auth_secret=auth_secret,
            auth_previous_secrets=tuple(
                item.strip() for item in (env.get("AUTH_PREVIOUS_SECRETS") or "").split(",") if item.strip()
            ),
            auth_token_hours=_positive_int(env.get("AUTH_TOKEN_HOURS"), 24, 720),
            require_approval=_flag(env.get("REQUIRE_APPROVAL")),
            admin_emails=tuple(
                item.strip().lower()
                for item in (env.get("ADMIN_EMAILS") or "").split(",")
                if item.strip()
            ),
            rate_limit_enabled=_flag(env.get("RATE_LIMIT_ENABLED"), True),
            rate_limit_api_per_minute=_positive_int(env.get("RATE_LIMIT_API_PER_MINUTE"), 600, 100000),
            rate_limit_chat_per_minute=_positive_int(env.get("RATE_LIMIT_CHAT_PER_MINUTE"), 120, 100000),
            rate_limit_dashboard_edits_per_minute=_positive_int(env.get("RATE_LIMIT_DASHBOARD_EDITS_PER_MINUTE"), 60, 100000),
            rate_limit_runs_per_hour=_positive_int(env.get("RATE_LIMIT_RUNS_PER_HOUR"), 30, 100000),
            rate_limit_agent_executions_per_hour=_positive_int(env.get("RATE_LIMIT_AGENT_EXECUTIONS_PER_HOUR"), 40, 100000),
            rate_limit_login_per_minute=_positive_int(env.get("RATE_LIMIT_LOGIN_PER_MINUTE"), 30, 100000),
            metrics_enabled=_flag(env.get("METRICS_ENABLED"), True),
            json_logs=_flag(env.get("JSON_LOGS"), False),
            cors_origins=tuple(
                item.strip()
                for item in (env.get("CORS_ORIGINS") or "http://localhost:5173,http://localhost:4173").split(",")
                if item.strip()
            ) or ("http://localhost:5173", "http://localhost:4173"),
            cost_estimate_enabled=_flag(env.get("COST_ESTIMATE_ENABLED")),
            tavily_search_cost_inr=_nonnegative_float(env.get("TAVILY_SEARCH_COST_INR"), 0.0, 10000.0),
        )


def build_repository(settings: Settings):
    """Pick the run repository from DATABASE_URL.

    `memory` (the default) keeps runs in-process for tests and offline UI
    development; any SQLAlchemy URL (e.g. `sqlite:///./runs.db`) persists runs.
    """
    if not settings.database_url or settings.database_url == "memory":
        from app.infrastructure.memory_repository import MemoryRunRepository

        return MemoryRunRepository()

    from app.infrastructure.sqlite_repository import SqliteRunRepository

    return SqliteRunRepository(settings.database_url)


def build_auth_service(settings: Settings):
    """Pick the user store: memory by default, the DATABASE_URL database otherwise."""
    from app.auth import AuthService, MemoryUserRepository, SqliteUserRepository

    if not settings.database_url or settings.database_url == "memory":
        repository = MemoryUserRepository()
    else:
        repository = SqliteUserRepository(settings.database_url)
    return AuthService(
        repository,
        settings.auth_secret,
        settings.auth_token_hours,
        previous_secrets=settings.auth_previous_secrets,
        require_approval=settings.require_approval,
        admin_emails=settings.admin_emails,
    )


def build_source_provider(settings: Settings) -> SourceProvider:
    if settings.source_provider != "tavily":
        return UnavailableSourceProvider()

    if not settings.tavily_api_key:
        return UnavailableSourceProvider(
            warning="Tavily is enabled but TAVILY_API_KEY is missing; no external evidence was collected."
        )

    from app.providers.tavily import TavilySourceProvider

    return TavilySourceProvider(settings)


def build_llm_provider(settings: Settings) -> LLMProvider | None:
    if settings.llm_provider != "nvidia":
        return None
    if not settings.nvidia_api_key:
        return None

    from app.providers.nvidia import NvidiaLLMProvider

    return NvidiaLLMProvider(settings)


def build_workspace_repository(settings: Settings):
    """Pick the workspace store: memory for tests/offline dev, SQL otherwise."""
    if not settings.database_url or settings.database_url == "memory":
        from app.workspace.repository import MemoryWorkspaceRepository

        return MemoryWorkspaceRepository()

    from app.workspace.repository import SqlWorkspaceRepository

    return SqlWorkspaceRepository(settings.database_url)


def build_workspace_service(settings: Settings, llm_provider: object | None = None):
    from app.workspace.service import WorkspaceService

    return WorkspaceService(
        build_workspace_repository(settings),
        llm_provider=llm_provider,
        chat_provider=llm_provider,
    )


def build_dashboard_repository(settings: Settings):
    """Pick the dashboard store: memory for tests/offline dev, SQL otherwise."""
    if not settings.database_url or settings.database_url == "memory":
        from app.dashboards.repository import MemoryDashboardRepository

        return MemoryDashboardRepository()

    from app.dashboards.repository import SqlDashboardRepository

    return SqlDashboardRepository(settings.database_url)


def build_agent_repository(settings: Settings):
    """Pick the persistent agent store: memory for tests/offline dev, SQL otherwise."""
    if not settings.database_url or settings.database_url == "memory":
        from app.agent_builder.repository import MemoryAgentRepository

        return MemoryAgentRepository()

    from app.agent_builder.repository import SqlAgentRepository

    return SqlAgentRepository(settings.database_url)


def build_audit_repository(settings: Settings):
    """Pick the append-only audit store: memory for dev/tests, SQL otherwise."""
    if not settings.database_url or settings.database_url == "memory":
        from app.audit.repository import MemoryAuditRepository

        return MemoryAuditRepository()

    from app.audit.repository import SqlAuditRepository

    return SqlAuditRepository(settings.database_url)


def build_agent_execution_repository(settings: Settings):
    """Pick the agent execution history store: memory for dev/tests, SQL otherwise."""
    if not settings.database_url or settings.database_url == "memory":
        from app.agent_builder.execution_repository import MemoryAgentExecutionRepository

        return MemoryAgentExecutionRepository()

    from app.agent_builder.execution_repository import SqlAgentExecutionRepository

    return SqlAgentExecutionRepository(settings.database_url)
