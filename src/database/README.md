# 🗄️ Database Layer — SCAFFOLD

## Architecture

```
database/
├── migrations/              # Versioned schema changes (Alembic)
│   └── versions/            # Sequential migration files
├── seeds/                   # Development seed data
├── schemas/                 # DDL schema definitions (reference)
├── scripts/                 # Management utilities
│   ├── seed.py              # Seed database
│   ├── backup.sh            # Backup script
│   └── restore.sh           # Restore script
└── docs/                    # Data dictionary & ERD
```

## Migration Policy (World-Class Standard)

### Golden Rules:
1. **Every schema change MUST have a migration** — No manual DDL in production
2. **Migrations are versioned** — Sequential, timestamped, never edited after merge
3. **Rollback script included** — Every `upgrade()` has a `downgrade()`
4. **Migration tested in CI** — `alembic upgrade head` runs in CI pipeline
5. **No data in migrations** — Migrations change schema only; seeds load data

### Commands:
```bash
# Create new migration (auto-detect changes)
cd src/database
alembic revision --autogenerate -m "add_users_table"

# Apply all pending migrations
alembic upgrade head

# Rollback one migration
alembic downgrade -1

# View migration history
alembic history

# Seed database
python scripts/seed.py
```

## Database Design

| Table | Purpose | Notes |
|-------|---------|-------|
| `users` | User accounts | OAuth + email/password |
| `sessions` | User sessions | Redis-backed with DB fallback |
| `projects` | Design projects | Linked to users |
| `designs` | Electrical designs | Linked to projects |

## Environment Configs

| File | Environment | Usage |
|------|-------------|-------|
| `.env.database` | All | Database credentials template |
| `seeds/dev/` | Development | Sample data for local dev |
| `seeds/test/` | Testing | Deterministic test fixtures |
| `seeds/prod/` | Production | Initial reference data only |

## Best Practices
- ✅ Foreign keys with ON DELETE CASCADE where appropriate
- ✅ Indexes on foreign key columns and query patterns
- ✅ UUID primary keys (no sequential ID leakage)
- ✅ Timestamps on every table (`created_at`, `updated_at`)
- ✅ Soft deletes where data retention is required
- ❌ No business logic in triggers (keep in application layer)
- ❌ No stored procedures (use application-level transactions)
