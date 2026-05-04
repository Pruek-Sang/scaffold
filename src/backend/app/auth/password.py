"""Password hashing — Argon2id primary with bcrypt fallback."""

import logging

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError

logger = logging.getLogger("scaffold.auth.password")

# Argon2id with production-sensible parameters
_ph = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id.

    Args:
        password: Plaintext password (must be non-empty).

    Returns:
        Argon2id-encoded hash string.

    """
    return _ph.hash(password)


def verify_password(password: str, hash_value: str) -> bool:
    """Verify a plaintext password against an Argon2id hash.

    Args:
        password: Plaintext password to verify.
        hash_value: Stored Argon2id hash string.

    Returns:
        True if the password matches the hash, False otherwise.

    """
    try:
        return _ph.verify(hash_value, password)
    except VerifyMismatchError:
        return False
    except VerificationError as exc:
        logger.warning("Password verification failed: %s", exc)
        return False
    except Exception as exc:
        logger.error("Unexpected password verification error: %s", exc)
        return False
