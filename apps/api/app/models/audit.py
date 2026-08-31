import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, Optional

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from .base import Base


class PortableJSON(TypeDecorator):
    """JSON type: JSONB on PostgreSQL, plain JSON on other dialects (e.g. SQLite for tests)."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect: Any) -> Any:  # type: ignore[override]
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB())
        return dialect.type_descriptor(JSON())

if TYPE_CHECKING:
    from .organization import Organization
    from .project import Project
    from .user import User


class AuditEvent(Base):
    """Immutable record of every security-significant action."""

    __tablename__ = "audit_events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    # Identity / scope
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    project_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # What happened
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    resource_type: Mapped[Optional[str]] = mapped_column(String(100))
    resource_id: Mapped[Optional[str]] = mapped_column(String(255))
    result: Mapped[str] = mapped_column(String(20), nullable=False, default="SUCCESS")

    # Request context
    source_ip: Mapped[Optional[str]] = mapped_column(String(45))
    user_agent: Mapped[Optional[str]] = mapped_column(Text)

    # Extra structured data — never put secrets or raw customer data here
    # Named event_metadata to avoid conflict with SQLAlchemy's reserved 'metadata' attr.
    event_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column("metadata", PortableJSON)

    organization: Mapped[Optional["Organization"]] = relationship(
        back_populates="audit_events"
    )
    user: Mapped[Optional["User"]] = relationship(back_populates="audit_events")
    project: Mapped[Optional["Project"]] = relationship(back_populates="audit_events")
