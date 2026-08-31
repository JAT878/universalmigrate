"""Project lifecycle and audit log tests."""
import pytest
from httpx import AsyncClient

REG_URL = "/api/v1/auth/register"


async def _register_and_get_org(client: AsyncClient, email: str, org_name: str) -> str:
    resp = await client.post(REG_URL, json={
        "email": email,
        "password": "password99",
        "organization_name": org_name,
    })
    assert resp.status_code == 201
    me = await client.get("/api/v1/auth/me")
    return str(me.json()["current_organization_id"])


@pytest.mark.asyncio
async def test_create_and_list_projects(client: AsyncClient):
    org_id = await _register_and_get_org(client, "pm1@example.com", "PM Org 1")
    url = f"/api/v1/organizations/{org_id}/projects"

    # Create a project
    resp = await client.post(url, json={
        "name": "Test Migration",
        "description": "Postgres to MySQL",
        "ttl_days": 14,
    })
    assert resp.status_code == 201
    project = resp.json()
    assert project["name"] == "Test Migration"
    assert project["status"] == "CREATED"
    assert project["ttl_days"] == 14

    # List
    resp = await client.get(url)
    assert resp.status_code == 200
    projects = resp.json()
    assert len(projects) == 1
    assert projects[0]["id"] == project["id"]


@pytest.mark.asyncio
async def test_get_project(client: AsyncClient):
    org_id = await _register_and_get_org(client, "pm2@example.com", "PM Org 2")
    url = f"/api/v1/organizations/{org_id}/projects"
    created = (await client.post(url, json={"name": "Proj X", "ttl_days": 7})).json()

    resp = await client.get(f"{url}/{created['id']}")
    assert resp.status_code == 200
    assert resp.json()["name"] == "Proj X"


@pytest.mark.asyncio
async def test_update_project(client: AsyncClient):
    org_id = await _register_and_get_org(client, "pm3@example.com", "PM Org 3")
    url = f"/api/v1/organizations/{org_id}/projects"
    created = (await client.post(url, json={"name": "Old Name", "ttl_days": 7})).json()

    resp = await client.patch(f"{url}/{created['id']}", json={"name": "New Name"})
    assert resp.status_code == 200
    assert resp.json()["name"] == "New Name"


@pytest.mark.asyncio
async def test_delete_project(client: AsyncClient):
    org_id = await _register_and_get_org(client, "pm4@example.com", "PM Org 4")
    url = f"/api/v1/organizations/{org_id}/projects"
    created = (await client.post(url, json={"name": "To Delete", "ttl_days": 7})).json()

    resp = await client.delete(f"{url}/{created['id']}")
    assert resp.status_code == 204

    resp = await client.get(f"{url}/{created['id']}")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_audit_log_recorded(client: AsyncClient):
    org_id = await _register_and_get_org(client, "pm5@example.com", "PM Org 5")
    proj_url = f"/api/v1/organizations/{org_id}/projects"
    await client.post(proj_url, json={"name": "Audited Project", "ttl_days": 30})

    audit_url = f"/api/v1/organizations/{org_id}/audit"
    resp = await client.get(audit_url)
    assert resp.status_code == 200
    actions = [e["action"] for e in resp.json()]
    assert "PROJECT_CREATED" in actions
    assert "USER_REGISTERED" in actions


@pytest.mark.asyncio
async def test_unauthorized_project_access(client: AsyncClient):
    """A user cannot access another org's projects."""
    org_id = await _register_and_get_org(client, "pm6@example.com", "PM Org 6")
    url = f"/api/v1/organizations/{org_id}/projects"

    # Register second user (they get their own org, not this one)
    await client.post(REG_URL, json={
        "email": "pm7@example.com",
        "password": "password99",
        "organization_name": "PM Org 7",
    })

    # Second user tries to access first org's projects
    resp = await client.get(url)
    assert resp.status_code == 403
