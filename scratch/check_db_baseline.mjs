import { execSync } from "node:child_process";
import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const scriptDir = dirname(fileURLToPath(import.meta.url));
const toolDir = join(scriptDir, ".neon-inspect");
const packageJsonPath = join(toolDir, "package.json");

if (!existsSync(packageJsonPath)) {
  mkdirSync(toolDir, { recursive: true });
  writeFileSync(packageJsonPath, '{"private":true,"type":"module"}\n');
  execSync("npm install pg --no-audit --no-fund", {
    cwd: toolDir,
    stdio: "ignore",
  });
}

const pg = await import(
  pathToFileURL(join(toolDir, "node_modules", "pg", "lib", "index.js")).href
);
const { Client } = pg.default ?? pg;

const connectionString = process.env.NEON_DATABASE_URL;

if (!connectionString) {
  console.error("NEON_DATABASE_URL is not set.");
  process.exit(1);
}

const client = new Client({
  connectionString,
  ssl: { rejectUnauthorized: false },
});

const checks = [
  {
    area: "Projects",
    tables: ["bim.projects", "bim.project_members", "bim.project_specs"],
  },
  {
    area: "Users / Auth / Sessions",
    tables: ["admin.users", "admin.auth_sessions", "neon_auth.user", "neon_auth.session"],
  },
  {
    area: "RBAC",
    tables: ["admin.roles", "admin.user_roles", "bim.project_members"],
  },
  {
    area: "Multi conversation",
    tables: ["bim.conversations", "bim.messages", "bim.message_attachments"],
  },
  {
    area: "Audit log",
    tables: ["audit.audit_events", "audit.liability_events", "admin.security_events"],
  },
  {
    area: "Type Catalog",
    tables: ["bim.catalog_entries", "bim.standard_profiles"],
  },
  {
    area: "Rules / Validation",
    tables: ["bim.validation_rules", "bim.validation_results", "bim.missing_inputs"],
  },
  {
    area: "Documents / Exports",
    tables: ["bim.exports", "bim.design_artifacts", "bim.project_files", "bim.document_chunks"],
  },
  {
    area: "Review / Approval Queue",
    tables: [],
    keywords: ["review", "approval", "queue"],
  },
  {
    area: "Price / BOQ Catalog",
    tables: ["bim.price_books", "bim.price_book_items", "bim.boq_items", "bim.quantity_traces"],
  },
  {
    area: "Rate limit",
    tables: [],
    keywords: ["rate", "limit", "usage"],
  },
  {
    area: "CORS / CSRF config",
    tables: [],
    keywords: ["cors", "csrf", "origin"],
  },
  {
    area: "WebSocket / SSE auth",
    tables: ["admin.realtime_connections"],
    keywords: ["websocket", "sse", "socket", "event_stream", "realtime"],
  },
  {
    area: "File upload limits",
    tables: ["bim.project_files"],
    keywords: ["upload", "file"],
  },
  {
    area: "Job queue / Workers",
    tables: [],
    keywords: ["job", "queue", "worker", "task"],
  },
];

async function getTables() {
  const result = await client.query(`
    select table_schema, table_name
    from information_schema.tables
    where table_schema not in ('information_schema', 'pg_catalog')
      and table_schema not like 'pg_%'
      and table_type = 'BASE TABLE'
    order by table_schema, table_name
  `);
  return result.rows.map((row) => `${row.table_schema}.${row.table_name}`);
}

async function getRowCount(qualifiedTable) {
  const [schema, table] = qualifiedTable.split(".");
  const result = await client.query(
    `select count(*)::int as count from "${schema}"."${table}"`,
  );
  return result.rows[0].count;
}

async function main() {
  await client.connect();
  const tableNames = await getTables();
  const tableSet = new Set(tableNames);

  const migration = await client.query(`
    select version_num
    from public.alembic_version
    order by version_num
  `).catch(() => ({ rows: [] }));

  console.log("\n=== Migration ===");
  console.table(migration.rows);

  console.log("\n=== Area Coverage ===");
  console.table(checks.map((check) => {
    const explicit = check.tables ?? [];
    const keywordMatches = (check.keywords ?? []).flatMap((keyword) =>
      tableNames.filter((name) => name.toLowerCase().includes(keyword)),
    );
    const matches = [...new Set([...explicit.filter((name) => tableSet.has(name)), ...keywordMatches])];
    const missing = explicit.filter((name) => !tableSet.has(name));
    return {
      area: check.area,
      status: matches.length > 0 && missing.length === 0 ? "present" : matches.length > 0 ? "partial" : "missing",
      matched_tables: matches.join(", ") || "-",
      missing_explicit_tables: missing.join(", ") || "-",
    };
  }));

  console.log("\n=== Row Counts ===");
  const counts = [];
  for (const name of tableNames) {
    counts.push({ table: name, rows: await getRowCount(name) });
  }
  console.table(counts);
}

try {
  await main();
} finally {
  await client.end().catch(() => undefined);
}
