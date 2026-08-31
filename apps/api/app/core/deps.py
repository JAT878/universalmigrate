"""FastAPI dependency injection — authentication & authorization."""
import uuid
from typing import Optional

from fastapi import Cookie, Depends, HTTPException, Request, status
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.rbac import Permission, has_permission
from ..core.security import decode_access_token
from ..database import get_db
from ..models.user import OrganizationMembership, User


async def get_current_user(
    access_token: Optional[str] = Cookie(default=None),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Decode the JWT cookie and load the User. Raises 401 if missing/invalid."""
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not access_token:
        raise credentials_exc
    try:
        payload = decode_access_token(access_token)
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exc
    except JWTError:
        raise credentials_exc

    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise credentials_exc
    return user


async def get_current_organization_id(
    access_token: Optional[str] = Cookie(default=None),
) -> Optional[uuid.UUID]:
    """Extract the org ID from the JWT (may be None for org-less requests)."""
    if not access_token:
        return None
    try:
        payload = decode_access_token(access_token)
        org = payload.get("org")
        return uuid.UUID(org) if org else None
    except (JWTError, ValueError):
        return None


class RequirePermission:
    """Dependency factory: enforce that the current user has a permission in the org."""

    def __init__(self, permission: Permission):
        self.permission = permission

    async def __call__(
        self,
        org_id: uuid.UUID,
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        result = await db.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == org_id,
                OrganizationMembership.user_id == current_user.id,
            )
        )
        membership = result.scalar_one_or_none()
        if not membership:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member")
        if not has_permission(membership.role, self.permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {self.permission.value}",
            )
        return current_user


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
