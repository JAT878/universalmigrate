"""Audit logging — write immutable AuditEvent rows."""
import uuid
from typing import Any, Dict, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from ..models.audit import AuditEvent


async def log(
    db: AsyncSession,
    action: str,
    *,
    organization_id: Optional[uuid.UUID] = None,
    user_id: Optional[uuid.UUID] = None,
    project_id: Optional[uuid.UUID] = None,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    result: str = "SUCCESS",
    source_ip: Optional[str] = None,
    user_agent: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    """Append a single audit event; never raises (audit must not break the caller)."""
    # Metadata must never contain secrets or raw customer data.
    try:
        event = AuditEvent(
            action=action,
            organization_id=organization_id,
            user_id=user_id,
            project_id=project_id,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id else None,
            result=result,
            source_ip=source_ip,
            user_agent=user_agent,
            event_metadata=metadata,
        )
        db.add(event)
        await db.flush()
    except Exception:
        # Audit failure must never surface to callers or break the request.
        pass
