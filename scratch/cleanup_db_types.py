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
        print("Querying pg_class for schema 'bim' (OID: 180263)...")
        # relkind explanation: r = ordinary table, i = index, S = sequence, v = view, c = composite type, t = TOAST table, f = foreign table
        res = conn.execute(text("select relname, relkind from pg_class where relnamespace = 180263 order by relkind, relname"))
        rows = res.fetchall()
        print(f"Found {len(rows)} relations:")
        for r in rows:
            print(f"  {r[0]} (kind: {r[1]})")
except Exception as e:
    print(f"Error: {e}")
