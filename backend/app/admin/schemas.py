"""Admin API contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas import ApiModel


class ApprovalUpdate(ApiModel):
    status: Literal["pending", "approved", "rejected"]


class UserInfo(ApiModel):
    id: str
    email: str
    role: str
    approval_status: str
    created_at: datetime | None = None


class UsageSummary(ApiModel):
    registered_users: int = Field(ge=0)
    pending_users: int = Field(ge=0)
    runs_created: int = Field(ge=0)
    audit_events: int = Field(ge=0)


class AdminHealth(ApiModel):
    status: str
    database: str
    audit_store: str
    worker_mode: str
