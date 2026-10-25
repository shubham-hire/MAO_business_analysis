"""Unit tests for the auth primitives (hashing and tokens)."""

from __future__ import annotations

import pytest

from app.auth import (
    AuthService,
    EmailAlreadyRegistered,
    InvalidCredentials,
    MemoryUserRepository,
    RegistrationInvalid,
    hash_password,
    verify_password,
)
from app.config import Settings, build_auth_service


def test_password_hash_round_trip() -> None:
    hashed = hash_password("correct horse battery staple")

    assert hashed != "correct horse battery staple"
    assert verify_password("correct horse battery staple", hashed) is True
    assert verify_password("wrong password", hashed) is False
    # Hashes are salted: the same password never produces the same digest.
    assert hash_password("correct horse battery staple") != hashed


@pytest.mark.asyncio
async def test_register_login_and_duplicate_email() -> None:
    service = AuthService(MemoryUserRepository(), secret="test-secret", token_hours=1)

    session = await service.register("Founder@Example.com ", "password123")
    assert session.email == "founder@example.com"  # normalized
    assert session.user_id and session.token

    with pytest.raises(EmailAlreadyRegistered):
        await service.register("founder@example.com", "password123")

    logged_in = await service.login("Founder@Example.com", "password123")
    assert logged_in.user_id == session.user_id

    with pytest.raises(InvalidCredentials):
        await service.login("founder@example.com", "wrong-password")
    with pytest.raises(InvalidCredentials):
        await service.login("unknown@example.com", "password123")


def test_token_issue_and_verify() -> None:
    service = AuthService(MemoryUserRepository(), secret="test-secret", token_hours=1)

    token = service.issue_token("user-abc")
    assert service.verify_token(token) == "user-abc"

    with pytest.raises(InvalidCredentials):
        service.verify_token("not-a-token")
    with pytest.raises(InvalidCredentials):
        service.verify_token("")
    # A token signed with a different secret must be rejected.
    other = AuthService(MemoryUserRepository(), secret="other-secret", token_hours=1)
    with pytest.raises(InvalidCredentials):
        other.verify_token(token)


def test_expired_token_is_rejected() -> None:
    service = AuthService(MemoryUserRepository(), secret="test-secret", token_hours=-1)
    expired = service.issue_token("user-abc")

    with pytest.raises(InvalidCredentials):
        service.verify_token(expired)


@pytest.mark.asyncio
@pytest.mark.parametrize("email,password", [
    ("not-an-email", "password123"),
    ("", "password123"),
    ("user@example.com", ""),
    ("user@example.com", "short"),
])
async def test_registration_validation_rejects_bad_input(email: str, password: str) -> None:
    service = AuthService(MemoryUserRepository(), secret="test-secret", token_hours=1)

    with pytest.raises(RegistrationInvalid):
        await service.register(email, password)


def test_build_auth_service_picks_memory_store_for_memory_database() -> None:
    settings = Settings.from_env({"DATABASE_URL": "memory"})
    service = build_auth_service(settings)
    assert isinstance(service.repository, MemoryUserRepository)
