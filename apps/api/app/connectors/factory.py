"""Connector factory — builds the right connector from a Connection model row."""
from __future__ import annotations

from ..core.crypto import decrypt
from ..models.connection import Connection
from .base import BaseConnector
from .mssql import MSSQLConnector
from .mysql import MySQLConnector
from .postgres import PostgresConnector

_REGISTRY = {
    "POSTGRES": PostgresConnector,
    "MYSQL": MySQLConnector,
    "MSSQL": MSSQLConnector,
}


def build_connector(conn: Connection) -> BaseConnector:
    """Decrypt credentials and return a ready-to-use connector.

    Credentials are decrypted in-process and never serialised.
    """
    cls = _REGISTRY.get(conn.engine_type.upper())
    if cls is None:
        raise ValueError(f"Unsupported engine: {conn.engine_type!r}")

    password = decrypt(conn.password_encrypted) if conn.password_encrypted else ""

    return cls(
        host=conn.host,
        port=conn.port,
        database=conn.database_name,
        username=conn.username,
        password=password,
        ssl_mode=conn.ssl_mode,
    )
