# Cookie & CORS Policy

## Overview

SCAFFOLD uses httpOnly cookies for refresh token transport and CORS headers to control cross-origin access. No CSRF token is required because SameSite=Lax provides sufficient protection for the auth cookie.

## Refresh Cookie Settings

| Attribute | Value | Rationale |
|-----------|-------|-----------|
| Name | `refresh_token` | Configurable via `COOKIE_REFRESH_NAME` |
| Path | `/api/v1/auth` | Only sent to auth endpoints — minimizes exposure |
| HttpOnly | `true` | Not accessible from JavaScript (XSS mitigation) |
| Secure | `true` (default) | Only sent over HTTPS; disabled for localhost in development |
| SameSite | `lax` | Prevents CSRF by not sending on cross-site POST |
| Max-Age | 604800 (7 days) | Matches refresh token expiry |

## Why No CSRF Token

SCAFFOLD's auth cookie is protected by `SameSite=Lax`, which means:

- The cookie is **not sent** on cross-site requests initiated by `<form>` POST, `<img>` tags, or other CSRF vectors.
- The cookie **is sent** on same-site navigation (top-level GET navigations), which is safe.
- Since the refresh token cookie is `HttpOnly` and only consumed by the backend at `/api/v1/auth/refresh`, there is no JavaScript surface for CSRF exploitation.

**Conclusion**: A separate CSRF token is unnecessary overhead. SameSite=Lax + HttpOnly provides defense-in-depth.

## CORS Configuration

CORS is configured via the `CORS_ORIGINS` setting (see `src/backend/app/core/config.py`). The default is `["*"]` for development; production must set explicit origins.

### Production CORS (recommended):

```
CORS_ORIGINS=["https://app.scaffold-bim.com","https://admin.scaffold-bim.com"]
```

### CORS Middleware Settings

| Setting | Value | Notes |
|---------|-------|-------|
| `allow_origins` | From `CORS_ORIGINS` config | Explicit list in production |
| `allow_credentials` | `true` | Required for cookie-based auth |
| `allow_methods` | `["*"]` | All standard HTTP methods |
| `allow_headers` | `["*"]` | All headers including Authorization |

### Important

When `allow_credentials=True` (required for cookies), the `Access-Control-Allow-Origin` header **cannot** be `*`. The server will explicitly return the matching origin from the `CORS_ORIGINS` list. This means the frontend origin **must** be in the allow list.

## Development vs Production

| Setting | Development | Production |
|---------|-------------|------------|
| COOKIE_SECURE | `False` (set in .env) | `True` |
| CORS_ORIGINS | `["*"]` | Explicit domain list |
| SameSite | `lax` | `lax` |

## Security Considerations

1. **No localStorage for tokens**: Access tokens stay in JS memory. Refresh tokens are httpOnly cookies.
2. **Path restriction**: `Path=/api/v1/auth` prevents the cookie from being sent to other API endpoints.
3. **HTTPS enforcement**: `Secure=true` ensures the cookie is never sent over plain HTTP.
4. **Scope limitation**: The cookie only contains a refresh token — it cannot be used for direct API access.
