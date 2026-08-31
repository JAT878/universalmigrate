"""Role-based access control — all authorization is server-side."""
from enum import Enum
from typing import Set


class Role(str, Enum):
    OWNER = "OWNER"
    ADMIN = "ADMIN"
    ENGINEER = "ENGINEER"
    VIEWER = "VIEWER"
    AUDITOR = "AUDITOR"


class Permission(str, Enum):
    # Projects
    PROJECT_CREATE = "project:create"
    PROJECT_READ = "project:read"
    PROJECT_UPDATE = "project:update"
    PROJECT_DELETE = "project:delete"
    # Connections
    CONNECTION_CREATE = "connection:create"
    CONNECTION_READ = "connection:read"
    CONNECTION_UPDATE = "connection:update"
    CONNECTION_DELETE = "connection:delete"
    CONNECTION_TEST = "connection:test"
    # Schema / Mapping
    SCHEMA_DISCOVER = "schema:discover"
    MAPPING_CREATE = "mapping:create"
    MAPPING_UPDATE = "mapping:update"
    # Migration
    MIGRATION_CREATE = "migration:create"
    MIGRATION_EXECUTE = "migration:execute"
    MIGRATION_CANCEL = "migration:cancel"
    MIGRATION_VERIFY = "migration:verify"
    # Audit
    AUDIT_READ = "audit:read"
    # Templates
    TEMPLATE_CREATE = "template:create"
    TEMPLATE_MANAGE = "template:manage"
    # Org management
    ORG_MANAGE = "org:manage"
    ORG_MEMBERS_MANAGE = "org:members:manage"


_ALL: Set[Permission] = set(Permission)

ROLE_PERMISSIONS: dict[Role, Set[Permission]] = {
    Role.OWNER: _ALL,
    Role.ADMIN: {
        Permission.PROJECT_CREATE, Permission.PROJECT_READ,
        Permission.PROJECT_UPDATE, Permission.PROJECT_DELETE,
        Permission.CONNECTION_CREATE, Permission.CONNECTION_READ,
        Permission.CONNECTION_UPDATE, Permission.CONNECTION_DELETE,
        Permission.CONNECTION_TEST, Permission.SCHEMA_DISCOVER,
        Permission.MAPPING_CREATE, Permission.MAPPING_UPDATE,
        Permission.MIGRATION_CREATE, Permission.MIGRATION_EXECUTE,
        Permission.MIGRATION_CANCEL, Permission.MIGRATION_VERIFY,
        Permission.AUDIT_READ, Permission.TEMPLATE_CREATE,
        Permission.TEMPLATE_MANAGE, Permission.ORG_MEMBERS_MANAGE,
    },
    Role.ENGINEER: {
        Permission.PROJECT_CREATE, Permission.PROJECT_READ,
        Permission.PROJECT_UPDATE,
        Permission.CONNECTION_CREATE, Permission.CONNECTION_READ,
        Permission.CONNECTION_UPDATE, Permission.CONNECTION_TEST,
        Permission.SCHEMA_DISCOVER,
        Permission.MAPPING_CREATE, Permission.MAPPING_UPDATE,
        Permission.MIGRATION_CREATE, Permission.MIGRATION_EXECUTE,
        Permission.MIGRATION_CANCEL, Permission.MIGRATION_VERIFY,
        Permission.TEMPLATE_CREATE,
    },
    Role.VIEWER: {
        Permission.PROJECT_READ,
        Permission.CONNECTION_READ,
        Permission.MIGRATION_VERIFY,
    },
    Role.AUDITOR: {
        Permission.PROJECT_READ,
        Permission.AUDIT_READ,
    },
}


def has_permission(role: str, permission: Permission) -> bool:
    try:
        r = Role(role)
    except ValueError:
        return False
    return permission in ROLE_PERMISSIONS.get(r, set())
