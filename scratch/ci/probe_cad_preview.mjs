import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { dirname, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const frontend = resolve(root, "src/frontend");
const require = createRequire(resolve(frontend, "package.json"));
const vitePackagePath = require.resolve("vite/package.json");
const vitePackage = JSON.parse(await readFile(vitePackagePath, "utf8"));
const { createServer } = await import(
  pathToFileURL(
    resolve(dirname(vitePackagePath), vitePackage.exports["."].import),
  ).href
);
const [archivePath, sourcePath] = process.argv.slice(2);
if (!archivePath || !sourcePath)
  throw new Error("Archive and source-context paths are required");
const bytes = await readFile(archivePath);
const context = JSON.parse(await readFile(sourcePath, "utf8"));
const source = context.lineage ?? context;
const expected = Object.fromEntries(
  ["project_id", "spec_id", "design_run_id", "export_id"].map((key) => {
    if (typeof source[key] !== "string" || !source[key])
      throw new Error(`Missing source context: ${key}`);
    return [key, source[key]];
  }),
);
const server = await createServer({
  root: frontend,
  logLevel: "error",
  appType: "custom",
  server: { middlewareMode: true, watch: null },
});
try {
  const { readDxfZipPreview } = await server.ssrLoadModule(
    "/src/components/DocumentPreviewModal.tsx",
  );
  const preview = await readDxfZipPreview(new Blob([bytes]), {
    export: { id: expected.export_id },
    sourceContext: {
      project_id: expected.project_id,
      design_run_id: expected.design_run_id,
    },
  });
  for (const [key, value] of Object.entries(expected)) {
    if (preview.lineage[key] !== value)
      throw new Error(`Readback lineage mismatch: ${key}`);
  }
  if (preview.sha256 !== createHash("sha256").update(bytes).digest("hex"))
    throw new Error("Outer archive SHA mismatch");
  console.log(
    JSON.stringify({
      verdict: "PASS",
      scope:
        "ACTUAL_INSTALLED_FRONTEND_READER_REAL_SAVED_BYTES_NOT_BROWSER_OR_CLOUD",
      vite_version: vitePackage.version,
      preview,
    }),
  );
} finally {
  await server.close();
}
