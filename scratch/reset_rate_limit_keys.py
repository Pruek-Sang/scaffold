"""Reset rate limit keys in Redis for post-deploy test acceleration.

Used by CD workflow to clear rate limit buckets BEFORE running post-deploy
tests, so tests don't have to wait for the 60s sliding window to expire.

This is production-safe because:
1. It only deletes keys with the LIMITS: prefix (slowapi rate limit keys)
2. It requires REDIS_URL to be set (only available in CD context)
3. It does NOT disable rate limiting — it only resets counters to zero
4. Rate limiting resumes immediately after reset

Usage:
    python scratch/reset_rate_limit_keys.py
    # OR with explicit URL:
    REDIS_URL=redis://... python scratch/reset_rate_limit_keys.py
"""

from __future__ import annotations

import os
import sys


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

        # Find all slowapi rate limit keys (prefix: LIMITS:*)
        keys = r.keys("LIMITS:*")
        if not keys:
            print("Rate limit reset: 0 keys found (clean slate)")
            r.close()
            return

        # Delete all rate limit keys
        deleted = r.delete(*keys)
        print(f"Rate limit reset: deleted {deleted}/{len(keys)} keys")

        # Verify
        remaining = r.keys("LIMITS:*")
        print(f"Rate limit reset: {len(remaining)} keys remaining")

        r.close()

        if remaining:
            print(f"WARNING: {len(remaining)} keys could not be deleted", file=sys.stderr)
            sys.exit(1)

        print("Rate limit reset: SUCCESS — all buckets cleared, tests can proceed immediately")

    except ImportError:
        print("redis library not installed — skipping reset", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"Rate limit reset failed: {exc}", file=sys.stderr)
        # Don't fail the workflow — tests will use retry/backoff as fallback
        print("Tests will use retry/backoff fallback (65s per attempt)")


if __name__ == "__main__":
    main()
