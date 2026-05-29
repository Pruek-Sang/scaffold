import sys
from pathlib import Path
import os
import re
from sqlalchemy import create_engine, text

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT))

# Load .env from root
from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")

db_url = os.environ.get("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/scaffold_ci")
sync_url = re.sub(r"\+asyncpg", "", db_url)

try:
    engine = create_engine(sync_url)
    with engine.connect() as conn:
        print("Searching pg_type globally for 'electrical_loads'...")
        res = conn.execute(text("select t.typname, t.typrelid, t.typtype, n.nspname, t.typnamespace from pg_type t join pg_namespace n on t.typnamespace = n.oid where t.typname like '%electrical_loads%'"))
        rows = res.fetchall()
        print(f"Found {len(rows)} matching types globally:")
        for r in rows:
            print(f"  Type: {r[0]} | typrelid: {r[1]} | typtype: {r[2]} | Schema: {r[3]} (namespace: {r[4]})")
except Exception as e:
    print(f"Error: {e}")
