"""JWT token management — RS256 asymmetric signing.

Key management:
  - Production: PEM files mounted at JWT_PRIVATE_KEY_PATH / JWT_PUBLIC_KEY_PATH.
  - Development: ephemeral RSA key generated in-memory with a warning log.
  - Fallback public key path for rotation: JWT_PUBLIC_KEY_PATH + ".old".
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from jose import JWTError, jwt

from app.core.config import settings

logger = logging.getLogger("scaffold.auth.jwt")

# ---------------------------------------------------------------------------
# Module-level key cache
# ---------------------------------------------------------------------------
_private_key: Optional[bytes] = None
_public_key: Optional[bytes] = None
_public_key_old: Optional[bytes] = None
_keys_loaded: bool = False


def _generate_dev_keys() -> tuple[bytes, bytes]:
    """Generate an ephemeral RSA-2048 keypair for local development.

    Returns:
        (private_key_pem, public_key_pem) as bytes.

    """
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives import serialization

    private_key_obj = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )
    private_pem = private_key_obj.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = private_key_obj.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem


def _load_pem_key(path: str) -> Optional[bytes]:
    """Load a PEM file from disk. Returns None if the path does not exist."""
    try:
        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None
    except OSError as exc:
        logger.warning("Failed to load key from %s: %s", path, exc)
        return None


def _load_keys() -> None:
    """Lazy-load (or generate) the RSA keypair.

    Idempotent — keys are loaded once and cached module-wide.
    """
    global _private_key, _public_key, _public_key_old, _keys_loaded
    if _keys_loaded:
        return

    private = _load_pem_key(settings.JWT_PRIVATE_KEY_PATH)
    public = _load_pem_key(settings.JWT_PUBLIC_KEY_PATH)

    if private is None or public is None:
        if settings.ENVIRONMENT.lower() in ("production", "staging"):
            raise RuntimeError(
                f"JWT key files not found at {settings.JWT_PRIVATE_KEY_PATH} / "
                f"{settings.JWT_PUBLIC_KEY_PATH}. Production requires mounted secrets."
            )
        logger.warning(
            "JWT key files not found at %s / %s. "
            "Using ephemeral RSA key — NOT suitable for production.",
            settings.JWT_PRIVATE_KEY_PATH,
            settings.JWT_PUBLIC_KEY_PATH,
        )
        private, public = _generate_dev_keys()

    _private_key = private
    _public_key = public
    _public_key_old = _load_pem_key(settings.JWT_PUBLIC_KEY_PATH + ".old")
    _keys_loaded = True


def create_access_token(
    user_id: str,
    role_names: list[str],
    *,
    expires_in_minutes: Optional[int] = None,
) -> str:
    """Create an RS256-signed JWT access token.

    Args:
        user_id: The subject (user UUID as string).
        role_names: List of role names to embed in the token.
        expires_in_minutes: Override the default expiry from settings.

    Returns:
        Encoded JWT string.

    """
    _load_keys()
    now = datetime.now(tz=timezone.utc)
    expire_minutes = (
        expires_in_minutes
        if expires_in_minutes is not None
        else settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    payload = {
        "sub": user_id,
        "role": role_names,
        "iat": now,
        "exp": now + timedelta(minutes=expire_minutes),
        "jti": uuid.uuid4().hex,
        "iss": settings.APP_NAME,
        "kid": settings.JWT_KID,
    }
    assert _private_key is not None, "JWT private key not loaded"
    token: str = jwt.encode(
        payload,
        _private_key,
        algorithm=settings.JWT_ALGORITHM,
        headers={"kid": settings.JWT_KID},
    )
    return token


def decode_access_token(token: str) -> Optional[dict]:
    """Decode and verify an RS256 JWT access token.

    Attempts primary public key first, falls back to old rotation key.

    Args:
        token: Encoded JWT string.

    Returns:
        Decoded payload dict on success, None on any validation failure.

    """
    _load_keys()
    keys_to_try: list[Optional[bytes]] = [_public_key, _public_key_old]
    for key in keys_to_try:
        if key is None:
            continue
        try:
            payload: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=[settings.JWT_ALGORITHM],
                issuer=settings.APP_NAME,
                options={"verify_aud": False},
            )
            return payload
        except JWTError:
            continue
    return None
