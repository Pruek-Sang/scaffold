# Auth Session Policy

## Overview

SCAFFOLD uses opaque refresh tokens stored in the `admin.auth_sessions` table to maintain user sessions. Access tokens (JWTs) are short-lived (15 minutes) and stateless; refresh tokens are long-lived (7 days) and stateful.

## Session Creation

When a user logs in successfully:

1. An opaque refresh token is generated (32 bytes of cryptographically secure random data, hex-encoded).
2. The token is hashed with SHA-256 and stored in `admin.auth_sessions.refresh_token_hash`.
3. The response includes the raw refresh token in an httpOnly Secure SameSite=Lax cookie (`refresh_token`) and a short-lived access token in the JSON body.
4. The session record captures `ip_address`, `user_agent`, and `expires_at` for audit and display purposes.

## Session Auto-Revocation (Rotation)

Every time a refresh token is used to obtain a new access token, the old session is revoked and a new session is created (token rotation). This limits the window of vulnerability if a refresh token is stolen.

Rotation flow:

1. Client sends refresh token cookie to `/api/v1/auth/refresh`.
2. Server hashes the cookie value and looks up `AuthSessionRepository.get_by_hash()`.
3. If found and not expired, the old session is revoked (`is_revoked=true`).
4. A new session is created with a fresh refresh token hash.
5. Response contains a new access token (in body) and new refresh token (in cookie).

## Reuse Detection

If a revoked refresh token is presented after rotation, the system detects this via `AuthSessionRepository.get_revoked_by_hash()`. This is a strong indicator of token theft:

- The current valid session **and all other sessions for the user** are immediately revoked.
- A `SecurityEvent` of type `token_reuse` is logged.
- The user is forced to re-authenticate with email + password.

## Session Listing

Users can view all their active sessions via `GET /api/v1/auth/sessions`. This returns `ip_address`, `user_agent`, `created_at`, and `expires_at` for each session. Sensitive fields (refresh_token_hash) are never exposed.

## Session Deletion / Logout

- **Single session**: `POST /api/v1/auth/logout` revokes the current session (identified by the refresh token cookie).
- **All sessions**: `POST /api/v1/auth/logout/all` revokes every active session for the authenticated user.

## Expired Session Cleanup

A background task or startup hook calls `cleanup_expired()` which deletes rows where `expires_at < NOW()`. This is a hard delete (not a soft revoke) to keep the table size manageable.

## Database Schema

Table: `admin.auth_sessions`
| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | gen_random_uuid() |
| user_id | UUID FK | → admin.users(id) ON DELETE CASCADE |
| refresh_token_hash | TEXT | SHA-256 of opaque token |
| ip_address | VARCHAR(45) | Client IP at session creation |
| user_agent | TEXT | Client User-Agent header |
| is_revoked | BOOLEAN | Default false; true = rotated or logged out |
| is_2fa_verified | BOOLEAN | Default false; in-DB flag (no Redis) |
| twofactor_verified_at | TIMESTAMPTZ | When 2FA was completed for this session |
| expires_at | TIMESTAMPTZ | Session expiry (7 days from creation) |
| created_at | TIMESTAMPTZ | Auto-set |
| updated_at | TIMESTAMPTZ | Auto-set |
