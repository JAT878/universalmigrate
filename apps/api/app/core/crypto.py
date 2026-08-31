"""Credential encryption — Fernet (AES-128-CBC + HMAC-SHA256).

Key is derived from SECRET_KEY via PBKDF2-SHA256 so rotating SECRET_KEY
invalidates all stored credentials (force reconnect on rotation).

Credentials must NEVER appear in logs, exceptions, audit events, or responses.
"""
import base64
import hashlib

from cryptography.fernet import Fernet

from ..config import settings

_SALT = b"universalmigrate-conn-v1"


def _fernet() -> Fernet:
    """Derive a Fernet key from SECRET_KEY (deterministic; rotate SECRET_KEY to invalidate)."""
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        settings.secret_key.encode(),
        _SALT,
        iterations=200_000,
        dklen=32,
    )
    key = base64.urlsafe_b64encode(dk)
    return Fernet(key)


def encrypt(plaintext: str) -> str:
    """Encrypt a credential string; returns a base64url token safe for DB storage."""
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    """Decrypt a credential token back to plaintext.  Raises InvalidToken on tamper."""
    return _fernet().decrypt(token.encode()).decode()
