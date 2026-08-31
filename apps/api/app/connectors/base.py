"""BaseConnector — abstract interface every engine connector must implement.

Phase 1 exposes: test_connection, introspect.
Phase 3 will add: stream_rows, write_rows, execute_ddl.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from ..core.urm import URMSchema


class BaseConnector(ABC):
    """Abstract database connector.

    Subclasses receive *decrypted* credentials via __init__.
    They must NEVER log, store, or propagate those credentials.
    """

    ENGINE_TYPE: str  # override in subclass: "POSTGRES" | "MYSQL" | "MSSQL"

    def __init__(
        self,
        *,
        host: str,
        port: int,
        database: str,
        username: str,
        password: str,
        ssl_mode: str = "prefer",
        connect_timeout: int = 10,
    ) -> None:
        self._host = host
        self._port = port
        self._database = database
        self._username = username
        self._password = password  # in-memory only; never serialised
        self._ssl_mode = ssl_mode
        self._connect_timeout = connect_timeout

    @abstractmethod
    async def test_connection(self) -> tuple[bool, Optional[float], Optional[str]]:
        """Return (ok, latency_ms, sanitised_error_or_None)."""

    @abstractmethod
    async def introspect(self, schema: Optional[str] = None) -> URMSchema:
        """Return the full URM for *schema* (default schema if None)."""

    # ------------------------------------------------------------------
    # Helper: sanitise error messages before returning to callers
    # ------------------------------------------------------------------

    def _sanitise_error(self, exc: Exception) -> str:
        """Strip credentials / host details from an exception message."""
        msg = str(exc)
        # Mask anything that looks like a password field
        import re
        msg = re.sub(r"password=[^\s&;'\"]+", "password=***", msg, flags=re.I)
        msg = re.sub(r"pwd=[^\s&;'\"]+", "pwd=***", msg, flags=re.I)
        # Limit length to avoid leaking large blobs
        return msg[:500]
