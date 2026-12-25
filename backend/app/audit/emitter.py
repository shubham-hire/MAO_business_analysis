"""Optional audit emitter mixin for core services.

Services instantiated directly in tests keep working without an attached
AuditService; production app wiring attaches one to every state-changing
service so audit coverage is complete.
"""

from __future__ import annotations

from typing import Any


class AuditEmitter:
    audit_service: Any = None

    async def _audit(self, action: str, **kwargs: Any) -> None:
        service = getattr(self, "audit_service", None)
        if service is None:
            return
        await service.record(action, **kwargs)
