# Token Security Policy

## Overview

SCAFFOLD uses a dual-token strategy: short-lived **RS256 JWTs** for API access and **opaque refresh tokens** for session maintenance. This separation limits the blast radius of token theft.

## Access Tokens (JWT)

### Format

- **Algorithm**: RS256 (asymmetric RSA-2048)
- **Lifetime**: 15 minutes
- **Contents**: `sub` (user UUID), `role` (list of role names), `iat`, `exp`, `jti` (unique token ID), `iss` (SCAFFOLD), `kid` (key identifier)
- **Encoding**: Base64url-encoded JSON with RS256 signature

### Storage

- **Client side**: Access tokens are returned in the JSON response body and stored in **memory only** (e.g., JavaScript variable, module-scoped variable). They **must never** be stored in localStorage, sessionStorage, or cookies.
- **Server side**: Access tokens are not stored in the database — they are stateless by design.

### Validation

On every authenticated request:

1. The `Authorization: Bearer <token>` header is extracted.
2. The token is decoded and verified with the RSA public key.
3. The `iss` claim is verified against `APP_NAME`.
4. The `exp` claim is checked (automatic in `python-jose`).
5. The `sub` claim is looked up in the database — if the user is inactive or the session is revoked, the request is denied (E401002 / E401003).

## Refresh Tokens

### Format

- **Type**: Opaque (32 random bytes, hex-encoded = 64-char hex string)
- **Lifetime**: 7 days
- **Storage (DB)**: SHA-256 hash stored in `admin.auth_sessions.refresh_token_hash`
- **Transmission**: httpOnly Secure SameSite=Lax cookie named `refresh_token`

### Cookie Settings

```
Set-Cookie: refresh_token=<value>; Path=/api/v1/auth; HttpOnly; Secure; SameSite=Lax; Max-Age=604800
```

- `HttpOnly`: Not accessible from JavaScript — prevents XSS theft.
- `Secure`: Only sent over HTTPS (or localhost for development).
- `SameSite=Lax`: Prevents CSRF by not sending the cookie on cross-site requests.
- `Path=/api/v1/auth`: Only sent to auth endpoints — minimized exposure.

## Key Management

### Production

- RSA-2048 private key stored at `JWT_PRIVATE_KEY_PATH` (default: `/etc/secrets/jwt/private.pem`)
- RSA-2048 public key stored at `JWT_PUBLIC_KEY_PATH` (default: `/etc/secrets/jwt/public.pem`)
- Both PEM-encoded, no passphrase
- Keys are mounted as Kubernetes secrets or similar secret store

### Development

- If key files don't exist, an ephemeral RSA-2048 keypair is generated in-memory
- A warning is logged: "Using ephemeral RSA key — NOT suitable for production"
- Keys are regenerated on every server restart — previously issued tokens become invalid

### Key Rotation Procedure

1. Deploy new private key to the primary path.
2. Deploy the old public key to `JWT_PUBLIC_KEY_PATH + ".old"`.
3. The `decode_access_token()` function tries the primary public key first, then falls back to `.old`.
4. After the token lifetime window passes (max 15 minutes), remove the `.old` file.
5. Update the `JWT_KID` value to signal clients of the rotation.

## Theft Response

If token theft is suspected:

1. **Revoke all sessions**: `POST /api/v1/auth/logout/all` — the user re-authenticates.
2. The 15-minute access token window limits damage from stolen JWTs.
3. Refresh token reuse detection auto-revokes all sessions and logs a security event.
