"""Reset CI rate limit keys in Redis for post-deploy test acceleration.

SAFETY: Only deletes keys that match CI test patterns:
  - Keys containing "ci-fileopen" (test email prefix)
  - Keys containing "ci-integ" (integration test email prefix)
  - Keys containing "e2e-" (E2E test email prefix)
  - Keys containing "scaffold-ci.example.com" (test email domain)

Production user rate limit buckets are NEVER touched.
If no CI-specific keys are found, the script is a no-op.

Usage:
    python scratch/reset_rate_limit_keys.py
    REDIS_URL=redis://... python scratch/reset_rate_limit_keys.py
"""

from __future__ import annotations

import os
import sys

# CI test identity substrings — ONLY these buckets are reset.
# Production user buckets are never deleted.
CI_KEY_PATTERNS = (
    "ci-fileopen",
    "ci-integ",
    "e2e-",
    "scaffold-ci.example.com",
    "IsolationA",
    "IsolationB",
    "CI File Open",
    "CI Integration",
)


def _is_ci_key(key_str: str) -> bool:
    """Check if a rate limit key belongs to CI test traffic."""
    lower = key_str.lower()
    return any(pattern.lower() in lower for pattern in CI_KEY_PATTERNS)


def main() -> None:
    redis_url = os.environ.get("REDIS_URL", "").strip()
    if not redis_url:
        print("REDIS_URL not set — skipping rate limit reset (in-memory mode)")
        return

    try:
        import redis as redis_lib

        r = redis_lib.Redis.from_url(redis_url, socket_connect_timeout=10)

        if not r.ping():
            print("Redis PING failed — skipping reset")
            return

        # Find all slowapi rate limit keys
        all_keys = r.keys("LIMITS:*")
        if not all_keys:
            print("Rate limit reset: 0 keys found (clean slate)")
            r.close()
            return

        # Filter to CI-only keys — production keys are NEVER deleted
        ci_keys = [k for k in all_keys if _is_ci_key(k.decode())]
        total = len(all_keys)

        if not ci_keys:
            print(f"Rate limit reset: {total} keys found, 0 are CI — no action needed")
            print("Rate limit reset: production buckets preserved")
            r.close()
            return

        # Delete only CI keys
        deleted = r.delete(*ci_keys)
        print(f"Rate limit reset: {deleted} CI keys deleted out of {total} total keys")
        print(f"Rate limit reset: {total - deleted} production keys preserved")

        r.close()
        print("Rate limit reset: SUCCESS — CI buckets cleared, tests can proceed")

    except ImportError:
        print("redis library not installed — skipping reset", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"Rate limit reset failed: {exc}", file=sys.stderr)
        print("Tests will use retry/backoff fallback (65s per attempt)")


if __name__ == "__main__":
    main()
