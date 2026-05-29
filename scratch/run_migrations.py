import sys
from pathlib import Path
import re
import os

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT))

# Load .env from root
from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")

from shared.utils.db_url import normalize_database_url_for_asyncpg
import alembic.config
from alembic import command

MIGRATIONS_ROOT = PROJECT_ROOT / "src" / "database" / "migrations"
alembic_cfg_path = str(MIGRATIONS_ROOT / "alembic.ini")

db_url = os.environ.get("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/scaffold_ci")
normalized_url, _ = normalize_database_url_for_asyncpg(db_url)
sync_url = re.sub(r"\+asyncpg", "", normalized_url)

cfg = alembic.config.Config(alembic_cfg_path)
cfg.set_main_option("script_location", str(MIGRATIONS_ROOT))
cfg.set_main_option("sqlalchemy.url", sync_url)

masked_url = re.sub(r":([^@:]+)@", ":***@", sync_url)
print(f"Upgrading database at {masked_url} to head...")
command.upgrade(cfg, "head")
print("Migration completed successfully!")
