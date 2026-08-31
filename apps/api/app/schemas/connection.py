"""Connection schemas.

password is WRITE-ONLY: accepted on create/update, never returned.
"""
import re
import uuid
from datetime import datetime
from ipaddress import AddressValueError, IPv4Address
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

# ---------------------------------------------------------------------------
# Validators
# ---------------------------------------------------------------------------

_SAFE_HOSTNAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_BLOCKED_NETS = ("0.0.0.0", "255.255.255.255")


def _validate_host(v: str) -> str:
    """Reject obviously dangerous host values; allow hostnames and IPs."""
    v = v.strip()
    if not v:
        raise ValueError("host must not be empty")
    if len(v) > 253:
        raise ValueError("host too long")
    # Disallow path traversal, shell metacharacters, etc.
    if not _SAFE_HOSTNAME_RE.match(v):
        raise ValueError("host contains invalid characters")
    # Block link-local / broadcast IPs
    try:
        ip = IPv4Address(v)
        if ip.is_loopback or ip.is_link_local or str(ip) in _BLOCKED_NETS:
            raise ValueError(f"host {v!r} is not routable")
    except AddressValueError:
        pass  # not an IPv4 — could be hostname or IPv6
    return v


_VALID_ENGINES = {"POSTGRES", "MYSQL", "MSSQL"}
_VALID_SSL = {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class ConnectionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    engine_type: str = Field(..., description="POSTGRES | MYSQL | MSSQL")
    host: str
    port: int = Field(..., ge=1, le=65535)
    database_name: str = Field(..., min_length=1, max_length=255)
    username: str = Field(..., min_length=1, max_length=255)
    password: Optional[str] = Field(None, description="Write-only; never returned")
    ssl_mode: str = "prefer"
    extra_params: Optional[Dict[str, Any]] = None

    @field_validator("engine_type")
    @classmethod
    def validate_engine(cls, v: str) -> str:
        v = v.upper()
        if v not in _VALID_ENGINES:
            raise ValueError(f"engine_type must be one of {sorted(_VALID_ENGINES)}")
        return v

    @field_validator("host")
    @classmethod
    def validate_host(cls, v: str) -> str:
        return _validate_host(v)

    @field_validator("ssl_mode")
    @classmethod
    def validate_ssl(cls, v: str) -> str:
        if v not in _VALID_SSL:
            raise ValueError(f"ssl_mode must be one of {sorted(_VALID_SSL)}")
        return v

    @field_validator("extra_params")
    @classmethod
    def validate_extra(cls, v: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if v is None:
            return v
        # Prevent embedding credentials in extra_params
        forbidden = {"password", "passwd", "pwd", "secret", "token"}
        for key in v:
            if key.lower() in forbidden:
                raise ValueError(f"extra_params must not contain credential key {key!r}")
        return v


class ConnectionUpdate(BaseModel):
    """All fields optional for PATCH."""

    name: Optional[str] = Field(None, min_length=1, max_length=200)
    host: Optional[str] = None
    port: Optional[int] = Field(None, ge=1, le=65535)
    database_name: Optional[str] = Field(None, min_length=1, max_length=255)
    username: Optional[str] = Field(None, min_length=1, max_length=255)
    password: Optional[str] = Field(None, description="Write-only; never returned")
    ssl_mode: Optional[str] = None
    extra_params: Optional[Dict[str, Any]] = None

    @field_validator("host")
    @classmethod
    def validate_host(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            return _validate_host(v)
        return v

    @field_validator("ssl_mode")
    @classmethod
    def validate_ssl(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in _VALID_SSL:
            raise ValueError(f"ssl_mode must be one of {sorted(_VALID_SSL)}")
        return v


class ConnectionResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    engine_type: str
    host: str
    port: int
    database_name: str
    username: str
    ssl_mode: str
    extra_params: Optional[Dict[str, Any]]
    tested_at: Optional[datetime]
    last_test_ok: Optional[bool]
    # last_test_error intentionally omitted — may reveal infra details
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ConnectionTestResult(BaseModel):
    ok: bool
    latency_ms: Optional[float] = None
    error: Optional[str] = None   # sanitised error only (no credentials)


class URMColumnOut(BaseModel):
    name: str
    universal_type: str
    nullable: bool
    is_primary_key: bool
    is_auto_increment: bool
    length: Optional[int]
    precision: Optional[int]
    scale: Optional[int]
    extra: Dict[str, Any]


class URMTableOut(BaseModel):
    name: str
    schema_name: Optional[str]
    columns: List[URMColumnOut]
    primary_key: List[str]
    unique_constraints: List[List[str]]
    foreign_keys: List[Dict[str, Any]]
    check_constraints: List[Dict[str, Any]]
    indexes: List[Dict[str, Any]]


class IntrospectResponse(BaseModel):
    engine_type: str
    source_schema: Optional[str]
    tables: List[URMTableOut]
    warnings: List[Dict[str, Any]]
