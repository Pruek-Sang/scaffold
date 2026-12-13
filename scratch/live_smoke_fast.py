#!/usr/bin/env python3
"""
Live Smoke Fast — HTTP-only Cloud Run checks (Python 3 stdlib).

Replaces scratch/live_smoke_fast.ps1 for self-hosted Linux runners without pwsh.
Preserves the same assertions and JSON_RESULT_BEGIN / JSON_RESULT_END contract.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

TIMEOUT_SECONDS = 45


def _request(
    method: str,
    url: str,
    headers: dict[str, str] | None = None,
    body: Any = None,
    timeout: int = TIMEOUT_SECONDS,
) -> tuple[int, str, float]:
    """Send an HTTP request and return (status_code, text_body, elapsed_ms)."""
    data = None
    if body is not None:
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        data = raw
        if headers is None:
            headers = {}
        headers.setdefault("Content-Type", "application/json")

    req = Request(url, data=data, headers=headers or {}, method=method)
    t0 = time.perf_counter()
    try:
        resp = urlopen(req, timeout=timeout)
        text = resp.read().decode("utf-8", errors="replace")
        elapsed = (time.perf_counter() - t0) * 1000
        return resp.status, text, elapsed
    except HTTPError as exc:
        elapsed = (time.perf_counter() - t0) * 1000
        err_body = exc.read().decode("utf-8", errors="replace")
        return exc.code, err_body, elapsed


def _try_parse_json(text: str) -> Any:
    """Return parsed JSON or None."""
    if not text or not text.strip():
        return None
    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return None


def _body_lower(text: str) -> str:
    return text.lower()


# ---------------------------------------------------------------------------
# Check helpers
# ---------------------------------------------------------------------------

ResultDict = dict[str, Any]


def check_gateway_health(api_url: str) -> list[ResultDict]:
    results: list[ResultDict] = []
    for path, name in [("/health", "gateway /health"), ("/health/ready", "gateway /health/ready")]:
        try:
            status, text, ms = _request("GET", f"{api_url}{path}")
            ok = status == 200
            results.append({
                "flow": "health-http",
                "name": name,
                "pass": ok,
                "status": status,
                "expected": 200,
                "ms": round(ms, 0),
                "detail": None,
            })
        except Exception as exc:
            results.append({
                "flow": "health-http",
                "name": name,
                "pass": False,
                "status": None,
                "expected": 200,
                "ms": None,
                "detail": str(exc),
            })
    return results


def check_frontend_root(frontend_url: str) -> list[ResultDict]:
    results: list[ResultDict] = []
    for path, name in [("/", "frontend /"), ("/this-route-does-not-exist-12345", "frontend SPA fallback")]:
        try:
            status, text, ms = _request("GET", f"{frontend_url}{path}")
            lower = _body_lower(text)
            ok = (status == 200
                  and "<!doctype html>" in lower
                  and "listbucketresult" not in lower)
            results.append({
                "flow": "health-http",
                "name": name,
                "pass": ok,
                "status": status,
                "expected": 200,
                "ms": round(ms, 0),
                "detail": None,
            })
        except Exception as exc:
            results.append({
                "flow": "health-http",
                "name": name,
                "pass": False,
                "status": None,
                "expected": 200,
                "ms": None,
                "detail": str(exc),
            })
    return results


def check_frontend_health(frontend_url: str) -> list[ResultDict]:
    results: list[ResultDict] = []
    try:
        status, text, ms = _request("GET", f"{frontend_url}/health")
        parsed = _try_parse_json(text)
        ok = status == 200 and parsed is not None
        results.append({
            "flow": "health-http",
            "name": "frontend /health",
            "pass": ok,
            "status": status,
            "expected": 200,
            "ms": round(ms, 0),
            "detail": None,
        })
    except Exception as exc:
        results.append({
            "flow": "health-http",
            "name": "frontend /health",
            "pass": False,
            "status": None,
            "expected": 200,
            "ms": None,
            "detail": str(exc),
        })
    return results


def check_rag_direct_protected(rag_url: str) -> list[ResultDict]:
    results: list[ResultDict] = []
    try:
        status, text, ms = _request("GET", f"{rag_url}/health")
        ok = status == 403
        results.append({
            "flow": "health-http",
            "name": "rag direct /health protected",
            "pass": ok,
            "status": status,
            "expected": 403,
            "ms": round(ms, 0),
            "detail": None,
        })
    except Exception as exc:
        results.append({
            "flow": "health-http",
            "name": "rag direct /health protected",
            "pass": False,
            "status": None,
            "expected": 403,
            "ms": None,
            "detail": str(exc),
        })
    return results


# ---------------------------------------------------------------------------
# Auth context
# ---------------------------------------------------------------------------

def create_auth_context(api_url: str, prefix: str, password: str) -> dict[str, Any]:
    """Register a unique account, login, return dict with email, user_id, auth_headers."""
    email = f"{prefix}-{uuid.uuid4().hex[:12]}@scaffold-ci.example.com"
    # register
    reg_status, reg_text, _ = _request("POST", f"{api_url}/api/v1/auth/register", body={
        "email": email,
        "password": password,
        "display_name": "Live Smoke",
    })
    if reg_status not in (200, 201):
        raise RuntimeError(f"register HTTP {reg_status}: {reg_text[:300]}")
    reg_json = _try_parse_json(reg_text)
    user_id = reg_json.get("id") if reg_json else None

    # login
    login_status, login_text, _ = _request("POST", f"{api_url}/api/v1/auth/login", body={
        "email": email,
        "password": password,
    })
    if login_status != 200:
        raise RuntimeError(f"login HTTP {login_status}: {login_text[:300]}")
    login_json = _try_parse_json(login_text)
    token = login_json.get("access_token") if login_json else None
    if not token:
        raise RuntimeError("login succeeded but no access_token in response")

    return {
        "email": email,
        "user_id": user_id,
        "auth_headers": {"Authorization": f"Bearer {token}"},
    }


# ---------------------------------------------------------------------------
# Auth-brief flow
# ---------------------------------------------------------------------------

def check_auth_brief(api_url: str) -> list[ResultDict]:
    results: list[ResultDict] = []
    try:
        auth = create_auth_context(api_url, "fast-brief", "SmokeTest!2026")
        project_code = f"FS-{uuid.uuid4().hex[:6].upper()}"
        headers = auth["auth_headers"]

        # create project
        proj_status, proj_text, proj_ms = _request(
            "POST", f"{api_url}/api/v1/projects",
            headers=headers,
            body={
                "owner_id": auth["user_id"],
                "name": f"Fast Smoke Brief {project_code}",
                "code": project_code,
            },
        )
        if proj_status not in (200, 201):
            raise RuntimeError(f"project HTTP {proj_status}: {proj_text[:300]}")
        proj_json = _try_parse_json(proj_text)

        # submit brief turn
        proj_id = proj_json["id"]
        try:
            brief_status, brief_text, brief_ms = _request(
                "POST", f"{api_url}/api/v1/brief/projects/{proj_id}/turns",
                headers=headers,
                body={
                    "conversation_id": None,
                    "input": {
                        "type": "text",
                        "content": "House 2 floors 3 bedrooms 2 bathrooms budget 2.5 million THB land 50 sqw",
                    },
                },
            )
        finally:
            _request("DELETE", f"{api_url}/api/v1/projects/{proj_id}", headers=headers)

        if brief_status not in (200, 201):
            raise RuntimeError(f"brief HTTP {brief_status}: {brief_text[:500]}")
        brief_json = _try_parse_json(brief_text)

        has_mapping = brief_json is not None and brief_json.get("mapping") is not None
        mode = brief_json.get("mode") if brief_json else None
        has_mode = mode is not None and str(mode).strip() != ""
        ok = has_mapping and has_mode

        results.append({
            "flow": "auth-brief",
            "name": "register/login/project/brief",
            "pass": ok,
            "status": brief_status,
            "expected": "200|201 with mapping",
            "ms": round(brief_ms, 0),
            "project_id": proj_json.get("id") if proj_json else None,
            "mode": mode,
            "spec_generated": brief_json.get("spec_generated") if brief_json else None,
            "detail": None,
        })
    except Exception as exc:
        results.append({
            "flow": "auth-brief",
            "name": "register/login/project/brief",
            "pass": False,
            "status": None,
            "expected": "200|201 with mapping",
            "ms": None,
            "project_id": None,
            "mode": None,
            "spec_generated": None,
            "detail": str(exc),
        })
    return results


# ---------------------------------------------------------------------------
# RAG-gateway flow
# ---------------------------------------------------------------------------

def check_rag_gateway(api_url: str) -> list[ResultDict]:
    results: list[ResultDict] = []
    try:
        auth = create_auth_context(api_url, "fast-rag", "RagAuthTest!2026")
        headers = auth["auth_headers"]

        # GET rag/status
        status_code, status_text, status_ms = _request(
            "GET", f"{api_url}/api/v1/rag/status",
            headers=headers,
        )
        if status_code != 200:
            raise RuntimeError(f"rag/status HTTP {status_code}: {status_text[:300]}")
        status_json = _try_parse_json(status_text)

        # POST rag/search
        search_code, search_text, search_ms = _request(
            "POST", f"{api_url}/api/v1/rag/search",
            headers=headers,
            body={
                "query": "single house two floors",
                "top_k": 3,
                "embedding_mode": "none",
            },
        )
        if search_code != 200:
            raise RuntimeError(f"rag/search HTTP {search_code}: {search_text[:300]}")
        search_json = _try_parse_json(search_text)

        vector_ready = status_json.get("vector_ready") if status_json else None
        hits = search_json.get("hits") if search_json else None
        ok = vector_ready is not None and hits is not None

        results.append({
            "flow": "rag-gateway",
            "name": "gateway rag status/search",
            "pass": ok,
            "status": f"status={status_code}; search={search_code}",
            "expected": "200; 200",
            "ms": round(status_ms + search_ms, 0),
            "vector_ready": vector_ready,
            "hits_count": len(hits) if isinstance(hits, list) else None,
            "detail": None,
        })
    except Exception as exc:
        results.append({
            "flow": "rag-gateway",
            "name": "gateway rag status/search",
            "pass": False,
            "status": None,
            "expected": "200; 200",
            "ms": None,
            "vector_ready": None,
            "hits_count": None,
            "detail": str(exc),
        })
    return results


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Live Smoke Fast — Cloud Run smoke checks.")
    parser.add_argument("--api-url", required=True, help="Gateway URL")
    parser.add_argument("--frontend-url", required=True, help="Web portal URL")
    parser.add_argument("--rag-url", required=True, help="RAG service URL")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    api_url = args.api_url.rstrip("/")
    frontend_url = args.frontend_url.rstrip("/")
    rag_url = args.rag_url.rstrip("/")

    # Run all checks in parallel using threads
    all_results: list[ResultDict] = []
    check_fns = [
        lambda: check_gateway_health(api_url),
        lambda: check_frontend_root(frontend_url),
        lambda: check_frontend_health(frontend_url),
        lambda: check_rag_direct_protected(rag_url),
        lambda: check_auth_brief(api_url),
        lambda: check_rag_gateway(api_url),
    ]

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(fn) for fn in check_fns]
        for fut in as_completed(futures):
            try:
                group = fut.result(timeout=120)
                all_results.extend(group)
            except Exception as exc:
                all_results.append({
                    "flow": "unknown",
                    "name": str(exc),
                    "pass": False,
                    "status": None,
                    "expected": None,
                    "ms": None,
                    "detail": str(exc),
                })

    # Sort for deterministic output
    all_results.sort(key=lambda r: (r["flow"], r["name"]))

    # --- Human-readable table ---
    header = f"{'flow':<20} {'name':<40} {'pass':<6} {'status':<12} {'expected':<20} {'ms':<8} detail"
    print(header)
    print("-" * len(header))
    for r in all_results:
        detail = r.get("detail") or ""
        if len(detail) > 80:
            detail = detail[:77] + "..."
        print(
            f"{r['flow']:<20} "
            f"{r['name']:<40} "
            f"{str(r['pass']):<6} "
            f"{str(r.get('status') or ''):<12} "
            f"{str(r.get('expected') or ''):<20} "
            f"{str(r.get('ms') or ''):<8} "
            f"{detail}"
        )
    print()

    # --- JSON result block ---
    print("JSON_RESULT_BEGIN")
    print(json.dumps(all_results, indent=2, ensure_ascii=False, default=str))
    print("JSON_RESULT_END")

    # --- Exit code ---
    failed = [r for r in all_results if not r["pass"]]
    if failed:
        print(f"Live smoke failed: {len(failed)} check(s) failed.", file=sys.stderr)
        return 1
    print(f"Live smoke passed: {len(all_results)} check(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
