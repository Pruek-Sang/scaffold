"""Quick probe of live API endpoints to verify contract for smoke tests."""
import os
import requests, json, sys, time

URL = "https://scaffold-gateway-rc5mtgajza-as.a.run.app"
TS = int(time.time() * 1000)

# 1. Login
r = requests.post(f"{URL}/api/v1/auth/login",
    json={"email": "e2e-live@scaffold-ci.example.com", "password": os.environ["SMOKE_SEED_PASSWORD"]},
    timeout=15)
print(f"1. Login: {r.status_code}")
if r.status_code != 200:
    print(f"   FAIL: {r.text[:200]}")
    sys.exit(1)
token = r.json()["access_token"]
h = {"Authorization": f"Bearer {token}"}

# 2. /me
r = requests.get(f"{URL}/api/v1/me", headers=h, timeout=15)
me = r.json()
user_id = me.get("id")
print(f"2. /me: user_id={user_id}, roles={me.get('roles', [])}")

# 3. Create project
r = requests.post(f"{URL}/api/v1/projects", headers=h,
    json={"name": f"Live Smoke Probe {TS}", "code": f"PROBE-{TS}", "owner_id": user_id}, timeout=15)
print(f"3. Create project: {r.status_code}")
if r.status_code not in (200, 201):
    print(f"   FAIL: {r.text[:300]}")
    sys.exit(1)
pid = r.json()["id"]
print(f"   project_id={pid}")

# 4. Brief turn — first try to see the error message
r = requests.post(f"{URL}/api/v1/brief/projects/{pid}/turns", headers=h,
    json={"input": {"type": "text", "content": "Single-story, 2 bedrooms, east-facing house"}},
    timeout=60)
print(f"4. Brief: {r.status_code}")
print(f"   response: {r.text[:500]}")
if r.status_code in (200, 201):
    brief = r.json()
    mapping = brief.get("mapping", {})
    prog = mapping.get("program", {})
    site_map = mapping.get("site", {})
    print(f"   program={json.dumps(prog)[:300]}")
    print(f"   site={json.dumps(site_map)[:200]}")
    print(f"   spec_generated={brief.get('spec_generated')}")
    print(f"   spec_id={brief.get('spec_id')}")
    print(f"   unresolved={brief.get('unresolved')}")
    print(f"   follow_up_questions={brief.get('follow_up_questions')}")

# 5. RAG status (allow failure)
try:
    r = requests.get(f"{URL}/api/v1/rag/status", headers=h, timeout=15)
    print(f"5. RAG status: {r.status_code}")
    if r.status_code == 200:
        print(f"   source_count={r.json().get('source_count', '?')}")
except Exception as e:
    print(f"5. RAG status: ERROR {e}")

# 6. Cleanup (always try)
try:
    r = requests.delete(f"{URL}/api/v1/projects/{pid}", headers=h, timeout=15)
    print(f"6. Delete project: {r.status_code}")
except Exception as e:
    print(f"6. Delete project: ERROR {e}")

print("\nAll probes done.")
