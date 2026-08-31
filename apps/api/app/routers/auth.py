"""Authentication: register, login, logout, /me."""
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..core import audit as audit_svc
from ..core.deps import get_client_ip, get_current_user
from ..core.security import create_access_token, hash_password, verify_password
from ..database import get_db
from ..models.organization import Organization
from ..models.user import OrganizationMembership, User
from ..schemas.auth import LoginRequest, MeResponse, RegisterRequest, UserResponse

router = APIRouter(prefix="/auth", tags=["auth"])
limiter = Limiter(key_func=get_remote_address)


def _slugify(name: str) -> str:
    slug = name.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_-]+", "-", slug)
    slug = slug.strip("-")
    return slug[:100]


def _set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        domain=settings.cookie_domain or None,
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
async def register(
    request: Request,
    body: RegisterRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    # Check email uniqueness
    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email already registered")

    # Create user
    user = User(email=body.email, password_hash=hash_password(body.password))
    db.add(user)
    await db.flush()

    # Create organization
    base_slug = _slugify(body.organization_name)
    slug = base_slug
    # Ensure slug uniqueness
    i = 1
    while True:
        exists = await db.execute(select(Organization).where(Organization.slug == slug))
        if not exists.scalar_one_or_none():
            break
        slug = f"{base_slug}-{i}"
        i += 1

    org = Organization(name=body.organization_name, slug=slug)
    db.add(org)
    await db.flush()

    # OWNER membership
    membership = OrganizationMembership(
        organization_id=org.id, user_id=user.id, role="OWNER"
    )
    db.add(membership)

    # Audit
    await audit_svc.log(
        db,
        "USER_REGISTERED",
        organization_id=org.id,
        user_id=user.id,
        resource_type="user",
        resource_id=str(user.id),
        source_ip=get_client_ip(request),
    )

    await db.commit()

    token = create_access_token(user.id, org.id)
    _set_auth_cookie(response, token)
    return UserResponse.model_validate(user)


@router.post("/login")
@limiter.limit("10/minute")
async def login(
    request: Request,
    body: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()

    ok = user is not None and user.is_active and verify_password(body.password, user.password_hash)

    await audit_svc.log(
        db,
        "USER_LOGIN",
        user_id=user.id if user else None,
        result="SUCCESS" if ok else "FAILURE",
        source_ip=get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    await db.commit()

    if not ok:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    # Pick first org (the one minted at registration)
    mem_result = await db.execute(
        select(OrganizationMembership).where(OrganizationMembership.user_id == user.id)
    )
    membership = mem_result.scalars().first()
    org_id = membership.organization_id if membership else None

    token = create_access_token(user.id, org_id)
    _set_auth_cookie(response, token)
    return UserResponse.model_validate(user)


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await audit_svc.log(
        db,
        "USER_LOGOUT",
        user_id=current_user.id,
        source_ip=get_client_ip(request),
    )
    await db.commit()
    response.delete_cookie("access_token", path="/")
    return {"message": "Logged out"}


@router.get("/me")
async def me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeResponse:
    mem_result = await db.execute(
        select(OrganizationMembership).where(OrganizationMembership.user_id == current_user.id)
    )
    membership = mem_result.scalars().first()
    return MeResponse(
        user=UserResponse.model_validate(current_user),
        current_organization_id=membership.organization_id if membership else None,
    )
