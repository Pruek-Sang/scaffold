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

import alembic.config
from alembic import command
from alembic.script import ScriptDirectory
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine

MIGRATIONS_ROOT = PROJECT_ROOT / "src" / "database" / "migrations"
alembic_cfg_path = str(MIGRATIONS_ROOT / "alembic.ini")

db_url = os.environ.get("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/scaffold_ci")
sync_url = re.sub(r"\+asyncpg", "", db_url)

cfg = alembic.config.Config(alembic_cfg_path)
cfg.set_main_option("script_location", str(MIGRATIONS_ROOT))
cfg.set_main_option("sqlalchemy.url", sync_url)

# Read head from script directory
script = ScriptDirectory.from_config(cfg)
print("Heads in scripts directory:", script.get_heads())

# Read current version from DB
engine = create_engine(sync_url)
with engine.connect() as conn:
    context = MigrationContext.configure(conn)
    print("Current version in DB:", context.get_current_revision())
