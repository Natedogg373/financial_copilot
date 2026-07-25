"""Fernet helpers for encrypting Plaid access tokens at rest."""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from flask import current_app


def _fernet() -> Fernet:
    key = current_app.config.get("TOKEN_ENCRYPTION_KEY") or ""
    if key:
        raw = key.encode() if isinstance(key, str) else key
        try:
            return Fernet(raw)
        except (ValueError, TypeError) as exc:
            current_app.logger.warning(
                "TOKEN_ENCRYPTION_KEY invalid (%s); falling back to SECRET_KEY derivation",
                exc,
            )
    # Deterministic fallback for local sandbox only — set TOKEN_ENCRYPTION_KEY in prod
    secret = current_app.config.get("SECRET_KEY", "dev")
    derived = base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())
    return Fernet(derived)


def encrypt_token(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_token(ciphertext: str) -> str:
    try:
        return _fernet().decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt access token; check TOKEN_ENCRYPTION_KEY") from exc
