"""TOTP Pydantic schemas — enroll, verify, and recovery."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class TOTPEnrollResponse(BaseModel):
    """TOTP enrollment response with secret and QR code."""

    secret: str
    provisioning_uri: str
    qr_code: str  # base64 data URI of QR code image


class TOTPVerifyRequest(BaseModel):
    """Verify a 6-digit TOTP code."""

    code: str = Field(..., pattern=r"^\d{6}$", description="6-digit TOTP code from authenticator app")


class TOTPVerifyResponse(BaseModel):
    """TOTP verification result with recovery codes on first enroll."""

    verified: bool
    recovery_codes: Optional[list[str]] = None


class TOTPRecoveryRequest(BaseModel):
    """Use a recovery code when TOTP device is unavailable."""

    recovery_code: str = Field(..., min_length=1, description="8-character recovery code")


class TOTPRecoveryResponse(BaseModel):
    """Recovery code usage result."""

    success: bool
    message: str
