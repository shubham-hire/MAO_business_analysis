"""Explicitly grant admin role to an existing user (no default admin credentials).

Usage:
    PYTHONPATH=backend python backend/scripts/make_admin.py founder@example.com
"""

from __future__ import annotations

import asyncio
import sys

from app.config import Settings, build_auth_service


async def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: make_admin.py <email>")
    email = sys.argv[1].strip().lower()
    settings = Settings.from_env()
    if settings.database_url == "memory":
        raise SystemExit("DATABASE_URL must point to a persistent database for admin bootstrap.")
    service = build_auth_service(settings)
    record = await service.repository.find_by_email(email)
    if record is None:
        raise SystemExit(f"No registered user with email {email}.")
    updated = await service.repository.update_role(record.id, "admin")
    if updated is not None and updated.approval_status != "approved":
        updated = await service.repository.update_status(record.id, "approved")
    print(f"Admin enabled for {updated.email} ({updated.id}, {updated.approval_status})")


if __name__ == "__main__":
    asyncio.run(main())
