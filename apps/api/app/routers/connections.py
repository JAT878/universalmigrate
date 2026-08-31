"""Connections router — CRUD + test + introspect.

Credentials are write-only: accepted on create/update, never returned.
All credential operations are audit-logged without the credential values.
"""
import uuid
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..connectors.factory import build_connector
from ..core import audit as audit_svc
from ..core.crypto import encrypt
from ..core.deps import RequirePermission, get_client_ip, get_current_user
from ..core.rbac import Permission
from ..core.urm import URMSchema
from ..database import get_db
from ..models.connection import Connection
from ..models.organization import Organization
from ..models.user import OrganizationMembership, User
from ..schemas.connection import (
    ConnectionCreate,
    ConnectionResponse,
    ConnectionTestResult,
    ConnectionUpdate,
    IntrospectResponse,
    URMColumnOut,
    URMTableOut,
)

router = APIRouter(tags=["connections"])

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _get_org_or_404(org_id: uuid.UUID, db: AsyncSession) -> Organization:
    org = await db.get(Organization, org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organisation not found")
    return org


async def _get_membership(
    org_id: uuid.UUID, user_id: uuid.UUID, db: AsyncSession
) -> OrganizationMembership:
    result = await db.execute(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == org_id,
            OrganizationMembership.user_id == user_id,
        )
    )
    m = result.scalar_one_or_none()
    if not m:
        raise HTTPException(status_code=403, detail="Not a member of this organisation")
    return m


async def _get_connection_or_404(
    conn_id: uuid.UUID, org_id: uuid.UUID, db: AsyncSession
) -> Connection:
    result = await db.execute(
        select(Connection).where(
            Connection.id == conn_id,
            Connection.organization_id == org_id,
        )
    )
    conn = result.scalar_one_or_none()
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")
    return conn


