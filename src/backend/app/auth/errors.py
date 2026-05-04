"""Auth error helpers — raise typed HTTP exceptions."""

from fastapi import HTTPException, status

from app.auth.constants import E403001


def raise_unauthorized(code: str, message: str) -> None:
    """Raise a 401 Unauthorized with structured error code."""
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": code, "message": message},
        headers={"WWW-Authenticate": "Bearer"},
    )


def raise_forbidden(message: str) -> None:
    """Raise a 403 Forbidden with standard error code."""
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={"code": E403001, "message": message},
    )


def raise_rate_limited(code: str, message: str) -> None:
    """Raise a 429 Too Many Requests with structured error code."""
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail={"code": code, "message": message},
    )
