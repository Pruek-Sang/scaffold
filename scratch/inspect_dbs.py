import os
import re
from pathlib import Path
from sqlalchemy import create_engine, text

def inspect_db(url, label):
    sync_url = re.sub(r"\+asyncpg", "", url)
    masked_url = re.sub(r":([^@:]+)@", ":***@", sync_url)
    print(f"\n==================================================")
    print(f"Inspecting {label}: {masked_url}")
    print(f"==================================================")
    try:
        engine = create_engine(sync_url)
        with engine.connect() as conn:
            # 1. Alembic version
            try:
                res = conn.execute(text("select version_num from public.alembic_version"))
                row = res.fetchone()
                print(f"Alembic Version: {row[0] if row else 'None (empty table)'}")
            except Exception:
                print("Alembic Version: Table public.alembic_version does not exist")

            # 2. Schemas
            res_ns = conn.execute(text("select oid, nspname from pg_namespace where nspname in ('bim', 'admin')"))
            ns_map = {row[1]: row[0] for row in res_ns.fetchall()}
            print("Schema OIDs:", ns_map)

            # 3. Tables
            for schema in ('admin', 'bim'):
                if schema in ns_map:
                    oid = ns_map[schema]
                    res_t = conn.execute(text(f"select relname from pg_class where relnamespace = {oid} and relkind = 'r' order by relname"))
                    tables = [r[0] for r in res_t.fetchall()]
                    print(f"Tables in '{schema}': {len(tables)}")
                    if tables:
                        print(f"  {', '.join(tables)}")

            # 4. Types matching electrical_loads
            if 'bim' in ns_map:
                bim_oid = ns_map['bim']
                res_type = conn.execute(text(f"select typname, typrelid, typtype from pg_type where typnamespace = {bim_oid} and typname like '%electrical%'"))
                types = res_type.fetchall()
                print(f"Electrical types in 'bim': {len(types)}")
                for t in types:
                    print(f"  {t[0]} (typrelid: {t[1]}, typtype: {t[2]})")
                    
    except Exception as e:
        print(f"Connection failed: {e}")

if __name__ == "__main__":
    # Local default
    inspect_db("postgresql://postgres:postgres@localhost:5432/scaffold_ci", "Local DB")
    
    # Neon URL
    PROJECT_ROOT = Path(__file__).resolve().parents[1]
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
    neon_url = os.environ.get("DATABASE_URL")
    if neon_url:
        inspect_db(neon_url, "Neon DB")
    else:
        print("\nNeon DB URL not found in environment or .env")
