# Rate Limit Policy

## Overview

SCAFFOLD uses **slowapi** with `InMemoryStorage` for rate limiting. Redis is explicitly **not required** for rate limiting in the current implementation (deferred to TD-004). This is a conscious trade-off: in-memory limits are per-process and reset on restart, but avoid the operational complexity of a Redis dependency.

## Limits

| Endpoint Group | Limit | Window | Error Code |
|---------------|-------|--------|------------|
| Global (all endpoints) | 100 requests | 1 minute | E429001 |
| Login (`POST /api/v1/auth/login`) | 5 attempts | 15 minutes | E429002 |
| Token refresh (`POST /api/v1/auth/refresh`) | 20 attempts | 1 hour | E429002 |

Every full page load rotates the refresh cookie once, so ordinary page loads count towards the refresh limit. `Retry-After` on a 429 is the time until the oldest counted request leaves the moving window. If the counter cannot be read, it is the whole window.

## Implementation

Rate limiting is applied via slowapi's `@Limiter.limit()` decorator on individual routes and `Limiter` middleware for global limits. The limiter is initialized in the FastAPI app lifespan with:

```python
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri="memory://",
    default_limits=["100/minute"],
)
```

## AI Endpoint Default-Deny

All AI/LLM endpoints carry a **default-deny** rate limit strategy. If no explicit limit is configured, the endpoint inherits the global limit. Endpoints that consume LLM tokens (chat, generation) should have stricter limits applied explicitly — this is deferred to the implementation phase where actual token costs are known.

## Redis Upgrade Path (TD-004)

When TD-004 is addressed:

1. Change the storage backend from `"memory://"` to a Redis-backed schema.
2. Switch `slowapi` to use `RedisStorage` from `slowapi.storage_redis`.
3. Limits become persistent across restarts and shared across multiple app instances.
4. The config values (`RATE_LIMIT_*`) remain unchanged — only the storage backend changes.

## Proactive Throttling

In addition to slowapi rate limits, login endpoints use **proactive throttling**: the repository checks the count of recent failed login attempts (via `SecurityEvent` with `event_type='login_failed'`) before even attempting password verification. This reduces computational overhead from Argon2id hashing against brute-force attacks.
