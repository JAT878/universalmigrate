"""Auth: register, login, logout, /me."""
import pytest
from httpx import AsyncClient

REG_URL = "/api/v1/auth/register"
LOGIN_URL = "/api/v1/auth/login"
LOGOUT_URL = "/api/v1/auth/logout"
ME_URL = "/api/v1/auth/me"


@pytest.mark.asyncio
async def test_register_success(client: AsyncClient):
    resp = await client.post(REG_URL, json={
        "email": "alice@example.com",
        "password": "secret123",
        "organization_name": "Alice Corp",
    })
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "alice@example.com"
    assert "access_token" in resp.cookies


@pytest.mark.asyncio
async def test_register_duplicate_email(client: AsyncClient):
    body = {"email": "dup@example.com", "password": "secret123", "organization_name": "Dup Inc"}
    await client.post(REG_URL, json=body)
    resp = await client.post(REG_URL, json=body)
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_register_weak_password(client: AsyncClient):
    resp = await client.post(REG_URL, json={
        "email": "bob@example.com",
        "password": "short",
        "organization_name": "Bob Ltd",
    })
    assert resp.status_code == 422  # Pydantic validation


@pytest.mark.asyncio
async def test_login_success(client: AsyncClient):
    await client.post(REG_URL, json={
        "email": "carol@example.com",
        "password": "password99",
        "organization_name": "Carol Co",
    })
    resp = await client.post(LOGIN_URL, json={
        "email": "carol@example.com",
        "password": "password99",
    })
    assert resp.status_code == 200
    assert "access_token" in resp.cookies


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient):
    await client.post(REG_URL, json={
        "email": "dave@example.com",
        "password": "password99",
        "organization_name": "Dave Inc",
    })
    resp = await client.post(LOGIN_URL, json={
        "email": "dave@example.com",
        "password": "wrongpass",
    })
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_me_authenticated(client: AsyncClient):
    await client.post(REG_URL, json={
        "email": "eve@example.com",
        "password": "password99",
        "organization_name": "Eve LLC",
    })
    resp = await client.get(ME_URL)
    assert resp.status_code == 200
    assert resp.json()["user"]["email"] == "eve@example.com"


@pytest.mark.asyncio
async def test_me_unauthenticated(client: AsyncClient):
    resp = await client.get(ME_URL)
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_logout(client: AsyncClient):
    await client.post(REG_URL, json={
        "email": "frank@example.com",
        "password": "password99",
        "organization_name": "Frank Co",
    })
    resp = await client.post(LOGOUT_URL)
    assert resp.status_code == 200
    # After logout, /me should return 401
    resp2 = await client.get(ME_URL)
    assert resp2.status_code == 401
