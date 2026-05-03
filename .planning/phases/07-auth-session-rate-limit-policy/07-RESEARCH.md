# Phase 7: Auth/JWT + Session + Rate Limit + Policy Foundation — RESEARCH & ARCHITECTURE PLAN

> **Document Type:** Research / Architecture Plan  
> **Audience:** Cipher + deepseek-coder (implementation agent)  
> **Status:** Pre-implementation research complete  
> **Date:** 2026-05-04  

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Recommended File Structure](#2-recommended-file-structure)
3. [Key Code Architecture Decisions](#3-key-code-architecture-decisions)
4. [Dependency Analysis](#4-dependency-analysis)
5. [Implementation Wave Order](#5-implementation-wave-order)
6. [Security Considerations](#6-security-considerations)
7. [Code Snippets / Pseudocode](#7-code-snippets--pseudocode)
8. [Policy Documents Outline](#8-policy-documents-outline)

---

## 1. Architecture Overview

### 1.1 Auth Middleware Integration with FastAPI DI

The auth system plugs into FastAPI via **dependency injection**, not middleware. This gives per-endpoint granularity and avoids blanket auth on public endpoints (health, login, register).

```
FastAPI Request
    │
    ├── Middleware (global)
    │   ├── CORSMiddleware          (already exists)
    │   ├── TrustedHostMiddleware   (already exists)
    │   ├── RateLimitMiddleware     (NEW — Redis-backed)
    │   └── PrometheusMiddleware    (NEW — request metrics)
    │
    ├── Routers (/api/v1/*)
    │   ├── auth.py                (public: register, login, refresh, logout)
    │   ├── sessions.py            (authenticated: list/revoke sessions)
    │   ├── totp.py                (authenticated: enroll, verify, recovery)
    │   └── All existing routers   (add Depends(require_role(...)))
    │
    └── Depends() chain per protected endpoint
        └── get_current_user()          ← validates access token JWT
            └── require_role(...)       ← checks RBAC
                └── require_2fa(...)    ← checks TOTP (engineer only)
```

**Key design principle:** The `get_current_user` dependency is a **FastDI `Depends` callable**, not a middleware. This means:
- Public endpoints (`/health`, `/auth/login`, `/auth/register`) do NOT evaluate JWT.
- Protected endpoints explicitly declare `Depends(get_current_user)`.
- RBAC is enforced via `Depends(require_role("engineer"))` — a factory returning a dependency.

### 1.2 JWT Token Lifecycle

```
─── TOKEN ISSUANCE ───

[User] → POST /auth/register → argon2id hash → admin.users row
     ↓
POST /auth/login
     ├── Validate password (argon2id)
     ├── Check TOTP (if engineer role)
     ├── CREATE access_token  (RS256, 15min, contains: sub=user_id, role, jti, iat, exp)
     ├── CREATE refresh_token (opaque random 32-byte, stored as SHA-256 hash)
     ├── INSERT admin.auth_sessions (fkey to user)
     └── Response:
           Body: { access_token, token_type, expires_in }
           Set-Cookie: refresh_token=<opaque>, HttpOnly, Secure, SameSite=Lax, Path=/api/v1/auth, Max-Age=604800

─── TOKEN VALIDATION (per request) ───

[Client] → Authorization: Bearer <access_token>
     ├── get_current_user():
     │   ├── Decode RS256 JWT (verify with public key)
     │   ├── Check exp → expired → 401 E401001
     │   ├── Check user in DB, is_active → inactive → 401 E401002
     │   └── Return User object
     └── require_role("engineer"):
           ├── Check user has matching role in admin.user_roles
           ├── If engineer → verify TOTP (2FA) via session flag
           └── No match → 403 E403001

─── TOKEN REFRESH ───

[Client] → POST /auth/refresh  (Cookie: refresh_token=<opaque>)
     ├── Hash the opaque refresh token (SHA-256)
     ├── Find matching admin.auth_sessions row (WHERE hash = ? AND is_revoked = false)
     ├── Check expires_at → expired → delete row, 401 E401004
     ├── REVOKE old session row (is_revoked = true)
     ├── GENERATE new refresh token + new session row (rotation)
     ├── ISSUE new access token
     └── Response: new access_token in body, new refresh_token in Set-Cookie

─── REFRESH TOKEN REUSE DETECTION ───

[Attacker] → POST /auth/refresh with stolen/old refresh token
     ├── Hash finds a REVOKED row (is_revoked = true)
     ├── REVOKE ALL sessions for this user (credential theft detected)
     ├── Log security_event (type="refresh_token_reuse")
     └── Response: 401 E401003 "Session revoked — possible token theft"

─── LOGOUT ───

[Client] → POST /auth/logout
     ├── Rotate current session to revoked
     ├── Clear refresh cookie
     └── Response: 200 { message: "logged out" }
```

### 1.3 Session Management with `admin.auth_sessions`

The `admin.auth_sessions` table already exists. Each login creates one row. The `refresh_token_hash` column stores SHA-256 of the opaque refresh token (not the JWT itself).

**Key operations:**
- **Login insert:** `AuthSession(user_id, refresh_token_hash, ip_address, user_agent, expires_at=now+7d)`
- **Refresh:** Lookup by hash → verify not revoked + not expired → revoke old → insert new
- **List sessions:** `SELECT WHERE user_id=? AND is_revoked=false` (all active sessions)
- **Revoke one:** `UPDATE SET is_revoked=true WHERE id=? AND user_id=?`
- **Revoke all:** `UPDATE SET is_revoked=true WHERE user_id=?` (all sessions invalidated)
- **Cleanup background:** Periodic job to `DELETE WHERE expires_at < now()` (or rely on TTL in Redis as secondary)

### 1.4 RBAC Enforcement Architecture

```
           ┌─────────────────────────────────────────────────┐
           │              require_role("owner")              │
           │  Factory: returns a Depends-compatible callable │
           │                                                 │
           │  1. Fetch current_user via get_current_user()   │
           │  2. Query admin.user_roles + admin.roles        │
           │  3. Check if any role.name matches param        │
           │  4. NOT found → raise 403 E403001              │
           └─────────────────────────────────────────────────┘

Usage in routes:

    @router.get("/catalog")
    async def list_catalog(
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(require_role("owner", "engineer", "contractor")),
    ):
        ...

    @router.post("/admin/do-stuff")
    async def admin_only(
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(require_role("engineer")),
    ):
        ...
```

**Design decision:** Use a **dependency factory pattern** (`require_role(*roles)`) rather than a decorator. This keeps routes testable without mocking, and keeps the dependency injection chain explicit.

**TOTP enforcement for engineer:** When TOTP is required for a role, a separate `require_2fa()` dependency checks:
- Does the user have the "engineer" role?
- Has this session completed TOTP verification? (track via a Redis flag keyed by `session_id:2fa_verified`)
- If not → return 401 with `x-require-2fa: true` header, client must redirect to TOTP verify endpoint.

### 1.5 Rate Limiting Architecture with Redis

```
                    ┌──────────────┐
                    │   Request    │
                    └──────┬───────┘
                           │
                    ┌──────▼───────┐
                    │  RateLimit   │
                    │  Middleware  │ ← ASGI middleware (wraps app)
                    └──────┬───────┘
                           │
            ┌──────────────┼──────────────┐
            │              │              │
     ┌──────▼──────┐ ┌────▼─────┐ ┌──────▼──────┐
     │ Global IP   │ │ Login    │ │ Refresh     │
     │ 100 req/min │ │ 5/15min  │ │ 20/hr       │
     │ (all routes)│ │ email+IP │ │ session_id  │
     └─────────────┘ └──────────┘ └─────────────┘
            │              │              │
            └──────────────┼──────────────┘
                           │
                    ┌──────▼───────┐
                    │   Redis      │
                    │ (Upstash)    │
                    └──────────────┘
```

**Algorithm:** Sliding window counter (Redis Sorted Set or INCR with TTL).

- **Global IP:** `rate:ip:<client_ip>` — INCR, EXPIRE 60s. If count > 100 → 429.
- **Login brute-force:** `rate:login:<email>:<ip>` — INCR, EXPIRE 900s (15min). If count > 5 → 429 E429002.
- **Refresh token:** `rate:refresh:<session_id>` — INCR, EXPIRE 3600s (1hr). If count > 20 → 429.

**Fail-closed vs fail-open:**
| Endpoint Category | Redis Down Behavior |
|---|---|
| `/auth/login`, `/auth/refresh` | **Fail-closed** → 503 "Service unavailable" |
| `/auth/register` | **Fail-closed** → 503 |
| `/health` | Fail-open (skip rate limiting) |
| Public read endpoints (GET catalog) | **Fail-open** with warning metric increment |
| Protected endpoints | Fail-closed (user already authed, but rate limiting degrades gracefully) |

**Why not in-memory on Cloud Run:** Cloud Run is stateless — each instance has its own memory. In-memory rate limiting would be per-instance, giving 2×-10× the intended limit depending on concurrency. Redis provides a single source of truth.

### 1.6 Metrics Architecture

```
PrometheusMiddleware (ASGI middleware, wraps entire app)
    │
    ├── request_count{method,path,status}  (counter)
    ├── request_latency_seconds{method,path} (histogram → p50/p95/p99)
    ├── active_sessions (gauge, updated on login/logout)
    ├── rate_limit_hits_total{limit_type} (counter)
    ├── redis_available (gauge: 1/0)
    └── db_pool_size, db_active_connections (gauge)

/metrics endpoint served by prometheus-fastapi-instrumentator or custom handler
```

**Recommendation:** Use `prometheus-fastapi-instrumentator` (already in `requirements.txt`) as the base for automatic request metrics, and add custom metrics via the `prometheus_client` library directly. This avoids reinventing the wheel while staying flexible.

---

## 2. Recommended File Structure

### 2.1 Files to Create

```
src/backend/app/
├── auth/                           ← NEW: Auth service package
│   ├── __init__.py
│   ├── dependencies.py             ← get_current_user, require_role, require_2fa
│   ├── errors.py                   ← AuthError codes (E401001–E401004, E403001, E429002)
│   ├── jwt.py                      ← JWT creation, validation, key loading
│   ├── password.py                 ← Argon2id hash/verify wrappers
│   ├── rate_limit.py               ← Redis rate limit checker (used by middleware)
│   ├── sessions.py                 ← Session CRUD (repo pattern)
│   ├── totp.py                     ← TOTP enrollment, verification, recovery codes
│   └── constants.py                ← Token lifetimes, cookie names, error codes
│
├── api/
│   ├── auth.py                     ← NEW: /auth/register, /auth/login, /auth/logout, /auth/refresh
│   ├── sessions.py                 ← NEW: /auth/sessions (list, revoke one, revoke all)
│   ├── totp.py                     ← NEW: /auth/totp/enroll, /auth/totp/verify, /auth/totp/recovery
│   └── __init__.py                 ← MODIFIED: add auth routers
│
├── middleware/
│   ├── __init__.py
│   ├── rate_limit.py               ← NEW: ASGI RateLimitMiddleware
│   └── prometheus.py               ← NEW: Prometheus metrics setup + custom metrics
│
├── repositories/
│   ├── base.py                     ← (exists)
│   └── auth.py                     ← NEW: AuthSessionRepo, UserRepo with auth-specific queries
│
├── schemas/
│   ├── auth.py                     ← NEW: RegisterRequest, LoginRequest, TokenResponse, etc.
│   └── totp.py                     ← NEW: TOTPEnrollResponse, TOTPVerifyRequest, etc.
│
├── services/
│   ├── base.py                     ← (exists)
│   ├── auth.py                     ← NEW: AuthService (register, login, refresh, logout)
│   └── totp_service.py            ← NEW: TOTPService (enroll, verify, reset)
│
├── core/
│   └── config.py                   ← MODIFIED: add auth/Redis/prometheus config vars
│
└── main.py                         ← MODIFIED: add auth routers, rate limit middleware, structured logging

src/backend/tests/
├── api/
│   ├── test_auth.py                ← NEW: integration tests for auth flows
│   ├── test_sessions.py            ← NEW: session list/revoke tests
│   └── test_totp.py                ← NEW: TOTP enrollment/verification tests
├── conftest.py                     ← MODIFIED: add auth fixtures (test user with roles, auth client)
└── middleware/
    └── test_rate_limit.py          ← NEW: rate limit middleware tests

src/docs/policies/                  ← NEW: policy documents directory
├── AUTH_SESSION_POLICY.md
├── RATE_LIMIT_POLICY.md
├── TOKEN_SECURITY_POLICY.md
├── RBAC_POLICY.md
└── COOKIE_CORS_POLICY.md

src/database/migrations/            ← Alembic migration for admin schema additions
└── versions/
    └── 008_auth_totp_rbac.py       ← NEW: TOTP columns on users, TOTP recovery codes table
```

### 2.2 Existing Files to Modify

| File | Changes |
|------|---------|
| `src/backend/app/core/config.py` | Add JWT_*, TOTP_*, RATE_LIMIT_*, REDIS_TLS, COOKIE_*, PROMETHEUS variables |
| `src/backend/app/api/__init__.py` | Import and include `auth_router`, `sessions_router`, `totp_router` |
| `src/backend/main.py` | Add RateLimitMiddleware, PrometheusMiddleware, structured logging setup |
| `src/backend/app/models/__init__.py` | Import new model (totp_recovery_codes, totp_secrets on User) |
| `src/backend/requirements.txt` | Add new packages (see §4.1) |
| `src/backend/tests/conftest.py` | Add `auth_headers`, `create_user_with_role`, `auth_client` fixtures |

---

## 3. Key Code Architecture Decisions

### 3.1 RS256 Key Management

| Aspect | Decision | Rationale |
|--------|----------|-----------|
| **Storage** | File-based PEM keys mounted via Cloud Run Secret Volume | JWKS adds complexity before scale requires it. Cloud Run secrets are managed, audited, and auto-rotatable. |
| **Format** | `private.pem` (PKCS#8) + `public.pem` | Standard format, supported by `cryptography` library |
| **Path** | `/etc/secrets/jwt/private.pem` and `/etc/secrets/jwt/public.pem` | Cloud Run convention for secret volumes |
| **Rotation** | New key at path `private.v2.pem`, old remains as fallback; JWT `kid` header selects key | Allows overlapping validity. Existing tokens continue working until expiry. |
| **Dev fallback** | Generate ephemeral keys on startup if no secret mounted | Developer experience: `python -c "from app.auth.jwt import _generate_dev_keys; _generate_dev_keys()"` |
| **Library** | `cryptography` (already in `python-jose[cryptography]`) | No new dependency needed |

**Key rotation procedure:**
1. Generate new keypair → upload as `jwt-private-v2` secret to Cloud Run.
2. Deploy revision with both secret volumes mounted.
3. App detects `private.v2.pem` exists → uses it for new tokens, but accepts tokens signed by `private.pem` (old key) via `kid` header.
4. After all tokens signed with old key expire (7d from rotation), remove old secret volume.
5. At no point is there a window where valid tokens are rejected.

### 3.2 Refresh Token Storage and Rotation

| Aspect | Decision |
|--------|----------|
| **Refresh token format** | Opaque: 32 random bytes, base64url-encoded (44 chars) |
| **Storage hash** | SHA-256 of the opaque token (NOT a JWT) |
| **DB location** | `admin.auth_sessions.refresh_token_hash` (column exists) |
| **Rotation** | Every refresh: old row `is_revoked=true`, INSERT new row with new hash |
| **Reuse detection** | If a refresh attempt matches a revoked hash → revoke ALL user sessions, log security event |
| **Expiry** | `expires_at = now() + 7 days`. Cleanup via background job. |
| **Cookie** | `refresh_token=<opaque>; HttpOnly; Secure; SameSite=Lax; Path=/api/v1/auth; Max-Age=604800` |

**Why opaque tokens instead of JWT for refresh?** Opaque tokens are:
- Immediately revocable (no JWT expiry loophole)
- Not self-contained — no information leak if stolen
- Standard pattern for refresh tokens (OAuth 2.0 BCP)

### 3.3 TOTP 2FA Implementation

| Aspect | Decision |
|--------|----------|
| **Library** | `pyotp` (lightweight, well-maintained, time-tested) |
| **QR generation** | `qrcode[pil]` — generate QR as PNG in-memory, return as base64 data URI |
| **Secret storage** | Encrypted at rest in DB column `admin.users.totp_secret` (Fernet encryption using derived key from main SECRET_KEY) |
| **Recovery codes** | 10× 8-character codes, stored hashed (SHA-256) in new `admin.totp_recovery_codes` table |
| **Verification window** | 30s step, 1 step window before/after (allows clock skew) |
| **Flow** | Enroll → scan QR → verify (prove) → enabled. No forced enrollment — user activates it via settings. |
| **Engineer enforcement** | `require_2fa()` dependency checks if user has engineer role → TOTP must be completed per-session |

**TOTP recovery flow:**
1. User enters a recovery code + new TOTP setup
2. System verifies the recovery code (SHA-256 hash match against stored codes)
3. If valid → delete all used recovery codes, clear TOTP secret
4. User goes through enrollment flow again
5. Recovery code is single-use: marked `used_at` in DB

### 3.4 Rate Limiting — Phase 7 Implementation (In-Memory) + Redis Upgrade Path (TD-004)

> ⚠️ **Architecture Decision (2026-05-04):** Redis provisioning + arq worker pool deferred to TD-004.
> Current platform has 0 real users — Cloud Run runs 1 instance. In-memory rate limiting is sufficient.
> Redis will be added when user count or infrastructure requires it. See `src/docs/tech-debt/TECH_DEBT_REGISTRY.md` TD-004.

#### Phase 7: In-Memory Rate Limiting (slowapi)

| Aspect | Decision |
|--------|----------|
| **Library** | `slowapi` — FastAPI/Starlette rate limiting built on top of `limits` library |
| **Storage** | In-memory (per-process) — acceptable for single Cloud Run instance |
| **Limitation** | Per-instance only; if Cloud Run scales to 2+ instances, each has independent limits (2× the intended rate). Mitigated by low traffic and Cloud Run min-instances=0. |
| **Upgrade path** | Replace with Redis-backed `slowapi` storage when TD-004 is promoted |

```python
# Phase 7 rate limiting with slowapi (in-memory)
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from slowapi.storage import InMemoryStorage

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri="memory://",
    default_limits=["100/minute"],
)

# In app setup:
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
```

#### TD-004: Redis-Backed Rate Limiting (Future)

| Aspect | Decision |
|--------|----------|
| **Library** | `redis[hiredis]` — `redis.asyncio` (already in requirements.txt) |
| **Connection** | Single client instance, created at startup, stored in app.state |
| **Upstash TLS** | `rediss://` scheme for TLS connections (Upstash requires it) |
| **Pool** | Connection pool = 5 (small, rate limiting is low-throughput) |
| **Health** | `app.state.redis_available` bool, updated every request via PING or SETNX |
| **Fallback** | On connection failure, fail-closed for auth endpoints, fail-open for public reads |

**Implementation pattern:**

```python
# app/middleware/rate_limit.py
from redis.asyncio import from_url as async_redis_from_url

class RateLimitMiddleware:
    def __init__(self, app, redis_url, settings):
        self.app = app
        self.redis = async_redis_from_url(redis_url, socket_timeout=1)
    
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        
        client_ip = self._get_client_ip(scope)
        path = scope["path"]
        
        # Global IP limit (all routes)
        if path not in ("/health", "/metrics"):  # skip for health/metrics
            allowed = await self._check_rate(f"rate:ip:{client_ip}", 100, 60)
            if not allowed:
                # ... send 429
                return
        
        await self.app(scope, receive, send)
```

### 3.5 Prometheus Metrics Integration

| Aspect | Decision |
|--------|----------|
| **Library** | `prometheus-fastapi-instrumentator` (already in requirements.txt) + `prometheus_client` |
| **Approach** | Use instrumentator for automatic request metrics, add custom metrics via prometheus_client |
| **Custom metrics** | `login_attempts_total{status}`, `refresh_events_total`, `session_count`, `rate_limit_hits{type}` |
| **Exposition** | Instrumentator auto-registers `/metrics` endpoint |
| **Histogram buckets** | Default + [0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0] for p50/p95/p99 |

The UAT requirement says `latency_p50, latency_p95, latency_p99` — the instrumentator's histogram provides `le` buckets from which these percentiles are derived. No additional instrumentation needed.

### 3.6 Structured JSON Logging

| Aspect | Decision |
|--------|----------|
| **Library** | `structlog` (already in requirements.txt) |
| **Configuration** | Configure at app startup in `main.py` lifespan |
| **Processors** | `structlog.stdlib.filter_by_level` → `structlog.stdlib.add_logger_name` → `structlog.stdlib.add_log_level` → `structlog.processors.TimeStamper(fmt="iso")` → `structlab.processors.JSONRenderer()` |
| **Integration** | Replace `logging.getLogger()` calls with `structlog.get_logger()`, OR configure `structlog.stdlib.PositionalArgumentsFormatter` to work with stdlib logging |
| **Request context** | Middleware that adds `request_id`, `client_ip`, `user_id` to log context |
| **Output** | JSON lines to stdout (Cloud Run captures and forwards to Cloud Logging) |

**Implementation approach:**
```python
# In main.py lifespan startup:
import structlog

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer() if settings.DEBUG else structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)
```

### 3.7 Password Hashing (Argon2id)

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| **Algorithm** | argon2id | Already in requirements.txt. Memory-hard, resistant to side-channel and GPU attacks. |
| **Time cost** | 3 (iterations) | OWASP 2023 recommendation for interactive auth |
| **Memory cost** | 64 MiB (`65536 KiB`) | OWASP minimum for production |
| **Parallelism** | 4 | Good balance on Cloud Run vCPU |
| **Hash length** | 32 bytes | Standard output length |
| **Salt length** | 16 bytes | Auto-generated per hash by argon2-cffi |

**Implementation:**
```python
from argon2 import PasswordHasher
ph = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16)

def hash_password(password: str) -> str:
    return ph.hash(password)

def verify_password(password: str, hash: str) -> bool:
    try:
        return ph.verify(hash, password)
    except argon2.exceptions.VerifyMismatchError:
        return False
```

### 3.8 Cookie Settings

| Parameter | Login (Refresh Cookie) | Logout (Clear) |
|-----------|------------------------|----------------|
| **Name** | `refresh_token` | `refresh_token` |
| **HttpOnly** | `true` | `true` |
| **Secure** | `true` (always — even dev, since CORS allows localhost) | `true` |
| **SameSite** | `lax` (default; use `strict` for extra security, but `lax` allows top-level GET navigations) | `lax` |
| **Path** | `/api/v1/auth` (scoped to auth endpoints only — not sent to other API paths) | `/api/v1/auth` |
| **Domain** | _not set_ (defaults to origin — no wildcard) | _not set_ |
| **Max-Age** | `604800` (7 days in seconds) | `0` (immediate expiry) |

**Why `SameSite=Lax` instead of `Strict`:** `Strict` would prevent the refresh cookie from being sent when the user navigates from an external link to the SPA. `Lax` allows top-level GET navigations while blocking CSRF-prone POST embeds. Combined with `HttpOnly` + `Secure`, this is the OWASP-recommended baseline.

**CSRF note:** Since the refresh cookie is `SameSite=Lax` and `HttpOnly`, and the SPA reads the access token from the login response body (not a cookie), CSRF protection for the auth endpoints is naturally strong. The access token in `Authorization: Bearer` header (which the browser does NOT auto-send) protects all other endpoints. Additional CSRF tokens are not required for this architecture.

---

## 4. Dependency Analysis

### 4.1 Python Packages to Add

| Package | Version | Purpose |
|---------|---------|---------|
| `pyotp` | `>=2.9.0,<3.0.0` | TOTP generation and verification (RFC 6238) |
| `qrcode[pil]` | `>=7.4.2,<8.0.0` | QR code generation for TOTP enrollment |
| `cryptography` | (already pulled by `python-jose[cryptography]` but should be pinned) | RS256 key handling, Fernet encryption for TOTP secrets |
| `prometheus-fastapi-instrumentator` | already in requirements.txt | Autometrics |
| `structlog` | already in requirements.txt | Structured logging |

**Add to requirements.txt:**
```
# === Auth ===
pyotp>=2.9.0,<3.0.0
qrcode[pil]>=7.4.2,<8.0.0
```

No need to add `redis[hiredis]` separately — `redis>=5.2.0` already installed and hiredis is optional but recommended for performance. The existing `redis>=5.2.0,<6.0.0` is sufficient.

### 4.2 External Services Needed

| Service | Purpose | Configuration |
|---------|---------|---------------|
| **Upstash Redis** (or any managed Redis) | Rate limiting state, TOTP session flags | `REDIS_URL=rediss://:<password>@<host>:<port>` |
| **Cloud Run Secret Manager** | RS256 private/public keys | `/etc/secrets/jwt/private.pem`, `/etc/secrets/jwt/public.pem` |
| **Existing Neon PostgreSQL** | Session + TOTP + user persistence | Already configured |

### 4.3 Cloud Run Secrets to Create

| Secret Name | Path (volume mount) | Content |
|-------------|---------------------|---------|
| `jwt-private-key` | `/etc/secrets/jwt/private.pem` | RS256 PRIVATE KEY (PKCS#8 PEM) |
| `jwt-public-key` | `/etc/secrets/jwt/public.pem` | RS256 PUBLIC KEY (PEM) |
| `jwt-private-v2-key` | `/etc/secrets/jwt/private.v2.pem` | (future rotation) |

### 4.4 Configuration Variables to Add to `config.py`

```python
# === Auth / JWT ===
JWT_PRIVATE_KEY_PATH: str = "/etc/secrets/jwt/private.pem"
JWT_PUBLIC_KEY_PATH: str = "/etc/secrets/jwt/public.pem"
JWT_ALGORITHM: str = "RS256"
JWT_KID: str = "v1"  # Key ID for JWT header (used for rotation)
ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
REFRESH_TOKEN_EXPIRE_DAYS: int = 7

# === TOTP ===
TOTP_ISSUER_NAME: str = "SCAFFOLD"
TOTP_SECRET_ENCRYPTION_KEY: str = ""  # Fernet key; default derived from SECRET_KEY

# === Cookie ===
COOKIE_REFRESH_NAME: str = "refresh_token"
COOKIE_PATH: str = "/api/v1/auth"
COOKIE_SAME_SITE: str = "lax"  # "lax" or "strict"
COOKIE_SECURE: bool = True  # Always true (even in dev)

# === Rate Limiting ===
RATE_LIMIT_GLOBAL_MAX: int = 100
RATE_LIMIT_GLOBAL_WINDOW_SECONDS: int = 60
RATE_LIMIT_LOGIN_MAX: int = 5
RATE_LIMIT_LOGIN_WINDOW_SECONDS: int = 900  # 15 min
RATE_LIMIT_REFRESH_MAX: int = 20
RATE_LIMIT_REFRESH_WINDOW_SECONDS: int = 3600  # 1 hr
RATE_LIMIT_FAIL_CLOSED_ENDPOINTS: list[str] = ["/auth/login", "/auth/refresh", "/auth/register"]

# === Auth Error Codes (documented, not configurable but centralized) ===
# E401001 — Token expired
# E401002 — User inactive/disabled
# E401003 — Session revoked (token theft)
# E401004 — Refresh token expired
# E403001 — Insufficient role
# E429001 — Global rate limit
# E429002 — Login brute-force limit
```

**Remove or update old config vars:**
- `JWT_ALGORITHM: str = "HS256"` → change to `"RS256"`
- `ACCESS_TOKEN_EXPIRE_MINUTES: int = 30` → change to `15`
- `RATE_LIMIT_REQUESTS: int = 100` → keep but clarify it's the global limit
- `RATE_LIMIT_WINDOW_SECONDS: int = 60` → keep

---

## 5. Implementation Wave Order

### Wave 1 — Foundation (Parallel)

These have no internal dependencies and can be built in parallel:

| Task | Files | Est. Effort |
|------|-------|-------------|
| **1a. Config update** | `config.py` — add all new env vars | 0.5 hr |
| **1b. Password service** | `auth/password.py` — argon2id hash/verify | 0.5 hr |
| **1c. Auth error codes** | `auth/errors.py` + `auth/constants.py` | 0.5 hr |
| **1d. Auth schemas** | `schemas/auth.py`, `schemas/totp.py` | 1 hr |
| **1e. Auth repository** | `repositories/auth.py` — UserRepo + AuthSessionRepo | 1 hr |
| **1f. JWT module** | `auth/jwt.py` — key loading, RS256 sign/verify | 2 hr |
| **1g. Migration 008** | `008_auth_totp_rbac.py` — TOTP columns + recovery codes table | 1 hr |
| **1h. Policy documents** | 5 markdown files under `src/docs/policies/` | 2 hr |

### Wave 2 — Business Logic (Depends on Wave 1)

| Task | Files | Depends On |
|------|-------|------------|
| **2a. Auth service** | `services/auth.py` — register/login/refresh/logout | 1a, 1b, 1c, 1d, 1e, 1f |
| **2b. TOTP service** | `services/totp_service.py` | 1d, 1g |
| **2c. Auth dependencies** | `auth/dependencies.py` — get_current_user, require_role, require_2fa | 1f, 2a, 2b |
| **2d. Session management service** | Add to `services/auth.py` or separate `services/session_service.py` | 1e, 2a |

### Wave 3 — Infrastructure (Depends on Wave 1)

| Task | Files | Depends On |
|------|-------|------------|
| **3a. Rate limit logic** | `auth/rate_limit.py` — Redis checkers | 1a |
| **3b. Rate limit middleware** | `middleware/rate_limit.py` — ASGI middleware | 3a |
| **3c. Prometheus middleware** | `middleware/prometheus.py` — custom metrics setup | 1a |
| **3d. Structured logging** | Configure in `main.py` lifespan | 1a |

### Wave 4 — API Routes (Depends on Wave 2 + Wave 3)

| Task | Files | Depends On |
|------|-------|------------|
| **4a. Auth router** | `api/auth.py` — register/login/logout/refresh | 2a, 2c, 3a, 3b |
| **4b. Sessions router** | `api/sessions.py` — list/revoke/revoke-all | 2d, 2c |
| **4c. TOTP router** | `api/totp.py` — enroll/verify/recovery | 2b |
| **4d. Update api/__init__.py** | Wire in all new routers | 4a, 4b, 4c |
| **4e. Update main.py** | Wire middleware, structured logging, prometheus | 4d, 3b, 3c, 3d |

### Wave 5 — Integration & Harden (Depends on Wave 4)

| Task | Files | Depends On |
|------|-------|------------|
| **5a. RBAC gate existing routes** | Modify catalog.py, projects.py, etc. — add `Depends(require_role(...))` | 2c |
| **5b. Tests: auth flows** | `tests/api/test_auth.py` | 4a |
| **5c. Tests: sessions** | `tests/api/test_sessions.py` | 4b |
| **5d. Tests: TOTP** | `tests/api/test_totp.py` | 4c |
| **5e. Tests: rate limit** | `tests/middleware/test_rate_limit.py` | 3b |
| **5f. Test conftest update** | Add auth fixtures | 5b-5e |
| **5g. CORS/TrustedHost harden** | Review + tighten CORS_ORIGINS in config | 4e |

### Parallelism Strategy

```
Week 1:  Wave 1 (all parallel) → Wave 2 + Wave 3 (parallel)
Week 2:  Wave 4 (all) → begin Wave 5
Week 3:  Wave 5 (tests, RBAC gating, hardening)
```

---

## 6. Security Considerations

### 6.1 Token Storage Recommendations

| Token | Storage | Why |
|-------|---------|-----|
| **Access token (JWT)** | Frontend memory (React state / Zustand store) | Never persisted to any storage. Lost on page refresh → refresh flow re-issues. XSS cannot read in-memory state as easily as localStorage. |
| **Refresh token** | HttpOnly Secure SameSite cookie | Not accessible from JavaScript at all. Immune to XSS. Protected against CSRF by SameSite+Lax. |
| **TOTP secret** | DB at rest, encrypted via Fernet | Derived encryption key from SECRET_KEY (or separate TOTP_SECRET_ENCRYPTION_KEY). Fernet provides authenticated encryption. |
| **RS256 private key** | Cloud Run Secret Volume | File permissions 0400. Never logged. Never in source control. |

**Important:** The frontend codebase MUST be audited to ensure no `localStorage.setItem("access_token", ...)` or `sessionStorage.setItem(...)` calls exist. The access token must be held in Zustand store (in-memory) and attached to each request via an Axios/fetch interceptor.

### 6.2 CSRF Protection

For an SPA with a cookie-based refresh token:

**Threat:** An attacker tricks the logged-in user's browser into making `POST /auth/refresh` with their valid cookie, gaining a new access token.

**Mitigations:**
1. **`SameSite=Lax`** — prevents cookie from being sent on POST requests from external origins.
2. **`Path=/api/v1/auth`** — cookie is NOT sent to any other API path. An attacker cannot use it against `/api/v1/projects`, for example.
3. **Access token in `Authorization` header** — all non-auth endpoints rely on the Bearer token, not cookies. CSRF for those endpoints is impossible because browsers don't auto-send `Authorization` headers.
4. **(Optional) Custom CSRF header:** `POST /auth/refresh` can require a `X-Refresh-Token: 1` custom header. Since CORS requires `Access-Control-Allow-Headers` and preflight for custom headers, this effectively prevents simple CSRF. However, this adds complexity that may not be needed given SameSite+Lax coverage.

**Recommendation:** Start with `SameSite=Lax` + `HttpOnly` + scoped `Path`. Add custom header requirement for `/auth/refresh` if security audit demands it.

### 6.3 Key Rotation Procedure

```
1. Generate new keypair:
   ssh-keygen -t rsa -b 4096 -m PKCS8 -f private.v2.pem
   openssl rsa -in private.v2.pem -pubout -out public.v2.pem

2. Upload to Cloud Run Secret Manager as 'jwt-private-v2-key'

3. Deploy new revision with BOTH secret volumes:
   - /etc/secrets/jwt/private.pem  (old)
   - /etc/secrets/jwt/private.v2.pem (new)

4. App auto-detects private.v2.pem → sets KID="v2" for NEW tokens
   Old KID="v1" tokens still validate against old public key

5. After 7 days (max token lifetime), remove old secret volume

6. Rename v2 to primary for next rotation cycle
```

**Validation logic in `auth/jwt.py`:**
- Decode JWT header → extract `kid`
- If `kid == "v1"` → load `public.pem`
- If `kid == "v2"` → load `public.v2.pem` (or derive from private)
- Verify signature with the correct key

### 6.4 Rate Limit Bypass Prevention

| Attack Vector | Mitigation |
|--------------|------------|
| **IP spoofing via `X-Forwarded-For`** | Use `X-Forwarded-For` as source of truth only behind trusted proxy (Cloud Run). Take the first IP in the chain. Validate format. |
| **IP rotation (botnet)** | Login limit is per `email+IP` pair — attacker would need one credential per IP. At scale, the global IP rate limit kicks in (100 req/min per IP). |
| **Redis key exhaustion** | Set appropriate TTLs on all rate limit keys. Keys auto-expire. No unbounded key growth. |
| **Race condition (burst)** | Use Redis INCR (atomic) rather than GET+SET. For window sliding, use sorted set with ZREMRANGEBYSCORE + ZCARD (atomic Lua script). |
| **Cloud Run concurrency** | Rate limiting is Redis-backed (not in-memory), so it's instance-count-agnostic. 10 instances × 10 concurrent requests each all share the same Redis key. |

**Recommended Redis Lua script for sliding window:**

```lua
-- Sliding window rate limiter
-- KEYS[1] = rate limit key
-- ARGV[1] = window size in seconds
-- ARGV[2] = max requests
-- ARGV[3] = current timestamp

local now = tonumber(ARGV[3])
local window = tonumber(ARGV[1])
local max = tonumber(ARGV[2])
local window_start = now - window

-- Remove old entries
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', window_start)

-- Count current window
local count = redis.call('ZCARD', KEYS[1])

if count >= max then
    return 0  -- rate limited
end

-- Add current request
redis.call('ZADD', KEYS[1], now, now .. ':' .. math.random())
redis.call('EXPIRE', KEYS[1], window)
return 1  -- allowed
```

**Simpler alternative (INCR + EXPIRE):** For most rate limits, a simpler counter with sliding window approximation works:

```python
async def check_rate(self, key: str, max_count: int, window_sec: int) -> bool:
    pipe = self.redis.pipeline()
    now = int(time.time())
    pipe.incr(key)
    pipe.expire(key, window_sec)
    count, _ = await pipe.execute()
    return count <= max_count
```

This is not perfectly precise (it's a fixed window starting from first request), but for 100 req/min it's within acceptable tolerance. Use the Lua script for tighter accuracy needs.

### 6.5 TOTP Recovery Code Security

| Measure | Implementation |
|---------|---------------|
| **Storage** | SHA-256 hashed (not encrypted — one-way) |
| **Generation** | `secrets.token_urlsafe(6)` → 8 chars, 48 bits of entropy per code |
| **Count** | 10 codes per enrollment |
| **Validation** | Hash incoming code, compare against all unexpired/unused hashes |
| **Single-use** | Mark `used_at` on match. Reuse → already marked → rejected. |
| **Regeneration** | On successful recovery, invalidate all old codes and generate new set |
| **Brute force** | Rate limit on `/auth/totp/recovery` endpoint (same as login limit) |

### 6.6 Redis Unavailability Handling

```
┌──────────────────────┐
│   Redis connection   │
│      fails/times out │
└──────────┬───────────┘
           │
     ┌─────▼─────┐
     │ Is this a  │
     │ login or   │      YES ──→ Return 503 "Service temporarily unavailable"
     │ refresh    │             Log warning + increment prometheus metric
     │ endpoint?  │             (Fail-closed — better to deny auth than risk bypass)
     └─────┬─────┘
           │ NO
           │
     ┌─────▼─────┐
     │ Is this a  │
     │ public GET │      YES ──→ Allow request, skip rate limiting
     │ endpoint?  │             Increment "rate_limit_bypassed" metric
     └─────┬─────┘             Log warning
           │ NO
           │
     ┌─────▼─────┐
     │ Protected  │
     │ endpoint   │      ──→ User already authenticated (JWT valid)
     │ (authed)   │             Allow request, skip rate limiting
     └───────────┘             But do NOT skip RBAC check (DB-based, not Redis)
                                Increment "rate_limit_bypassed" metric
```

---

## 7. Code Snippets / Pseudocode

### 7.1 FastAPI Auth Dependency: `get_current_user`

```python
# app/auth/dependencies.py

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.admin import User
from app.auth.jwt import decode_access_token
from app.core.database import get_db
from app.repositories.auth import UserRepository

security_scheme = HTTPBearer(auto_error=False)  # optional — some routes don't require auth

async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Extract and validate the current user from the JWT access token.
    
    Raises:
        401 E401001 — Token expired or invalid
        401 E401002 — User inactive or not found
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "E401000", "message": "Missing authorization header"},
        )
    
    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "E401001", "message": "Token expired or invalid"},
        )
    
    user_repo = UserRepository(db)
    user = await user_repo.get_active_by_id(payload["sub"])
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "E401002", "message": "User not found or inactive"},
        )
    
    return user
```

### 7.2 RBAC Dependency: `require_role`

```python
# app/auth/dependencies.py

from typing import Annotated
from fastapi import Depends, HTTPException, status
from app.models.admin import User, Role

class RoleChecker:
    def __init__(self, *allowed_roles: str):
        self.allowed_roles = allowed_roles
    
    async def __call__(self, current_user: User = Depends(get_current_user)) -> User:
        """Check that the current user has at least one of the allowed roles."""
        # current_user.user_roles is eagerly loaded or fetched here
        user_role_names = {ur.role.name for ur in current_user.user_roles}
        
        if not any(role in user_role_names for role in self.allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "E403001", "message": "Insufficient permissions"},
            )
        
        return current_user


# Usage:
require_owner = RoleChecker("Project Owner")
require_engineer = RoleChecker("Design Engineer")
require_any_authenticated = RoleChecker("Project Owner", "Design Engineer", "Contractor")

# In routes:
@router.get("/catalog")
async def list_catalog(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_any_authenticated),
):
    ...
```

**Performance note:** The `current_user.user_roles` relationship must be eagerly loaded to avoid N+1. Either use `selectinload` in the `get_current_user` dependency, or fetch roles separately in `RoleChecker.__call__`:

```python
# Option: fetch roles in RoleChecker (avoids modifying get_current_user)
async def __call__(
    self,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    # Fetch roles via relationship query
    result = await db.execute(
        select(Role).join(UserRole).where(
            UserRole.user_id == current_user.id,
            Role.name.in_(self.allowed_roles),
        )
    )
    if result.scalars().first() is None:
        raise HTTPException(...)
    return current_user
```

### 7.3 JWT Token Creation / Validation

```python
# app/auth/jwt.py

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt, JWTError

from app.core.config import settings

# Lazy-loaded keys
_private_key = None
_public_key = None
_public_key_fallback = None  # For rotation: old public key


def _load_keys():
    global _private_key, _public_key, _public_key_fallback
    
    private_path = Path(settings.JWT_PRIVATE_KEY_PATH)
    if private_path.exists():
        _private_key = private_path.read_text()
    
    public_path = Path(settings.JWT_PUBLIC_KEY_PATH)
    if public_path.exists():
        _public_key = public_path.read_text()
    
    # Check for rotation key (v2)
    private_v2_path = Path(settings.JWT_PRIVATE_KEY_PATH.replace(".pem", ".v2.pem"))
    if private_v2_path.exists():
        # For tokens, we use the latest private key
        _private_key = private_v2_path.read_text()
        # Old public key still needed for validation
        _public_key_fallback = _public_key
        _public_key = Path(settings.JWT_PUBLIC_KEY_PATH.replace(".pem", ".v2.pem")).read_text()


def create_access_token(user_id: str, role_names: list[str]) -> str:
    """Create a short-lived RS256-signed JWT access token."""
    if _private_key is None:
        _load_keys()
    
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "role": role_names,
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        "jti": str(uuid.uuid4()),
        "iss": settings.APP_NAME.lower(),
        "kid": settings.JWT_KID,
    }
    return jwt.encode(payload, _private_key, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    """Decode and verify RS256 JWT access token."""
    if _public_key is None:
        _load_keys()
    
    try:
        # First try with current public key
        return jwt.decode(
            token, _public_key, algorithms=[settings.JWT_ALGORITHM],
            issuer=settings.APP_NAME.lower(),
        )
    except JWTError:
        # Try fallback key (rotation scenario)
        if _public_key_fallback:
            try:
                return jwt.decode(
                    token, _public_key_fallback, algorithms=[settings.JWT_ALGORITHM],
                    issuer=settings.APP_NAME.lower(),
                )
            except JWTError:
                return None
        return None
```

**Note on `jose` vs `PyJWT`:** The project already has `python-jose[cryptography]`. However, `python-jose` is in maintenance mode. If this becomes problematic, consider switching to `PyJWT[crypto]` directly:

```
PyJWT>=2.9.0,<3.0.0
```

`PyJWT` is actively maintained and supports RS256 with `cryptography` backend directly. This would replace the `python-jose` dependency.

### 7.4 Refresh Token Rotation Flow

```python
# services/auth.py (pseudocode)

import secrets
import hashlib
from datetime import datetime, timedelta, timezone

async def refresh_access_token(
    db: AsyncSession,
    redis: Redis,
    request: Request,
) -> dict:
    """Handle refresh token rotation.
    
    1. Extract opaque refresh token from cookie
    2. Hash it (SHA-256)
    3. Find matching session in admin.auth_sessions
    4. Check reuse (revoked hash found → credential theft)
    5. Check expiry
    6. Revoke old session
    7. Create new refresh token + session
    8. Issue new access token
    9. Return response with new cookie
    """
    raw_token = request.cookies.get(settings.COOKIE_REFRESH_NAME)
    if not raw_token:
        raise HTTPException(401, {"code": "E401004", "message": "No refresh token"})
    
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    
    session_repo = AuthSessionRepository(db)
    session = await session_repo.get_by_hash(token_hash)
    
    if session is None:
        raise HTTPException(401, {"code": "E401004", "message": "Invalid refresh token"})
    
    # --- REUSE DETECTION ---
    if session.is_revoked:
        # Credential theft! Revoke ALL sessions for this user
        await session_repo.revoke_all_for_user(session.user_id)
        # Log security event
        await _log_security_event(db, session.user_id, "refresh_token_reuse", request)
        raise HTTPException(
            401,
            {"code": "E401003", "message": "Session revoked — possible token theft"},
        )
    
    # Check expiry
    if session.expires_at < datetime.now(timezone.utc):
        raise HTTPException(401, {"code": "E401004", "message": "Refresh token expired"})
    
    # --- ROTATION ---
    # Revoke old session
    await session_repo.revoke(session.id)
    
    # Create new refresh token
    new_raw_token = secrets.token_urlsafe(32)
    new_token_hash = hashlib.sha256(new_raw_token.encode()).hexdigest()
    new_session = await session_repo.create(
        user_id=session.user_id,
        refresh_token_hash=new_token_hash,
        ip_address=request.client.host,
        user_agent=request.headers.get("user-agent", ""),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    
    # Issue new access token
    user_repo = UserRepository(db)
    user = await user_repo.get_by_id(session.user_id)
    role_names = [ur.role.name for ur in user.user_roles]
    access_token = create_access_token(str(user.id), role_names)
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "refresh_cookie_value": new_raw_token,
    }
```

### 7.5 Rate Limiter Middleware

```python
# middleware/rate_limit.py (pseudocode)

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

class RateLimitMiddleware(BaseHTTPMiddleware):
    """ASGI middleware for Redis-backed rate limiting.
    
    Applies:
      - Global IP rate limit (all routes except health/metrics)
      - Login brute-force limit (per email+IP)
      - Refresh token limit (per session)
    
    Fail-closed for auth endpoints when Redis is down.
    Fail-open for public read endpoints (with warning metric).
    """
    
    def __init__(self, app, redis_client, settings):
        super().__init__(app)
        self.redis = redis_client
        self.settings = settings
        self.redis_available = True
    
    async def dispatch(self, request, call_next):
        if not self.redis_available:
            return await self._handle_redis_down(request, call_next)
        
        client_ip = self._get_client_ip(request)
        path = request.url.path
        
        # Skip rate limiting for health and metrics
        if path in ("/health", "/health/ready", "/health/startup", "/metrics"):
            return await call_next(request)
        
        # 1. Global IP rate limit
        if path.startswith("/api/v1"):
            allowed = await self._check_rate(
                f"rate:ip:{client_ip}",
                self.settings.RATE_LIMIT_GLOBAL_MAX,
                self.settings.RATE_LIMIT_GLOBAL_WINDOW_SECONDS,
            )
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    content={"code": "E429001", "message": "Too many requests"},
                )
        
        # 2. Login brute-force (checked in the route handler, not middleware)
        #    because it needs the request body (email) which is consumed by route.
        #    Instead, the login route calls rate_limit.check_login_limit() explicitly.
        
        response = await call_next(request)
        return response
    
    async def _check_rate(self, key: str, max_count: int, window_sec: int) -> bool:
        """Atomic sliding window counter using Redis INCR + EXPIRE."""
        try:
            pipe = self.redis.pipeline()
            pipe.incr(key)
            pipe.expire(key, window_sec)
            count, _ = await pipe.execute()
            return count <= max_count
        except redis.RedisError:
            self.redis_available = False
            raise  # Let caller decide fail-closed vs fail-open
    
    async def _handle_redis_down(self, request, call_next):
        """Handle requests when Redis is unavailable."""
        path = request.url.path
        # Fail-closed for auth endpoints
        if path.startswith(("/api/v1/auth/login", "/api/v1/auth/refresh", "/api/v1/auth/register")):
            return JSONResponse(
                status_code=503,
                content={"code": "E503001", "message": "Service temporarily unavailable"},
            )
        # Fail-open for everything else (with warning)
        metrics.rate_limit_bypassed.inc()
        return await call_next(request)
```

### 7.6 TOTP Enrollment / Verification Flow

```python
# services/totp_service.py (pseudocode)

import pyotp
import qrcode
import io
import base64
import hashlib

class TOTPService:
    
    async def enroll(self, user: User, db: AsyncSession) -> dict:
        """Generate TOTP secret, return provisioning URI + QR code."""
        secret = pyotp.random_base32()
        totp = pyotp.TOTP(secret)
        provisioning_uri = totp.provisioning_uri(
            name=user.email,
            issuer_name=settings.TOTP_ISSUER_NAME,
        )
        
        # Generate QR code as base64 PNG
        qr = qrcode.make(provisioning_uri)
        buf = io.BytesIO()
        qr.save(buf, format="PNG")
        qr_b64 = base64.b64encode(buf.getvalue()).decode()
        
        # Store encrypted secret temporarily (pending verification)
        encrypted_secret = self._encrypt_secret(secret)
        await self._store_pending_secret(user.id, encrypted_secret, db)
        
        return {
            "secret": secret,  # Show once to user for manual entry
            "provisioning_uri": provisioning_uri,
            "qr_code": f"data:image/png;base64,{qr_b64}",
        }
    
    async def verify(self, user: User, code: str, db: AsyncSession) -> bool:
        """Verify TOTP code against stored secret. On success, activate TOTP."""
        encrypted_secret = await self._get_stored_secret(user.id, db)
        if not encrypted_secret:
            return False
        secret = self._decrypt_secret(encrypted_secret)
        totp = pyotp.TOTP(secret)
        if totp.verify(code, valid_window=1):  # ±30s
            # Activate: persist encrypted secret permanently
            await self._activate_totp(user.id, encrypted_secret, db)
            # Generate recovery codes
            recovery_codes = await self._generate_recovery_codes(user.id, db)
            return {"verified": True, "recovery_codes": recovery_codes}
        return {"verified": False}
    
    async def verify_session(self, user: User, code: str, session_id: str, redis) -> bool:
        """Verify TOTP and mark session as 2FA-complete in Redis."""
        # requires TOTP to already be activated
        if not user.totp_secret:
            return False
        secret = self._decrypt_secret(user.totp_secret)
        totp = pyotp.TOTP(secret)
        if totp.verify(code, valid_window=1):
            # Mark session in Redis with TTL = refresh_token lifetime
            await redis.setex(f"2fa:{session_id}", 604800, "verified")
            return True
        return False
```

### 7.7 Prometheus Metrics Setup

```python
# middleware/prometheus.py

from prometheus_client import Counter, Histogram, Gauge
from prometheus_fastapi_instrumentator import Instrumentator

# Custom metrics
login_attempts_total = Counter(
    "scaffold_login_attempts_total",
    "Total login attempts",
    ["status"],  # success, failure
)

refresh_events_total = Counter(
    "scaffold_refresh_events_total",
    "Total refresh token events",
    ["status"],  # success, rotation, reuse_detected
)

session_count = Gauge(
    "scaffold_active_sessions",
    "Number of active sessions (approximate, updated periodically)",
)

rate_limit_hits = Counter(
    "scaffold_rate_limit_hits_total",
    "Total rate limit hits",
    ["limit_type"],  # global_ip, login_brute, refresh, ai_default_deny
)

redis_available = Gauge(
    "scaffold_redis_available",
    "Redis availability (1 = available, 0 = unavailable)",
)

rate_limit_bypassed = Counter(
    "scaffold_rate_limit_bypassed_total",
    "Requests bypassed due to Redis outage",
    ["endpoint"],
)

def setup_metrics(app):
    """Configure Prometheus metrics instrumentation."""
    instrumentator = Instrumentator(
        should_group_status_codes=True,
        should_ignore_untemplated=True,
        should_instrument_requests_inprogress=True,
        excluded_handlers=["/metrics", "/health", "/health/ready"],
        inprogress_name="scaffold_http_requests_in_progress",
        latency_name="scaffold_http_request_duration_seconds",
        latency_ buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
    )
    instrumentator.instrument(app).expose(app)
```

---

## 8. Policy Documents Outline

Each policy document under `src/docs/policies/` must be a brief Markdown file (1-2 pages) describing the implemented policy:

### 8.1 `AUTH_SESSION_POLICY.md`
- admin schema session table structure (already exists, reference it)
- Session creation on login
- Session revocation (individual and bulk)
- Refresh token rotation and reuse detection
- Session listing API
- Session expiry and cleanup (TTL + background job)
- IP address and user agent tracking

### 8.2 `RATE_LIMIT_POLICY.md`
- Global IP rate limit (100 req/min, sliding window)
- Login brute-force limit (5 attempts / 15 min / email+IP pair)
- Refresh token limit (20 refreshes / hour / session)
- AI endpoints: default-deny until Phase 11/15
- Redis backend requirement (never in-memory on Cloud Run)
- Fail-closed vs fail-open behavior per endpoint category
- Error codes: E429001, E429002

### 8.3 `TOKEN_SECURITY_POLICY.md`
- Access token: JWT RS256, 15 min lifetime, in Authorization header only
- Refresh token: opaque 32-byte random, 7 day lifetime, HttpOnly cookie only
- No token storage in localStorage/sessionStorage
- RS256 key management: Cloud Run Secret Volume, PKCS#8 PEM format
- Key rotation procedure: overlapping key lifetimes with `kid` header
- Token theft response: session revocation on refresh token reuse

### 8.4 `RBAC_POLICY.md`
- Three roles: Project Owner, Design Engineer, Contractor (seeded in admin.roles)
- Role assignment via admin.user_roles (global scope, no project-scoping for MVP)
- Permission matrix (what each role can access)
- TOTP 2FA requirement for Design Engineer role
- Error code E403001 for insufficient permissions
- Positive/negative test expectations

### 8.5 `COOKIE_CORS_POLICY.md`
- Refresh token cookie: HttpOnly, Secure, SameSite=Lax, Path=/api/v1/auth
- CORS configuration: allow_credentials=True, specific origins (not *)
- TrustedHost middleware configuration
- No CSRF token requirement (mitigated by SameSite + custom header pattern)
- Access token never set as cookie

---

## Implementation Checklist Summary

### Pre-requisites
- [ ] Upstash Redis provisioned and REDIS_URL configured
- [ ] RS256 keypair generated and uploaded to Cloud Run Secret Manager
- [ ] `.env` updated with all new config variables
- [ ] `src/docs/policies/` directory created

### Wave 1 (parallel foundation)
- [ ] `config.py` updated with all new env vars
- [ ] `auth/password.py` — argon2id wrapper
- [ ] `auth/errors.py` + `auth/constants.py`
- [ ] `schemas/auth.py` + `schemas/totp.py`
- [ ] `repositories/auth.py` — UserRepo, AuthSessionRepo
- [ ] `auth/jwt.py` — RS256 sign/verify
- [ ] Migration 008 — TOTP columns + recovery codes table
- [ ] 5 policy documents

### Wave 2 (auth business logic)
- [ ] `services/auth.py` — register, login, refresh, logout
- [ ] `services/totp_service.py` — enroll, verify, recovery
- [ ] `auth/dependencies.py` — get_current_user, require_role, require_2fa

### Wave 3 (infrastructure)
- [ ] `auth/rate_limit.py` — Redis check functions
- [ ] `middleware/rate_limit.py` — ASGI middleware
- [ ] `middleware/prometheus.py` — custom metrics
- [ ] structured logging configured in main.py

### Wave 4 (API routes)
- [ ] `api/auth.py` — register/login/logout/refresh endpoints
- [ ] `api/sessions.py` — list/revoke/revoke-all endpoints
- [ ] `api/totp.py` — enroll/verify/recovery endpoints
- [ ] `api/__init__.py` — wire in new routers
- [ ] `main.py` — wire middleware, logging, metrics

### Wave 5 (hardening + tests)
- [ ] RBAC gated on all existing routes (catalog, projects, etc.)
- [ ] CORS origins hardened (no wildcard in production)
- [ ] Test: auth flows (registration, login, 401 cases)
- [ ] Test: refresh token rotation + reuse detection
- [ ] Test: TOTP enrollment + verification + recovery
- [ ] Test: session list + revoke
- [ ] Test: rate limiting (global, login, refresh)
- [ ] Test: RBAC positive/negative cases
- [ ] Test: Redis unavailable scenarios

---

## RESEARCH COMPLETE

The above document provides a complete architectural blueprint for Phase 7 implementation. Key architectural decisions are:
1. **FastAPI DI** (not middleware) for auth enforcement
2. **RS256** with file-based PEM keys + `kid` rotation
3. **Opaque refresh tokens** with SHA-256 hash storage
4. **Sliding window Redis counters** for rate limiting
5. **`pyotp` + `qrcode`** for TOTP
6. **`prometheus-fastapi-instrumentator`** for metrics
7. **`structlog`** for structured JSON logging
8. **Three-wave parallelism** for efficient implementation

The handoff file has been updated at `bridge/latest-handoff.json` for Cipher integration.
