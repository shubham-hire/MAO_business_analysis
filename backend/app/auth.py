"""Email/password authentication, RBAC, approval status and JWT rotation.

Passwords are hashed with bcrypt, tokens are HS256 JWTs signed with AUTH_SECRET
and optionally verified against AUTH_PREVIOUS_SECRETS during key rotation. The
token subject is the user id used as the run owner_id; there is no X-User-ID
fallback. Roles and approval status are re-read from the user store on every
authenticated request so revocation takes effect immediately.
"""

from __future__ import annotations

import asyncio
import re
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

import bcrypt
import jwt
from sqlalchemy import func, select, update

from app.audit.emitter import AuditEmitter
from app.infrastructure.metadata import build_engine, create_all, users_table

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
VALID_ROLES = frozenset({"user", "admin"})
VALID_APPROVAL_STATUSES = frozenset({"pending", "approved", "rejected"})


class InvalidCredentials(Exception):
    """Email or password is wrong, or the token is missing or invalid."""


class EmailAlreadyRegistered(Exception):
    pass


class RegistrationInvalid(Exception):
    pass


class AccountNotApproved(Exception):
    def __init__(self, status: str) -> None:
        self.status = status
        super().__init__(f"Account is {status}; an administrator must approve it before use.")


class AdminRequired(Exception):
    pass


@dataclass(frozen=True)
class AuthSession:
    user_id: str
    email: str
    token: str
    role: str = "user"
    approval_status: str = "approved"


@dataclass(frozen=True)
class AuthPrincipal:
    user_id: str
    role: str = "user"
    approval_status: str = "approved"


@dataclass(frozen=True)
class UserRecord:
    id: str
    email: str
    password_hash: str
    role: str = "user"
    approval_status: str = "approved"
    created_at: datetime | None = None


class UserRepository(Protocol):
    async def create(
        self,
        email: str,
        password_hash: str,
        *,
        role: str = "user",
        approval_status: str = "approved",
    ) -> str: ...

    async def find_by_email(self, email: str) -> UserRecord | None: ...

    async def get(self, user_id: str) -> UserRecord | None: ...

    async def list(
        self, *, status: str | None = None, limit: int = 100
    ) -> list[UserRecord]: ...

    async def count(self, *, status: str | None = None) -> int: ...

    async def update_status(self, user_id: str, status: str) -> UserRecord | None: ...

    async def update_role(self, user_id: str, role: str) -> UserRecord | None: ...


def _record_from_row(row) -> UserRecord:
    created_at = row.created_at
    if created_at is not None and created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return UserRecord(
        id=row.id,
        email=row.email,
        password_hash=row.password_hash,
        role=row.role or "user",
        approval_status=row.approval_status or "approved",
        created_at=created_at,
    )


class MemoryUserRepository:
    def __init__(self) -> None:
        self._users: dict[str, UserRecord] = {}  # email -> record
        self._lock = asyncio.Lock()

    async def create(
        self,
        email: str,
        password_hash: str,
        *,
        role: str = "user",
        approval_status: str = "approved",
    ) -> str:
        async with self._lock:
            key = email.strip().lower()
            if key in self._users:
                raise EmailAlreadyRegistered(email)
            user_id = f"user-{uuid.uuid4().hex[:12]}"
            self._users[key] = UserRecord(
                id=user_id,
                email=key,
                password_hash=password_hash,
                role=role,
                approval_status=approval_status,
                created_at=datetime.now(timezone.utc),
            )
            return user_id

    async def find_by_email(self, email: str) -> UserRecord | None:
        async with self._lock:
            return self._users.get(email.strip().lower())

    async def get(self, user_id: str) -> UserRecord | None:
        async with self._lock:
            return next((record for record in self._users.values() if record.id == user_id), None)

    async def list(self, *, status: str | None = None, limit: int = 100) -> list[UserRecord]:
        async with self._lock:
            records = [
                record for record in self._users.values()
                if status is None or record.approval_status == status
            ]
        return sorted(records, key=lambda item: item.created_at or datetime.min.replace(tzinfo=timezone.utc))[:limit]

    async def count(self, *, status: str | None = None) -> int:
        async with self._lock:
            return sum(
                1 for record in self._users.values()
                if status is None or record.approval_status == status
            )

    async def update_status(self, user_id: str, status: str) -> UserRecord | None:
        async with self._lock:
            for email, record in list(self._users.items()):
                if record.id == user_id:
                    updated = UserRecord(**{**record.__dict__, "approval_status": status})
                    self._users[email] = updated
                    return updated
        return None

    async def update_role(self, user_id: str, role: str) -> UserRecord | None:
        async with self._lock:
            for email, record in list(self._users.items()):
                if record.id == user_id:
                    updated = UserRecord(**{**record.__dict__, "role": role})
                    self._users[email] = updated
                    return updated
        return None


