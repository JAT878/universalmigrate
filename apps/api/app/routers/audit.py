"""Audit log endpoints — read-only."""
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.deps import get_current_user
from ..core.rbac import Permission, has_permission
from ..database import get_db
from ..models.audit import AuditEvent
from ..models.user import OrganizationMembership, User
from ..schemas.audit import AuditEventResponse

router = APIRouter(prefix="/organizations/{org_id}/audit", tags=["audit"])


@router.get("", response_model=List[AuditEventResponse])
async def list_audit_events(
    org_id: uuid.UUID,
    project_id: Optional[uuid.UUID] = None,
    action: Optional[str] = None,
    page: int = 1,
    page_size: int = 50,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[AuditEventResponse]:
    # Verify membership and AUDIT_READ permission
    result = await db.execute(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == org_id,
            OrganizationMembership.user_id == current_user.id,
        )
    )
    membership = result.scalar_one_or_none()
    if not membership:
        raise HTTPException(status_code=403, detail="Not a member")
    if not has_permission(membership.role, Permission.AUDIT_READ):
        raise HTTPException(status_code=403, detail="Permission denied: audit:read")

    query = (
        select(AuditEvent)
        .where(AuditEvent.organization_id == org_id)
        .order_by(AuditEvent.timestamp.desc())
    )
    if project_id:
        query = query.where(AuditEvent.project_id == project_id)
    if action:
        query = query.where(AuditEvent.action == action.upper())

    offset = (page - 1) * page_size
    query = query.offset(offset).limit(min(page_size, 200))

    events = await db.execute(query)
    return [AuditEventResponse.model_validate(e) for e in events.scalars().all()]
