"""Email/password authentication with short-lived signed tokens.

Passwords are hashed with bcrypt, tokens are JWTs signed with AUTH_SECRET, and
the token subject is the user id used as the run owner_id. There is no
X-User-ID fallback: every run route requires a valid bearer token.
"""

from __future__ import annotations

import asyncio
import re
import time
import uuid
from dataclasses import dataclass
from typing import Protocol

import bcrypt
import jwt
from sqlalchemy import Column, MetaData, String, Table, create_engine, select
from sqlalchemy.pool import StaticPool

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class InvalidCredentials(Exception):
    """Email or password is wrong, or the token is missing or invalid."""


class EmailAlreadyRegistered(Exception):
    pass


class RegistrationInvalid(Exception):
    pass


@dataclass(frozen=True)
class AuthSession:
    user_id: str
    email: str
    token: str


class UserRepository(Protocol):
    async def create(self, email: str, password_hash: str) -> str: ...

    async def find_by_email(self, email: str) -> tuple[str, str] | None:
        """Return (user_id, password_hash) or None."""


class MemoryUserRepository:
    def __init__(self) -> None:
        self._users: dict[str, tuple[str, str]] = {}  # email -> (user_id, hash)
        self._lock = asyncio.Lock()

    async def create(self, email: str, password_hash: str) -> str:
        async with self._lock:
            key = email.strip().lower()
            if key in self._users:
                raise EmailAlreadyRegistered(email)
            user_id = f"user-{uuid.uuid4().hex[:12]}"
            self._users[key] = (user_id, password_hash)
            return user_id

    async def find_by_email(self, email: str) -> tuple[str, str] | None:
        async with self._lock:
            return self._users.get(email.strip().lower())


class SqliteUserRepository:
    def __init__(self, database_url: str) -> None:
        kwargs: dict = {}
        if database_url.startswith("sqlite"):
            kwargs["poolclass"] = StaticPool
            kwargs["connect_args"] = {"check_same_thread": False}
        self._engine = create_engine(database_url, **kwargs)
        metadata = MetaData()
        self._users_table = Table(
            "users",
            metadata,
            Column("id", String, primary_key=True),
            Column("email", String, nullable=False, unique=True, index=True),
            Column("password_hash", String, nullable=False),
        )
        metadata.create_all(self._engine)
        self._lock = asyncio.Lock()

    async def create(self, email: str, password_hash: str) -> str:
        async with self._lock:
            key = email.strip().lower()
            existing = self._find(key)
            if existing is not None:
                raise EmailAlreadyRegistered(email)
            user_id = f"user-{uuid.uuid4().hex[:12]}"
            with self._engine.begin() as connection:
                connection.execute(self._users_table.insert().values(
                    id=user_id, email=key, password_hash=password_hash,
                ))
            return user_id

    async def find_by_email(self, email: str) -> tuple[str, str] | None:
        async with self._lock:
            return self._find(email.strip().lower())

    def _find(self, key: str) -> tuple[str, str] | None:
        with self._engine.connect() as connection:
            row = connection.execute(
                select(self._users_table.c.id, self._users_table.c.password_hash)
                .where(self._users_table.c.email == key)
            ).first()
        return (row[0], row[1]) if row else None


class AuthService:
    def __init__(self, repository: UserRepository, secret: str, token_hours: int = 24) -> None:
        self.repository = repository
        self._secret = secret
        self._token_hours = token_hours

    async def register(self, email: str, password: str) -> AuthSession:
        self._validate(email, password)
        password_hash = hash_password(password)
        user_id = await self.repository.create(email, password_hash)
        return AuthSession(user_id=user_id, email=email.strip().lower(), token=self.issue_token(user_id))

    async def login(self, email: str, password: str) -> AuthSession:
        found = await self.repository.find_by_email(email or "")
        if found is None or not verify_password(password, found[1]):
            raise InvalidCredentials("Email or password is incorrect.")
        return AuthSession(user_id=found[0], email=email.strip().lower(), token=self.issue_token(found[0]))

    def issue_token(self, user_id: str) -> str:
        now = int(time.time())
        return jwt.encode(
            {"sub": user_id, "iat": now, "exp": now + self._token_hours * 3600},
            self._secret,
            algorithm="HS256",
        )

    def verify_token(self, token: str) -> str:
        try:
            payload = jwt.decode(token, self._secret, algorithms=["HS256"])
        except jwt.PyJWTError as error:
            raise InvalidCredentials("The session token is missing or invalid.") from error
        subject = payload.get("sub")
        if not subject:
            raise InvalidCredentials("The session token is missing or invalid.")
        return str(subject)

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
