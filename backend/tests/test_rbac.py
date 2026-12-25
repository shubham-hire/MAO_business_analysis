"""RBAC, approval workflow, JWT rotation and admin route tests."""

from __future__ import annotations

import jwt
import pytest
from fastapi.testclient import TestClient

from app.auth import AuthService, InvalidCredentials, MemoryUserRepository
from app.config import Settings
from app.main import create_app


def make_client(database_url: str, **env: str) -> TestClient:
    values = {
        "DATABASE_URL": database_url,
        "AUTH_SECRET": "new-active-secret-at-least-32-chars",
        "AUTH_TOKEN_HOURS": "24",
        "REQUIRE_APPROVAL": "true",
        "ADMIN_EMAILS": "admin@example.com",
    }
    values.update(env)
    settings = Settings.from_env(values)
    return TestClient(create_app(settings=settings))


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def register(client: TestClient, email: str, password: str = "password123"):
    return client.post("/auth/register", json={"email": email, "password": password})


def test_approval_workflow_admin_routes_and_audit(tmp_path) -> None:
    client = make_client(f"sqlite:///{tmp_path}/rbac.db")
    pending = register(client, "founder@example.com")
    assert pending.status_code == 201, pending.text
    assert pending.json()["role"] == "user"
    assert pending.json()["approvalStatus"] == "pending"
    denied_login = client.post(
        "/auth/login", json={"email": "founder@example.com", "password": "password123"}
    )
    assert denied_login.status_code == 403
    assert denied_login.json()["error"]["code"] == "account_not_approved"

    pending_token = pending.json()["token"]
    assert client.get("/projects", headers=auth(pending_token)).status_code == 403

    admin = register(client, "admin@example.com")
    assert admin.status_code == 201
    assert admin.json()["role"] == "admin"
    assert admin.json()["approvalStatus"] == "approved"
    admin_headers = auth(admin.json()["token"])

    users = client.get("/admin/users", headers=admin_headers)
    assert users.status_code == 200
    pending_id = pending.json()["userId"]
    assert next(item for item in users.json() if item["id"] == pending_id)["approvalStatus"] == "pending"

    approved = client.post(
        f"/admin/users/{pending_id}/approval",
        json={"status": "approved"},
        headers=admin_headers,
    )
    assert approved.status_code == 200
    assert approved.json()["approvalStatus"] == "approved"

    # The old pending token immediately gains access once status is approved;
    # role/status are re-read from the user store on every request.
    assert client.get("/projects", headers=auth(pending_token)).status_code == 200
    user_login = client.post(
        "/auth/login", json={"email": "founder@example.com", "password": "password123"}
    )
    assert user_login.status_code == 200

    assert client.get("/admin/users", headers=auth(user_login.json()["token"])).status_code == 403
    assert client.get("/admin/audit-logs", headers=admin_headers).status_code == 200
    assert client.get("/admin/usage", headers=admin_headers).json()["registeredUsers"] == 2
    assert client.get("/admin/health", headers=admin_headers).json()["status"] == "ok"
    audit = client.get("/admin/audit-logs", headers=admin_headers).json()
    assert any(item["action"] == "admin.user_approval" for item in audit)
    assert any(item["action"] == "security.permission_denied" for item in audit)

    project = client.post("/projects", json={"name": "RBAC project"}, headers=auth(user_login.json()["token"])).json()
    assert client.get(
        f"/projects/{project['id']}/audit-logs", headers=auth(user_login.json()["token"])
    ).status_code == 200
    other = register(client, "other@example.com")
    client.post(f"/admin/users/{other.json()['userId']}/approval", json={"status": "approved"}, headers=admin_headers)
    other_login = client.post(
        "/auth/login", json={"email": "other@example.com", "password": "password123"}
    ).json()
    assert client.get(
        f"/projects/{project['id']}/audit-logs", headers=auth(other_login["token"])
    ).status_code == 404
    client.close()


def test_jwt_rotation_and_revocation() -> None:
    old_secret = "previous-secret-at-least-32-chars-long"
    service = AuthService(
        MemoryUserRepository(),
        secret="new-active-secret-at-least-32-chars",
        token_hours=1,
        previous_secrets=(old_secret,),
    )
    token = jwt.encode(
        {"sub": "user-legacy", "iat": 1700000000, "exp": 4102444800},
        old_secret,
        algorithm="HS256",
    )
    assert service.verify_token(token) == "user-legacy"
    with pytest.raises(InvalidCredentials):
        service.verify_token("invalid.jwt.token")


def test_default_self_registration_approved(tmp_path) -> None:
    client = make_client(
        f"sqlite:///{tmp_path}/open.db",
        REQUIRE_APPROVAL="false",
        ADMIN_EMAILS="",
    )
    registered = register(client, "open@example.com")
    assert registered.status_code == 201
    assert registered.json()["approvalStatus"] == "approved"
    assert client.get("/projects", headers=auth(registered.json()["token"])).status_code == 200
    client.close()
