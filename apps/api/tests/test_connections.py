"""Tests for connection CRUD API and URM/type-engine integration."""
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

# ---------------------------------------------------------------------------
# Helpers shared across tests
# ---------------------------------------------------------------------------

async def _register_and_login(client: AsyncClient, email: str, org: str) -> tuple[str, str]:
    """Register a user and return (cookie_header, org_id)."""
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "TestPass123!", "organization_name": org},
    )
    assert resp.status_code == 201, resp.text
    cookie = resp.headers.get("set-cookie", "")
    # Extract org_id from /me — response shape: {user: {...}, current_organization_id: ...}
    me = await client.get("/api/v1/auth/me", headers={"Cookie": cookie})
    org_id = me.json()["current_organization_id"]
    return cookie, org_id


_CONN_PAYLOAD = {
    "name": "Local PG",
    "engine_type": "POSTGRES",
    "host": "localhost",
    "port": 5432,
    "database_name": "mydb",
    "username": "myuser",
    "password": "supersecret",
    "ssl_mode": "prefer",
}


# ---------------------------------------------------------------------------
# Connection CRUD
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_and_list_connections(client: AsyncClient):
    cookie, org_id = await _register_and_login(client, "conn1@example.com", "ConnOrg1")

    resp = await client.post(
        f"/api/v1/organizations/{org_id}/connections",
        json=_CONN_PAYLOAD,
        headers={"Cookie": cookie},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["name"] == "Local PG"
    assert data["engine_type"] == "POSTGRES"
    # Password must NEVER appear in response
    assert "password" not in data
    assert "password_encrypted" not in data
    assert "supersecret" not in str(data)

    conn_id = data["id"]

    # List
    list_resp = await client.get(
        f"/api/v1/organizations/{org_id}/connections",
        headers={"Cookie": cookie},
    )
    assert list_resp.status_code == 200
    assert any(c["id"] == conn_id for c in list_resp.json())


@pytest.mark.asyncio
async def test_get_connection(client: AsyncClient):
    cookie, org_id = await _register_and_login(client, "conn2@example.com", "ConnOrg2")

    resp = await client.post(
        f"/api/v1/organizations/{org_id}/connections",
        json=_CONN_PAYLOAD,
        headers={"Cookie": cookie},
    )
    conn_id = resp.json()["id"]

    get_resp = await client.get(
        f"/api/v1/organizations/{org_id}/connections/{conn_id}",
        headers={"Cookie": cookie},
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == conn_id


@pytest.mark.asyncio
async def test_update_connection(client: AsyncClient):
    cookie, org_id = await _register_and_login(client, "conn3@example.com", "ConnOrg3")

    resp = await client.post(
        f"/api/v1/organizations/{org_id}/connections",
        json=_CONN_PAYLOAD,
        headers={"Cookie": cookie},
    )
    conn_id = resp.json()["id"]

    patch_resp = await client.patch(
        f"/api/v1/organizations/{org_id}/connections/{conn_id}",
        json={"name": "Renamed PG"},
        headers={"Cookie": cookie},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "Renamed PG"


@pytest.mark.asyncio
async def test_delete_connection(client: AsyncClient):
    cookie, org_id = await _register_and_login(client, "conn4@example.com", "ConnOrg4")

    resp = await client.post(
        f"/api/v1/organizations/{org_id}/connections",
        json=_CONN_PAYLOAD,
        headers={"Cookie": cookie},
    )
    conn_id = resp.json()["id"]

    del_resp = await client.delete(
        f"/api/v1/organizations/{org_id}/connections/{conn_id}",
        headers={"Cookie": cookie},
    )
    assert del_resp.status_code == 204

    get_resp = await client.get(
        f"/api/v1/organizations/{org_id}/connections/{conn_id}",
        headers={"Cookie": cookie},
    )
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_password_never_returned(client: AsyncClient):
    """Ensure no leakage of credentials in any response."""
    cookie, org_id = await _register_and_login(client, "conn5@example.com", "ConnOrg5")

    resp = await client.post(
        f"/api/v1/organizations/{org_id}/connections",
        json=_CONN_PAYLOAD,
        headers={"Cookie": cookie},
    )
    raw_response_text = resp.text
    assert "supersecret" not in raw_response_text
    assert "password_encrypted" not in raw_response_text


@pytest.mark.asyncio
async def test_invalid_host_rejected(client: AsyncClient):
    cookie, org_id = await _register_and_login(client, "conn6@example.com", "ConnOrg6")

    resp = await client.post(
        f"/api/v1/organizations/{org_id}/connections",
        json={**_CONN_PAYLOAD, "host": "host; DROP TABLE users--"},
        headers={"Cookie": cookie},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_unknown_engine_rejected(client: AsyncClient):
    cookie, org_id = await _register_and_login(client, "conn7@example.com", "ConnOrg7")

    resp = await client.post(
        f"/api/v1/organizations/{org_id}/connections",
        json={**_CONN_PAYLOAD, "engine_type": "ORACLE"},
        headers={"Cookie": cookie},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Connection test endpoint (mocked connector)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_connection_test_success(client: AsyncClient):
    cookie, org_id = await _register_and_login(client, "conn8@example.com", "ConnOrg8")

    resp = await client.post(
        f"/api/v1/organizations/{org_id}/connections",
        json=_CONN_PAYLOAD,
        headers={"Cookie": cookie},
    )
    conn_id = resp.json()["id"]

    # Patch build_connector where the router imports it from
    with patch(
        "app.routers.connections.build_connector"
    ) as mock_build:
        mock_connector = AsyncMock()
        mock_connector.test_connection = AsyncMock(return_value=(True, 12.5, None))
        mock_build.return_value = mock_connector

        test_resp = await client.post(
            f"/api/v1/organizations/{org_id}/connections/{conn_id}/test",
            headers={"Cookie": cookie},
        )

    assert test_resp.status_code == 200
    result = test_resp.json()
    assert result["ok"] is True
    assert result["latency_ms"] == 12.5
    assert result["error"] is None


@pytest.mark.asyncio
async def test_connection_test_failure(client: AsyncClient):
    cookie, org_id = await _register_and_login(client, "conn9@example.com", "ConnOrg9")

    resp = await client.post(
        f"/api/v1/organizations/{org_id}/connections",
        json=_CONN_PAYLOAD,
        headers={"Cookie": cookie},
    )
    conn_id = resp.json()["id"]

    with patch("app.routers.connections.build_connector") as mock_build:
        mock_connector = AsyncMock()
        mock_connector.test_connection = AsyncMock(
            return_value=(False, None, "Connection refused")
        )
        mock_build.return_value = mock_connector

        test_resp = await client.post(
            f"/api/v1/organizations/{org_id}/connections/{conn_id}/test",
            headers={"Cookie": cookie},
        )

    assert test_resp.status_code == 200
    result = test_resp.json()
    assert result["ok"] is False
    assert result["error"] == "Connection refused"


# ---------------------------------------------------------------------------
# Introspect endpoint (mocked URM response)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_introspect_returns_urm(client: AsyncClient):
    cookie, org_id = await _register_and_login(client, "conn10@example.com", "ConnOrg10")

    resp = await client.post(
        f"/api/v1/organizations/{org_id}/connections",
        json=_CONN_PAYLOAD,
        headers={"Cookie": cookie},
    )
    conn_id = resp.json()["id"]

    from app.core.urm import UniversalType, URMColumn, URMSchema, URMTable

    fake_urm = URMSchema(
        engine_type="POSTGRES",
        source_schema="public",
        tables=[
            URMTable(
                name="users",
                db_schema="public",
                columns=[
                    URMColumn(
                        name="id",
                        universal_type=UniversalType.UUID,
                        nullable=False,
                        is_primary_key=True,
                    ),
                    URMColumn(
                        name="email",
                        universal_type=UniversalType.VARCHAR,
                        nullable=False,
                        length=255,
                    ),
                ],
                primary_key=["id"],
            )
        ],
    )

    with patch("app.routers.connections.build_connector") as mock_build:
        mock_connector = AsyncMock()
        mock_connector.introspect = AsyncMock(return_value=fake_urm)
        mock_build.return_value = mock_connector

        intro_resp = await client.post(
            f"/api/v1/organizations/{org_id}/connections/{conn_id}/introspect",
            headers={"Cookie": cookie},
        )

    assert intro_resp.status_code == 200
    body = intro_resp.json()
    assert body["engine_type"] == "POSTGRES"
    assert len(body["tables"]) == 1
    assert body["tables"][0]["name"] == "users"
    assert body["tables"][0]["columns"][0]["universal_type"] == "UUID"
