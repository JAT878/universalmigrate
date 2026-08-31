"""Connection model — stores per-org database connection parameters.

Credentials are stored encrypted (see core/crypto.py).
They must NEVER appear in logs, responses, or audit metadata.
"""
import uuid
from datetime import datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, Any, Dict, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..models.audit import PortableJSON
from .base import Base

if TYPE_CHECKING:
    from .organization import Organization
    from .user import User


class EngineType(str, PyEnum):
    POSTGRES = "POSTGRES"
    MYSQL = "MYSQL"
    MSSQL = "MSSQL"


class SSLMode(str, PyEnum):
    DISABLE = "disable"
    ALLOW = "allow"
    PREFER = "prefer"
    REQUIRE = "require"
    VERIFY_CA = "verify-ca"
    VERIFY_FULL = "verify-full"


class Connection(Base):
    """A stored database connection belonging to an organisation."""

    __tablename__ = "connections"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    # Display metadata
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    engine_type: Mapped[str] = mapped_column(String(20), nullable=False)

    # Connection parameters — all validated server-side before use
    host: Mapped[str] = mapped_column(String(255), nullable=False)
    port: Mapped[int] = mapped_column(nullable=False)
    database_name: Mapped[str] = mapped_column(String(255), nullable=False)
    username: Mapped[str] = mapped_column(String(255), nullable=False)

    # Password stored encrypted; never returned to clients
    password_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    ssl_mode: Mapped[str] = mapped_column(String(20), default="prefer", nullable=False)

    # Extra driver-level options (e.g. {"connect_timeout": 10})
    extra_params: Mapped[Optional[Dict[str, Any]]] = mapped_column(PortableJSON, nullable=True)

    # Health tracking
    tested_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_test_ok: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    last_test_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    organization: Mapped["Organization"] = relationship(back_populates="connections")
    creator: Mapped[Optional["User"]] = relationship(foreign_keys=[created_by])
