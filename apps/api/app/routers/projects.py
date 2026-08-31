"""Project lifecycle endpoints."""
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import audit as audit_svc
from ..core.deps import get_client_ip, get_current_user
from ..core.rbac import Permission
from ..database import get_db
from ..models.organization import Organization
from ..models.project import Project, ProjectMember
from ..models.user import OrganizationMembership, User
from ..schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate

router = APIRouter(prefix="/organizations/{org_id}/projects", tags=["projects"])


async def _assert_member(db: AsyncSession, org_id: uuid.UUID, user_id: uuid.UUID) -> str:
    """Return the user's role in the org, or raise 403."""
    result = await db.execute(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == org_id,
            OrganizationMembership.user_id == user_id,
        )
    )
    membership = result.scalar_one_or_none()
    if not membership:
        raise HTTPException(status_code=403, detail="Not a member of this organization")
    return membership.role


@router.get("", response_model=List[ProjectResponse])
async def list_projects(
    org_id: uuid.UUID,
    status_filter: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[ProjectResponse]:
    await _assert_member(db, org_id, current_user.id)

    query = select(Project).where(Project.organization_id == org_id)
    if status_filter:
        query = query.where(Project.status == status_filter.upper())
    query = query.order_by(Project.created_at.desc())

    result = await db.execute(query)
    return [ProjectResponse.model_validate(p) for p in result.scalars().all()]


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ProjectResponse)
async def create_project(
    org_id: uuid.UUID,
    body: ProjectCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    role = await _assert_member(db, org_id, current_user.id)
    from ..core.rbac import has_permission
    if not has_permission(role, Permission.PROJECT_CREATE):
        raise HTTPException(status_code=403, detail="Permission denied: project:create")

    # Verify org exists
    org = await db.get(Organization, org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    expires_at = datetime.now(timezone.utc) + timedelta(days=body.ttl_days)
    project = Project(
        organization_id=org_id,
        name=body.name,
        description=body.description,
        ttl_days=body.ttl_days,
        expires_at=expires_at,
        created_by=current_user.id,
        status="CREATED",
    )
    db.add(project)
    await db.flush()

    # Creator becomes ENGINEER on the project (OWNER-level comes from org role)
    db.add(ProjectMember(project_id=project.id, user_id=current_user.id, role=role))

    await audit_svc.log(
        db,
        "PROJECT_CREATED",
        organization_id=org_id,
        user_id=current_user.id,
        project_id=project.id,
        resource_type="project",
        resource_id=str(project.id),
        source_ip=get_client_ip(request),
        metadata={"name": project.name, "ttl_days": project.ttl_days},
    )
    await db.commit()
    await db.refresh(project)
    return ProjectResponse.model_validate(project)


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    await _assert_member(db, org_id, current_user.id)

    project = await db.get(Project, project_id)
    if not project or project.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Project not found")
    return ProjectResponse.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    body: ProjectUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    role = await _assert_member(db, org_id, current_user.id)
    from ..core.rbac import has_permission
    if not has_permission(role, Permission.PROJECT_UPDATE):
        raise HTTPException(status_code=403, detail="Permission denied: project:update")

    project = await db.get(Project, project_id)
    if not project or project.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Project not found")

    if body.name is not None:
        project.name = body.name
    if body.description is not None:
        project.description = body.description
    if body.ttl_days is not None:
        project.ttl_days = body.ttl_days
        project.expires_at = datetime.now(timezone.utc) + timedelta(days=body.ttl_days)

    await audit_svc.log(
        db,
        "PROJECT_UPDATED",
        organization_id=org_id,
        user_id=current_user.id,
        project_id=project.id,
        resource_type="project",
        resource_id=str(project.id),
        source_ip=get_client_ip(request),
    )
    await db.commit()
    await db.refresh(project)
    return ProjectResponse.model_validate(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    role = await _assert_member(db, org_id, current_user.id)
    from ..core.rbac import has_permission
    if not has_permission(role, Permission.PROJECT_DELETE):
        raise HTTPException(status_code=403, detail="Permission denied: project:delete")

    project = await db.get(Project, project_id)
    if not project or project.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Project not found")

    await audit_svc.log(
        db,
        "PROJECT_DELETED",
        organization_id=org_id,
        user_id=current_user.id,
        project_id=project.id,
        resource_type="project",
        resource_id=str(project.id),
        source_ip=get_client_ip(request),
    )
    await db.delete(project)
    await db.commit()
