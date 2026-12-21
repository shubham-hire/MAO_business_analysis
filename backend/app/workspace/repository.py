"""Tenant-scoped persistence for projects, conversations and messages.

Every read that returns project data joins against organization membership so
one user can never read another user's workspace. The SQL implementation uses
SQLAlchemy Core and works with the configured database URL (SQLite for local
tests/development, PostgreSQL in production via the same tables).
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Protocol

from sqlalchemy import Column, DateTime, Float, Integer, MetaData, String, Table, Text, create_engine, insert, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

from app.workspace.schemas import Conversation, ConversationIntent, Message, ProductProfile, Project


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class WorkspaceRepository(Protocol):
    async def ensure_personal_organization(self, user_id: str) -> str: ...

    async def create_project(self, project: Project, user_id: str) -> None: ...

    async def get_project(self, project_id: str, user_id: str) -> Project | None: ...

    async def list_projects(self, user_id: str) -> list[Project]: ...

    async def update_project(self, project: Project, user_id: str) -> bool: ...

    async def create_conversation(self, conversation: Conversation, user_id: str) -> bool: ...

    async def get_conversation(self, conversation_id: str, user_id: str) -> Conversation | None: ...

    async def list_conversations(self, project_id: str, user_id: str) -> list[Conversation] | None: ...

    async def update_conversation(self, conversation: Conversation) -> None: ...

    async def add_message(self, message: Message, user_id: str) -> bool: ...

    async def list_messages(self, conversation_id: str, user_id: str) -> list[Message] | None: ...


class MemoryWorkspaceRepository:
    def __init__(self) -> None:
        self._organizations: dict[str, dict] = {}
        self._members: dict[tuple[str, str], str] = {}  # (org_id, user_id) -> role
        self._projects: dict[str, Project] = {}
        self._conversations: dict[str, Conversation] = {}
        self._messages: dict[str, list[Message]] = {}
        self._lock = asyncio.Lock()

    def _can_access_org(self, organization_id: str, user_id: str) -> bool:
        return (organization_id, user_id) in self._members

    async def ensure_personal_organization(self, user_id: str) -> str:
        async with self._lock:
            organization_id = f"org-{user_id}"
            if organization_id not in self._organizations:
                self._organizations[organization_id] = {
                    "id": organization_id,
                    "name": "Personal workspace",
                    "created_at": _now(),
                }
            self._members.setdefault((organization_id, user_id), "owner")
            return organization_id

    async def create_project(self, project: Project, user_id: str) -> None:
        async with self._lock:
            if not self._can_access_org(project.organization_id, user_id):
                raise PermissionError("project organization is not accessible")
            self._projects[project.id] = project.model_copy(deep=True)

    async def get_project(self, project_id: str, user_id: str) -> Project | None:
        async with self._lock:
            project = self._projects.get(project_id)
            if project is None or not self._can_access_org(project.organization_id, user_id):
                return None
            return project.model_copy(deep=True)

    async def list_projects(self, user_id: str) -> list[Project]:
        async with self._lock:
            accessible = [
                project.model_copy(deep=True)
                for project in self._projects.values()
                if self._can_access_org(project.organization_id, user_id)
            ]
        return sorted(accessible, key=lambda item: item.updated_at, reverse=True)

    async def update_project(self, project: Project, user_id: str) -> bool:
        async with self._lock:
            existing = self._projects.get(project.id)
            if existing is None or not self._can_access_org(existing.organization_id, user_id):
                return False
            self._projects[project.id] = project.model_copy(
                deep=True, update={"organization_id": existing.organization_id}
            )
            return True

    async def create_conversation(self, conversation: Conversation, user_id: str) -> bool:
        async with self._lock:
            project = self._projects.get(conversation.project_id)
            if project is None or not self._can_access_org(project.organization_id, user_id):
                return False
            self._conversations[conversation.id] = conversation.model_copy(deep=True)
            self._messages.setdefault(conversation.id, [])
            return True

    async def _conversation_for_user(self, conversation_id: str, user_id: str) -> Conversation | None:
        conversation = self._conversations.get(conversation_id)
        if conversation is None:
            return None
        project = self._projects.get(conversation.project_id)
        if project is None or not self._can_access_org(project.organization_id, user_id):
            return None
        return conversation

    async def get_conversation(self, conversation_id: str, user_id: str) -> Conversation | None:
        async with self._lock:
            conversation = await self._conversation_for_user(conversation_id, user_id)
            return conversation.model_copy(deep=True) if conversation else None

    async def list_conversations(self, project_id: str, user_id: str) -> list[Conversation] | None:
        async with self._lock:
            project = self._projects.get(project_id)
            if project is None or not self._can_access_org(project.organization_id, user_id):
                return None
            conversations = [
                conversation.model_copy(deep=True)
                for conversation in self._conversations.values()
                if conversation.project_id == project_id
            ]
        return sorted(conversations, key=lambda item: item.updated_at, reverse=True)

    async def update_conversation(self, conversation: Conversation) -> None:
        async with self._lock:
            if conversation.id in self._conversations:
                self._conversations[conversation.id] = conversation.model_copy(deep=True)

    async def add_message(self, message: Message, user_id: str) -> bool:
        async with self._lock:
            if await self._conversation_for_user(message.conversation_id, user_id) is None:
                return False
            self._messages.setdefault(message.conversation_id, []).append(message.model_copy(deep=True))
            return True

    async def list_messages(self, conversation_id: str, user_id: str) -> list[Message] | None:
        async with self._lock:
            if await self._conversation_for_user(conversation_id, user_id) is None:
                return None
            return [message.model_copy(deep=True) for message in self._messages.get(conversation_id, [])]


_metadata = MetaData()
_organizations = Table(
    "organizations",
    _metadata,
    Column("id", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
_organization_members = Table(
    "organization_members",
    _metadata,
    Column("organization_id", String, primary_key=True),
    Column("user_id", String, primary_key=True),
    Column("role", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
_projects = Table(
    "projects",
    _metadata,
    Column("id", String, primary_key=True),
    Column("organization_id", String, nullable=False, index=True),
    Column("created_by", String, nullable=False),
    Column("name", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
_product_profiles = Table(
    "product_profiles",
    _metadata,
    Column("project_id", String, primary_key=True),
    Column("product_name", String, nullable=True),
    Column("product_description", Text, nullable=False),
    Column("target_customer", String, nullable=False),
    Column("region", String, nullable=False),
    Column("price_minimum", Float, nullable=True),
    Column("price_maximum", Float, nullable=True),
    Column("price_currency", String, nullable=True),
    Column("competitors", Text, nullable=False),
    Column("additional_context", Text, nullable=True),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
_conversations = Table(
    "conversations",
    _metadata,
    Column("id", String, primary_key=True),
    Column("project_id", String, nullable=False, index=True),
    Column("title", String, nullable=False),
    Column("summary", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
_messages = Table(
    "messages",
    _metadata,
    Column("seq", Integer, primary_key=True, autoincrement=True),
    Column("id", String, nullable=False, unique=True, index=True),
    Column("conversation_id", String, nullable=False, index=True),
    Column("role", String, nullable=False),
    Column("content", Text, nullable=False),
    Column("intent", String, nullable=True),
    Column("provider", String, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
)


def _profile_values(project_id: str, profile: ProductProfile, updated_at: datetime) -> dict:
    price = profile.price_range
    return {
        "project_id": project_id,
        "product_name": profile.product_name,
        "product_description": profile.product_description,
        "target_customer": profile.target_customer,
        "region": profile.region,
        "price_minimum": price.minimum if price else None,
        "price_maximum": price.maximum if price else None,
        "price_currency": price.currency if price else None,
        "competitors": json.dumps(profile.competitors),
        "additional_context": profile.additional_context,
        "updated_at": updated_at,
    }


def _profile_from_row(row) -> ProductProfile:
    price_range = None
    if row.price_minimum is not None and row.price_maximum is not None and row.price_currency:
        from app.schemas import PriceRange

        price_range = PriceRange(
            minimum=row.price_minimum,
            maximum=row.price_maximum,
            currency=row.price_currency,
        )
    return ProductProfile(
        product_name=row.product_name,
        product_description=row.product_description or "",
        target_customer=row.target_customer or "",
        region=row.region or "",
        price_range=price_range,
        competitors=json.loads(row.competitors or "[]"),
        additional_context=row.additional_context,
    )


class SqlWorkspaceRepository:
    def __init__(self, database_url: str) -> None:
        if database_url == "memory":
            raise ValueError("SqlWorkspaceRepository requires a database URL.")
        kwargs: dict = {}
        if database_url.startswith("sqlite"):
            kwargs["poolclass"] = StaticPool
            kwargs["connect_args"] = {"check_same_thread": False}
        self._engine: Engine = create_engine(database_url, **kwargs)
        _metadata.create_all(self._engine)
        self._lock = asyncio.Lock()

    async def ensure_personal_organization(self, user_id: str) -> str:
        organization_id = f"org-{user_id}"
        async with self._lock:
            with self._engine.begin() as connection:
                existing = connection.execute(
                    select(_organization_members.c.user_id).where(
                        _organization_members.c.organization_id == organization_id,
                        _organization_members.c.user_id == user_id,
                    )
                ).first()
                if existing is not None:
                    return organization_id
                org = connection.execute(
                    select(_organizations.c.id).where(_organizations.c.id == organization_id)
                ).first()
                timestamp = _now()
                if org is None:
                    connection.execute(insert(_organizations).values(
                        id=organization_id,
                        name="Personal workspace",
                        created_at=timestamp,
                    ))
                connection.execute(insert(_organization_members).values(
                    organization_id=organization_id,
                    user_id=user_id,
                    role="owner",
                    created_at=timestamp,
                ))
        return organization_id

    async def create_project(self, project: Project, user_id: str) -> None:
        async with self._lock:
            with self._engine.begin() as connection:
                membership = connection.execute(
                    select(_organization_members.c.user_id).where(
                        _organization_members.c.organization_id == project.organization_id,
                        _organization_members.c.user_id == user_id,
                    )
                ).first()
                if membership is None:
                    raise PermissionError("project organization is not accessible")
                connection.execute(insert(_projects).values(
                    id=project.id,
                    organization_id=project.organization_id,
                    created_by=user_id,
                    name=project.name,
                    created_at=project.created_at,
                    updated_at=project.updated_at,
                ))
                connection.execute(insert(_product_profiles).values(
                    **_profile_values(project.id, project.product_profile, project.updated_at)
                ))

    def _project_query(self):
        return (
            select(
                _projects.c.id,
                _projects.c.organization_id,
                _projects.c.name,
                _projects.c.created_at,
                _projects.c.updated_at,
                _product_profiles.c.product_name,
                _product_profiles.c.product_description,
                _product_profiles.c.target_customer,
                _product_profiles.c.region,
                _product_profiles.c.price_minimum,
                _product_profiles.c.price_maximum,
                _product_profiles.c.price_currency,
                _product_profiles.c.competitors,
                _product_profiles.c.additional_context,
            )
            .join(_product_profiles, _product_profiles.c.project_id == _projects.c.id)
            .join(_organization_members, _organization_members.c.organization_id == _projects.c.organization_id)
        )

    @staticmethod
    def _project_from_row(row) -> Project:
        return Project(
            id=row.id,
            organization_id=row.organization_id,
            name=row.name,
            product_profile=_profile_from_row(row),
            created_at=_utc(row.created_at) or _now(),
            updated_at=_utc(row.updated_at) or _now(),
        )

    async def get_project(self, project_id: str, user_id: str) -> Project | None:
        async with self._lock:
            with self._engine.connect() as connection:
                row = connection.execute(
                    self._project_query().where(
                        _projects.c.id == project_id,
                        _organization_members.c.user_id == user_id,
                    )
                ).first()
            return self._project_from_row(row) if row else None

    async def list_projects(self, user_id: str) -> list[Project]:
        async with self._lock:
            with self._engine.connect() as connection:
                rows = connection.execute(
                    self._project_query()
                    .where(_organization_members.c.user_id == user_id)
                    .order_by(_projects.c.updated_at.desc())
                ).all()
            return [self._project_from_row(row) for row in rows]

    async def update_project(self, project: Project, user_id: str) -> bool:
        async with self._lock:
            with self._engine.begin() as connection:
                existing = connection.execute(
                    self._project_query().where(
                        _projects.c.id == project.id,
                        _organization_members.c.user_id == user_id,
                    )
                ).first()
                if existing is None:
                    return False
                connection.execute(
                    update(_projects).where(_projects.c.id == project.id).values(
                        name=project.name,
                        updated_at=project.updated_at,
                    )
                )
                connection.execute(
                    update(_product_profiles).where(_product_profiles.c.project_id == project.id).values(
                        **_profile_values(project.id, project.product_profile, project.updated_at)
                    )
                )
        return True

    def _conversation_query(self):
        return (
            select(_conversations)
            .join(_projects, _projects.c.id == _conversations.c.project_id)
            .join(_organization_members, _organization_members.c.organization_id == _projects.c.organization_id)
        )

    @staticmethod
    def _conversation_from_row(row) -> Conversation:
        return Conversation(
            id=row.id,
            project_id=row.project_id,
            title=row.title,
            summary=row.summary,
            created_at=_utc(row.created_at) or _now(),
            updated_at=_utc(row.updated_at) or _now(),
        )

    @staticmethod
    def _message_from_row(row) -> Message:
        return Message(
            id=row.id,
            conversation_id=row.conversation_id,
            role=row.role if row.role in {"user", "assistant", "system"} else "assistant",
            content=row.content,
            intent=ConversationIntent(row.intent) if row.intent else None,
            provider=row.provider,
            created_at=_utc(row.created_at) or _now(),
        )

    async def create_conversation(self, conversation: Conversation, user_id: str) -> bool:
        async with self._lock:
            with self._engine.begin() as connection:
                project_row = connection.execute(
                    select(_projects.c.id)
                    .join(_organization_members, _organization_members.c.organization_id == _projects.c.organization_id)
                    .where(_projects.c.id == conversation.project_id, _organization_members.c.user_id == user_id)
                ).first()
                if project_row is None:
                    return False
                connection.execute(insert(_conversations).values(
                    id=conversation.id,
                    project_id=conversation.project_id,
                    title=conversation.title,
                    summary=conversation.summary,
                    created_at=conversation.created_at,
                    updated_at=conversation.updated_at,
                ))
        return True

    async def get_conversation(self, conversation_id: str, user_id: str) -> Conversation | None:
        async with self._lock:
            with self._engine.connect() as connection:
                row = connection.execute(
                    self._conversation_query().where(
                        _conversations.c.id == conversation_id,
                        _organization_members.c.user_id == user_id,
                    )
                ).first()
            return self._conversation_from_row(row) if row else None

    async def list_conversations(self, project_id: str, user_id: str) -> list[Conversation] | None:
        async with self._lock:
            with self._engine.connect() as connection:
                accessible_project = connection.execute(
                    select(_projects.c.id)
                    .join(_organization_members, _organization_members.c.organization_id == _projects.c.organization_id)
                    .where(_projects.c.id == project_id, _organization_members.c.user_id == user_id)
                ).first()
                if accessible_project is None:
                    return None
                rows = connection.execute(
                    select(_conversations)
                    .where(_conversations.c.project_id == project_id)
                    .order_by(_conversations.c.updated_at.desc())
                ).all()
            return [self._conversation_from_row(row) for row in rows]

    async def update_conversation(self, conversation: Conversation) -> None:
        async with self._lock:
            with self._engine.begin() as connection:
                connection.execute(
                    update(_conversations).where(_conversations.c.id == conversation.id).values(
                        title=conversation.title,
                        summary=conversation.summary,
                        updated_at=conversation.updated_at,
                    )
                )

    async def add_message(self, message: Message, user_id: str) -> bool:
        async with self._lock:
            with self._engine.begin() as connection:
                row = connection.execute(
                    self._conversation_query().where(
                        _conversations.c.id == message.conversation_id,
                        _organization_members.c.user_id == user_id,
                    )
                ).first()
                if row is None:
                    return False
                connection.execute(insert(_messages).values(
                    id=message.id,
                    conversation_id=message.conversation_id,
                    role=message.role,
                    content=message.content,
                    intent=message.intent.value if message.intent else None,
                    provider=message.provider,
                    created_at=message.created_at,
                ))
        return True

    async def list_messages(self, conversation_id: str, user_id: str) -> list[Message] | None:
        async with self._lock:
            with self._engine.connect() as connection:
                accessible = connection.execute(
                    self._conversation_query().where(
                        _conversations.c.id == conversation_id,
                        _organization_members.c.user_id == user_id,
                    )
                ).first()
                if accessible is None:
                    return None
                rows = connection.execute(
                    select(_messages)
                    .where(_messages.c.conversation_id == conversation_id)
                    .order_by(_messages.c.seq.asc())
                ).all()
            return [self._message_from_row(row) for row in rows]
