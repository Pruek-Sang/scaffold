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
    # VACUUM cannot be run inside a transaction block
    engine = create_engine(sync_url, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        print("Running VACUUM on pg_type...")
        try:
            conn.execute(text("VACUUM pg_type"))
            print("VACUUM pg_type completed.")
        except Exception as e:
            print(f"VACUUM pg_type failed: {e}")

        print("Running ANALYZE on pg_type...")
        try:
            conn.execute(text("ANALYZE pg_type"))
            print("ANALYZE pg_type completed.")
        except Exception as e:
            print(f"ANALYZE pg_type failed: {e}")

except Exception as e:
    print(f"Error: {e}")