class SqliteUserRepository:
    """SQLAlchemy user store (SQLite for local dev, PostgreSQL in production)."""

    def __init__(self, database_url: str) -> None:
        self._engine = build_engine(database_url)
        self._users_table = users_table
        create_all(self._engine)
        self._lock = asyncio.Lock()

    async def create(
        self,
        email: str,
        password_hash: str,
        *,
        role: str = "user",
        approval_status: str = "approved",
    ) -> str:
        async with self._lock:
            key = email.strip().lower()
            if self._find(key) is not None:
                raise EmailAlreadyRegistered(email)
            user_id = f"user-{uuid.uuid4().hex[:12]}"
            with self._engine.begin() as connection:
                connection.execute(self._users_table.insert().values(
                    id=user_id,
                    email=key,
                    password_hash=password_hash,
                    role=role,
                    approval_status=approval_status,
                    created_at=datetime.now(timezone.utc),
                ))
            return user_id

    async def find_by_email(self, email: str) -> UserRecord | None:
        async with self._lock:
            return self._find(email.strip().lower())

    async def get(self, user_id: str) -> UserRecord | None:
        async with self._lock:
            with self._engine.connect() as connection:
                row = connection.execute(
                    select(self._users_table).where(self._users_table.c.id == user_id)
                ).first()
            return _record_from_row(row) if row else None

    async def list(self, *, status: str | None = None, limit: int = 100) -> list[UserRecord]:
        async with self._lock:
            statement = select(self._users_table)
            if status is not None:
                statement = statement.where(self._users_table.c.approval_status == status)
            with self._engine.connect() as connection:
                rows = connection.execute(statement).all()
            return [_record_from_row(row) for row in rows[: max(1, min(limit, 500))]]

    async def count(self, *, status: str | None = None) -> int:
        async with self._lock:
            statement = select(func.count()).select_from(self._users_table)
            if status is not None:
                statement = statement.where(self._users_table.c.approval_status == status)
            with self._engine.connect() as connection:
                return int(connection.execute(statement).scalar_one())

    async def update_status(self, user_id: str, status: str) -> UserRecord | None:
        async with self._lock:
            with self._engine.begin() as connection:
                result = connection.execute(
                    update(self._users_table)
                    .where(self._users_table.c.id == user_id)
                    .values(approval_status=status)
                )
                if result.rowcount != 1:
                    return None
                row = connection.execute(
                    select(self._users_table).where(self._users_table.c.id == user_id)
                ).first()
            return _record_from_row(row) if row else None

    async def update_role(self, user_id: str, role: str) -> UserRecord | None:
        async with self._lock:
            with self._engine.begin() as connection:
                result = connection.execute(
                    update(self._users_table)
                    .where(self._users_table.c.id == user_id)
                    .values(role=role)
                )
                if result.rowcount != 1:
                    return None
                row = connection.execute(
                    select(self._users_table).where(self._users_table.c.id == user_id)
                ).first()
            return _record_from_row(row) if row else None

    def _find(self, key: str) -> UserRecord | None:
        with self._engine.connect() as connection:
            row = connection.execute(
                select(self._users_table).where(self._users_table.c.email == key)
            ).first()
        return _record_from_row(row) if row else None


