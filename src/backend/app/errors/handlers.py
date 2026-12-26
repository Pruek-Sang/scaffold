"""
FastAPI Exception Handlers — structured error responses with error codes.
=========================================================================

Registers handlers for:
  - ``StarletteHTTPException`` → maps status to ``E{status}NNN`` codes
  - ``RequestValidationError`` → always returns ``E422001``
  - SQLAlchemy ``TimeoutError`` → 503 ``server_busy`` with ``Retry-After``
"""

from decimal import Decimal

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException as StarletteHTTPException


_STATUS_TO_CODE: dict[int, str] = {
    404: "E404001",
    409: "E409001",
    422: "E422001",
    500: "E500001",
}


async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    """Wrap standard HTTP exceptions with structured error codes.

    The detail of the original exception is preserved as the ``message``
    field.  If the caller already passed a ``dict`` detail with ``code``
    and ``message`` keys (e.g. auth errors), those values are forwarded
    verbatim.
    """
    # If the detail is already a structured dict, pass it through
    if isinstance(exc.detail, dict) and "code" in exc.detail:
        # SQL diagnostic values must remain exact, not rounded to JSON floats.
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder({"detail": exc.detail}, custom_encoder={Decimal: str}),
        )

    code = _STATUS_TO_CODE.get(exc.status_code, f"E{exc.status_code}001")
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": {"code": code, "message": str(exc.detail)}},
    )


async def pool_timeout_handler(request: Request, exc: PoolTimeoutError) -> JSONResponse:
    """Every database connection was busy. Nothing failed, so ask the client to try again.

    Left unhandled this is a bare 500 without CORS headers, which a browser reports as a network error.
    """
    return JSONResponse(
        status_code=503,
        content={"detail": {"code": "server_busy", "message": "The server is busy. Please try again."}},
        headers={"Retry-After": "10"},
    )


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Map Pydantic/Marshmallow validation errors to ``E422001``.

    The response includes:
      - ``code``: always ``E422001``
      - ``message``: first field-error message (capped at 3 messages)
      - ``errors``: raw error objects (capped at 10 items)
    """
    errors = exc.errors()
    messages: list[str] = [
        e.get("msg", "Validation error") for e in errors
    ]
    return JSONResponse(
        status_code=422,
        content={
            "detail": {
                "code": "E422001",
                "message": "; ".join(messages[:3]),
                "errors": errors[:10],
            }
        },
    )
