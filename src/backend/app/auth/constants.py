"""Auth constants — error codes, token lifetimes, cookie settings."""

# Error codes
E401000: str = "E401000"  # Missing authorization header
E401001: str = "E401001"  # Token expired or invalid
E401002: str = "E401002"  # User not found or inactive
E401003: str = "E401003"  # Session revoked — possible token theft
E401004: str = "E401004"  # Refresh token expired or missing
E401005: str = "E401005"  # TOTP required
E401006: str = "E401006"  # Invalid TOTP code
E403001: str = "E403001"  # Insufficient permissions
E429001: str = "E429001"  # Global rate limit exceeded
E429002: str = "E429002"  # Login brute-force limit exceeded