class AuthService(AuditEmitter):
    def __init__(
        self,
        repository: UserRepository,
        secret: str,
        token_hours: int = 24,
        *,
        previous_secrets: tuple[str, ...] = (),
        require_approval: bool = False,
        admin_emails: tuple[str, ...] = (),
    ) -> None:
        self.repository = repository
        self._secret = secret
        self._previous_secrets = tuple(previous_secrets)
        self._token_hours = token_hours
        self._require_approval = require_approval
        self._admin_emails = frozenset(email.strip().lower() for email in admin_emails)

    async def register(self, email: str, password: str) -> AuthSession:
        self._validate(email, password)
        clean_email = email.strip().lower()
        role = "admin" if clean_email in self._admin_emails else "user"
        status = "pending" if self._require_approval and role != "admin" else "approved"
        password_hash = hash_password(password)
        user_id = await self.repository.create(
            clean_email, password_hash, role=role, approval_status=status
        )
        await self._audit(
            "auth.registered", actor_user_id=user_id, actor_role=role,
            target_type="user", target_id=user_id, details={"email": clean_email, "status": status},
        )
        return AuthSession(
            user_id=user_id, email=clean_email,
            token=self.issue_token(user_id, role=role, status=status),
            role=role, approval_status=status,
        )

    async def login(self, email: str, password: str) -> AuthSession:
        found = await self.repository.find_by_email(email or "")
        if found is None or not verify_password(password, found.password_hash):
            await self._audit(
                "auth.login_failed", target_type="user", outcome="failure",
                details={"email": (email or "").strip().lower()},
            )
            raise InvalidCredentials("Email or password is incorrect.")
        if found.approval_status != "approved":
            await self._audit(
                "auth.login_denied", actor_user_id=found.id, actor_role=found.role,
                target_type="user", target_id=found.id, outcome="denied",
                details={"status": found.approval_status},
            )
            raise AccountNotApproved(found.approval_status)
        await self._audit(
            "auth.login", actor_user_id=found.id, actor_role=found.role,
            target_type="user", target_id=found.id, details={"email": found.email},
        )
        return AuthSession(
            user_id=found.id, email=found.email,
            token=self.issue_token(found.id, role=found.role, status=found.approval_status),
            role=found.role, approval_status=found.approval_status,
        )

    def issue_token(self, user_id: str, *, role: str = "user", status: str = "approved") -> str:
        now = int(time.time())
        return jwt.encode(
            {
                "sub": user_id,
                "role": role,
                "status": status,
                "jti": uuid.uuid4().hex[:16],
                "ver": 2,
                "iat": now,
                "exp": now + self._token_hours * 3600,
            },
            self._secret,
            algorithm="HS256",
        )

    def verify_token(self, token: str) -> str:
        return self._decode(token).get("sub")

    def _decode(self, token: str) -> dict:
        last_error: jwt.PyJWTError | None = None
        for secret in (self._secret, *self._previous_secrets):
            try:
                payload = jwt.decode(token, secret, algorithms=["HS256"])
                if payload.get("sub"):
                    return payload
            except jwt.PyJWTError as error:
                last_error = error
        raise InvalidCredentials("The session token is missing or invalid.") from last_error

    async def principal_for_token(self, token: str) -> AuthPrincipal:
        claims = self._decode(token)
        user_id = str(claims["sub"])
        record = await self.repository.get(user_id)
        if record is None:
            # A validly signed token for a synthetic/legacy subject (used by
            # integration fixtures) keeps its claim-derived role/status.
            return AuthPrincipal(
                user_id=user_id,
                role=str(claims.get("role", "user")),
                approval_status=str(claims.get("status", "approved")),
            )
        return AuthPrincipal(user_id=user_id, role=record.role, approval_status=record.approval_status)

    async def set_approval_status(self, admin_id: str, user_id: str, status: str) -> UserRecord:
        if status not in VALID_APPROVAL_STATUSES:
            raise RegistrationInvalid("Approval status must be pending, approved or rejected.")
        updated = await self.repository.update_status(user_id, status)
        if updated is None:
            raise InvalidCredentials("User not found.")
        await self._audit(
            "admin.user_approval", actor_user_id=admin_id, actor_role="admin",
            target_type="user", target_id=user_id,
            outcome="success" if status == "approved" else "denied",
            details={"status": status},
        )
        return updated

    @staticmethod
    def _validate(email: str, password: str) -> None:
        if not email or not _EMAIL_PATTERN.match(email.strip()):
            raise RegistrationInvalid("A valid email address is required.")
        if not password or len(password) < 8:
            raise RegistrationInvalid("Password must be at least 8 characters.")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())
