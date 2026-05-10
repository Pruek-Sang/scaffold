$ErrorActionPreference = "Stop"

if (-not $env:NEON_DATABASE_URL) {
    Write-Error "NEON_DATABASE_URL is not set in this terminal session."
}

$toolDir = Join-Path $PSScriptRoot ".neon-inspect"
$scriptPath = Join-Path $toolDir "inspect.mjs"

if (-not (Test-Path -LiteralPath $toolDir)) {
    New-Item -ItemType Directory -Path $toolDir | Out-Null
}

if (-not (Test-Path -LiteralPath (Join-Path $toolDir "package.json"))) {
    Push-Location $toolDir
    try {
        npm init -y | Out-Null
        npm install pg --no-audit --no-fund | Out-Null
    }
    finally {
        Pop-Location
    }
}

@'
import pg from "pg";

const connectionString = process.env.NEON_DATABASE_URL;

if (!connectionString) {
  console.error("NEON_DATABASE_URL is not set in this terminal session.");
  process.exit(1);
}

const client = new pg.Client({
  connectionString,
  ssl: { rejectUnauthorized: false },
});

async function query(title, text) {
  const result = await client.query(text);
  console.log(`\n=== ${title} ===`);
  if (result.rows.length === 0) {
    console.log("(none)");
    return;
  }
  console.table(result.rows);
}

try {
  await client.connect();

  await query(
    "Connection",
    `select current_database() as database, current_user as "user", version()`,
  );

  await query(
    "Schemas",
    `
      select schema_name
      from information_schema.schemata
      where schema_name not in ('information_schema', 'pg_catalog')
        and schema_name not like 'pg_%'
      order by schema_name
    `,
  );

  await query(
    "Tables",
    `
      select table_schema as schema, table_name as table, table_type as type
      from information_schema.tables
      where table_schema not in ('information_schema', 'pg_catalog')
        and table_schema not like 'pg_%'
      order by table_schema, table_name
    `,
  );

  await query(
    "Columns first 200",
    `
      select
        table_schema as schema,
        table_name as table,
        column_name as column,
        data_type as type,
        is_nullable as nullable
      from information_schema.columns
      where table_schema not in ('information_schema', 'pg_catalog')
        and table_schema not like 'pg_%'
      order by table_schema, table_name, ordinal_position
      limit 200
    `,
  );
} finally {
  await client.end().catch(() => undefined);
}
'@ | Set-Content -LiteralPath $scriptPath -Encoding UTF8

node $scriptPath