def _urm_to_response(urm: URMSchema) -> IntrospectResponse:
    tables = []
    for t in urm.tables:
        cols = [
            URMColumnOut(
                name=c.name,
                universal_type=c.universal_type.value,
                nullable=c.nullable,
                is_primary_key=c.is_primary_key,
                is_auto_increment=c.is_auto_increment,
                length=c.length,
                precision=c.precision,
                scale=c.scale,
                extra=c.extra,
            )
            for c in t.columns
        ]
        tables.append(
            URMTableOut(
                name=t.name,
                schema_name=t.db_schema,
                columns=cols,
                primary_key=t.primary_key,
                unique_constraints=t.unique_constraints,
                foreign_keys=[fk.model_dump() for fk in t.foreign_keys],
                check_constraints=[c.model_dump() for c in t.check_constraints],
                indexes=[i.model_dump() for i in t.indexes],
            )
        )
    return IntrospectResponse(
        engine_type=urm.engine_type,
        source_schema=urm.source_schema,
        tables=tables,
        warnings=[w.model_dump() for w in urm.warnings],
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get("/organizations/{org_id}/connections", response_model=List[ConnectionResponse])
async def list_connections(
    org_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[ConnectionResponse]:
    await _get_org_or_404(org_id, db)
    await _get_membership(org_id, current_user.id, db)

    result = await db.execute(
        select(Connection)
        .where(Connection.organization_id == org_id)
        .order_by(Connection.created_at)
    )
    return list(result.scalars().all())


@router.post(
    "/organizations/{org_id}/connections",
    response_model=ConnectionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_connection(
    org_id: uuid.UUID,
    body: ConnectionCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    _: None = Depends(RequirePermission(Permission.PROJECT_CREATE)),
    db: AsyncSession = Depends(get_db),
) -> ConnectionResponse:
    await _get_org_or_404(org_id, db)
    await _get_membership(org_id, current_user.id, db)

    encrypted = encrypt(body.password) if body.password else None

    conn = Connection(
        organization_id=org_id,
        created_by=current_user.id,
        name=body.name,
        engine_type=body.engine_type,
        host=body.host,
        port=body.port,
        database_name=body.database_name,
        username=body.username,
        password_encrypted=encrypted,
        ssl_mode=body.ssl_mode,
        extra_params=body.extra_params,
    )
    db.add(conn)
    await db.flush()

    await audit_svc.log(
        db,
        "CONNECTION_CREATE",
        organization_id=org_id,
        user_id=current_user.id,
        resource_type="connection",
        resource_id=str(conn.id),
        source_ip=get_client_ip(request),
        # Metadata must NEVER include host, password, or username
        metadata={"engine_type": conn.engine_type, "name": conn.name},
    )
    await db.commit()
    await db.refresh(conn)
    return conn


@router.get("/organizations/{org_id}/connections/{conn_id}", response_model=ConnectionResponse)
async def get_connection(
    org_id: uuid.UUID,
    conn_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConnectionResponse:
    await _get_membership(org_id, current_user.id, db)
    return await _get_connection_or_404(conn_id, org_id, db)


@router.patch("/organizations/{org_id}/connections/{conn_id}", response_model=ConnectionResponse)
async def update_connection(
    org_id: uuid.UUID,
    conn_id: uuid.UUID,
    body: ConnectionUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    _: None = Depends(RequirePermission(Permission.PROJECT_UPDATE)),
    db: AsyncSession = Depends(get_db),
) -> ConnectionResponse:
    await _get_membership(org_id, current_user.id, db)
    conn = await _get_connection_or_404(conn_id, org_id, db)

    if body.name is not None:
        conn.name = body.name
    if body.host is not None:
        conn.host = body.host
    if body.port is not None:
        conn.port = body.port
    if body.database_name is not None:
        conn.database_name = body.database_name
    if body.username is not None:
        conn.username = body.username
    if body.password is not None:
        conn.password_encrypted = encrypt(body.password)
    if body.ssl_mode is not None:
        conn.ssl_mode = body.ssl_mode
    if body.extra_params is not None:
        conn.extra_params = body.extra_params

    await audit_svc.log(
        db,
        "CONNECTION_UPDATE",
        organization_id=org_id,
        user_id=current_user.id,
        resource_type="connection",
        resource_id=str(conn.id),
        source_ip=get_client_ip(request),
        metadata={"name": conn.name},
    )
    await db.commit()
    await db.refresh(conn)
    return conn


@router.delete(
    "/organizations/{org_id}/connections/{conn_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_connection(
    org_id: uuid.UUID,
    conn_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    _: None = Depends(RequirePermission(Permission.PROJECT_DELETE)),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _get_membership(org_id, current_user.id, db)
    conn = await _get_connection_or_404(conn_id, org_id, db)

    await audit_svc.log(
        db,
        "CONNECTION_DELETE",
        organization_id=org_id,
        user_id=current_user.id,
        resource_type="connection",
        resource_id=str(conn_id),
        source_ip=get_client_ip(request),
        metadata={"name": conn.name, "engine_type": conn.engine_type},
    )
    await db.delete(conn)
    await db.commit()


@router.post(
    "/organizations/{org_id}/connections/{conn_id}/test",
    response_model=ConnectionTestResult,
)
async def test_connection(
    org_id: uuid.UUID,
    conn_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConnectionTestResult:
    await _get_membership(org_id, current_user.id, db)
    conn = await _get_connection_or_404(conn_id, org_id, db)

    connector = build_connector(conn)
    ok, latency_ms, error = await connector.test_connection()

    # Update health fields
    conn.tested_at = datetime.now(timezone.utc)
    conn.last_test_ok = ok
    conn.last_test_error = error  # stored internally; NOT returned to client

    await audit_svc.log(
        db,
        "CONNECTION_TEST",
        organization_id=org_id,
        user_id=current_user.id,
        resource_type="connection",
        resource_id=str(conn_id),
        result="SUCCESS" if ok else "FAILURE",
        source_ip=get_client_ip(request),
        metadata={"latency_ms": round(latency_ms, 2) if latency_ms else None},
    )
    await db.commit()

    return ConnectionTestResult(
        ok=ok,
        latency_ms=latency_ms,
        error=error if not ok else None,  # only return on failure; error is already sanitised
    )


@router.post(
    "/organizations/{org_id}/connections/{conn_id}/introspect",
    response_model=IntrospectResponse,
)
async def introspect_connection(
    org_id: uuid.UUID,
    conn_id: uuid.UUID,
    request: Request,
    schema: str | None = None,
    current_user: User = Depends(get_current_user),
    _: None = Depends(RequirePermission(Permission.PROJECT_READ)),
    db: AsyncSession = Depends(get_db),
) -> IntrospectResponse:
    await _get_membership(org_id, current_user.id, db)
    conn = await _get_connection_or_404(conn_id, org_id, db)

    connector = build_connector(conn)
    urm = await connector.introspect(schema=schema)

    await audit_svc.log(
        db,
        "CONNECTION_INTROSPECT",
        organization_id=org_id,
        user_id=current_user.id,
        resource_type="connection",
        resource_id=str(conn_id),
        source_ip=get_client_ip(request),
        metadata={"table_count": len(urm.tables)},
    )

    return _urm_to_response(urm)
