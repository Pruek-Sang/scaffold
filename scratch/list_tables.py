import sys
from pathlib import Path
import os
from sqlalchemy import create_engine, text

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT))

# Load .env from root
from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")

db_url = os.environ.get("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/scaffold_ci")
# Convert to sync URL
import re
sync_url = re.sub(r"\+asyncpg", "", db_url)

try:
    engine = create_engine(sync_url)
    with engine.connect() as conn:
        result = conn.execute(text("select version_num from public.alembic_version"))
        row = result.fetchone()
        print(f"Alembic version: {row[0] if row else 'None'}")
except Exception as e:
    print(f"Error: {e}")
