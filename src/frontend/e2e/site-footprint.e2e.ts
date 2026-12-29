import { expect, test } from "@playwright/test";
import { createHash, randomBytes, randomUUID } from "node:crypto";
import { spawnSync } from "node:child_process";
import { readFile, writeFile } from "node:fs/promises";
import { issuedExport } from "./issued-export";
import { resolve } from "node:path";

interface RunResponse {
  id: string;
  project_id: string;
  status: string;
  input_snapshot: { land_area_sqw: { value: number }; architecture_geometry: {
    project_id: string; spec_id: string; design_run_id: string;
  } };
}

interface ExportResponse {
  id: string;
  metadata: { house_manifest: { project_id: string; spec_id: string; design_run_id: string;
    documents: Array<{ doc_code: string; export_id: string; file_hash_sha256: string }> } };
}

test("X3 actual user generation, preview, download and source-region topology", async ({ page, request }, testInfo) => {
  const api = process.env.LIVE_API_URL!.replace(/\/$/, "");
  const marker = `report-ui-${randomUUID()}`;
  const email = `${marker}@scaffold-ci.example.com`;
  const password = `${randomBytes(24).toString("base64url")}!a9`;
  const registration = await request.post(`${api}/api/v1/auth/register`, {
    data: { email, password, display_name: marker },
  });
  expect(registration.status()).toBe(201);
  const user = await registration.json() as { id: string; email: string };
  expect(user.email).toBe(email);
  let projectId = "";
  let accessToken = "";
  const saveOwned = async (): Promise<void> => {
    await writeFile(testInfo.outputPath("owned-resources.json"), JSON.stringify({
      scope: "LOCAL_REAL_REPORT_BROWSER", user_id: user.id, email, project_ids: projectId ? [projectId] : [],
    }, null, 2));
  };
  await saveOwned();
  try {
    await page.goto("/login", { waitUntil: "networkidle" });
    await page.locator('input[type="email"]').fill(email);
    await page.locator('input[type="password"]').fill(password);
    const loginWait = page.waitForResponse(response => new URL(response.url()).pathname === "/api/v1/auth/login"
      && response.request().method() === "POST");
    await page.locator('button[type="submit"]').click();
    const login = await loginWait;
    expect(login.status()).toBe(200);
    accessToken = ((await login.json()) as { access_token: string }).access_token;
    await expect(page.getByTestId("dashboard-create-project-button")).toBeVisible();
    await page.getByTestId("dashboard-create-project-button").click();
    await page.getByTestId("project-name-input").fill(marker);
    await page.getByTestId("project-code-input").fill(`X3-${randomUUID()}`);
    const createdWait = page.waitForResponse(response => new URL(response.url()).pathname === "/api/v1/projects"
      && response.request().method() === "POST");
    await page.getByTestId("create-project-submit").click();
    const created = await createdWait;
    expect(created.status()).toBe(201);
    projectId = ((await created.json()) as { id: string }).id;
    await saveOwned();
    await expect(page).toHaveURL(new RegExp(`/projects/${projectId}/brief$`));
    await page.getByTestId("brief-input").fill("two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
      + "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
      + "architecture electrical sanitary structural BOQ gable roof solar-ready");
    const briefWait = page.waitForResponse(response => new URL(response.url()).pathname
      === `/api/v1/brief/projects/${projectId}/turns` && response.request().method() === "POST");
    await page.getByTestId("brief-send-button").click();
    const briefHttp = await briefWait;
    expect(briefHttp.status()).toBe(201);
    const brief = await briefHttp.json() as { project_id: string; spec_id: string; spec_generated: boolean };
    expect([brief.project_id, brief.spec_generated]).toEqual([projectId, true]);
    const runWait = page.waitForResponse(response => new URL(response.url()).pathname
      === `/api/v1/projects/${projectId}/design-runs` && response.request().method() === "POST");
    await expect(page.getByTestId("brief-run-design-model-button")).toBeEnabled();
    await page.getByTestId("brief-run-design-model-button").click();
    const runHttp = await runWait;
    expect(runHttp.status()).toBe(201);
    const run = await runHttp.json() as RunResponse;
    expect([run.project_id, run.status, run.input_snapshot.land_area_sqw.value]).toEqual([projectId, "completed", 50]);
    expect([run.input_snapshot.architecture_geometry.project_id, run.input_snapshot.architecture_geometry.spec_id,
      run.input_snapshot.architecture_geometry.design_run_id]).toEqual([projectId, brief.spec_id, run.id]);
    await writeFile(testInfo.outputPath("actual-run.json"), JSON.stringify(run, null, 2));
    await page.goto(`/projects/${projectId}/documents`, { waitUntil: "networkidle" });
    await page.screenshot({ path: testInfo.outputPath("actual-documents.png"), fullPage: true });
    const card = page.getByTestId("document-card").filter({ hasText: "Site Plan PDF" });
    await expect(card, "X3_USER_PATH_MISSING: existing backend PDF must have ordinary document controls").toHaveCount(1);
    const exportWait = page.waitForResponse(response => new URL(response.url()).pathname
      === `/api/v1/design-runs/${run.id}/exports/X3` && response.request().method() === "POST");
    await card.getByRole("button", { name: "Generate", exact: true }).click();
    const exportHttp = await exportWait;
    const exported = await issuedExport(page, exportHttp, "X3") as ExportResponse;
    const manifest = exported.metadata.house_manifest;
    expect([manifest.project_id, manifest.spec_id, manifest.design_run_id]).toEqual([projectId, brief.spec_id, run.id]);
    const entry = manifest.documents.filter(document => document.doc_code === "X3");
    expect(entry).toHaveLength(1);
    expect(entry[0]!.export_id).toBe(exported.id);
    await writeFile(testInfo.outputPath("actual-export.json"), JSON.stringify(exported, null, 2));
    await card.getByRole("button", { name: "Preview", exact: true }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toHaveAttribute("data-preview-export-id", exported.id);
    await expect(dialog).toHaveAttribute("data-preview-object-url", /^blob:/);
    const canvas = dialog.getByTestId("pdf-preview-canvas");
    await expect(canvas).toHaveAttribute("data-rendered", "true");
    expect(Number(await canvas.getAttribute("data-pixel-coverage"))).toBeGreaterThan(.001);
    const blobUrl = await dialog.getAttribute("data-preview-object-url");
    const preview = Buffer.from(await page.evaluate(async url => {
      const response = await fetch(url!);
      if (!response.ok) throw new Error(`Actual preview Blob HTTP${response.status}`);
      return Array.from(new Uint8Array(await response.arrayBuffer()));
    }, blobUrl));
    const downloadWait = page.waitForEvent("download");
    await dialog.getByRole("button", { name: /^Download / }).click();
    const download = await downloadWait;
    const pdfPath = testInfo.outputPath("actual-X3.pdf");
    await download.saveAs(pdfPath);
    expect(await download.failure()).toBeNull();
    expect(download.suggestedFilename()).toBe("X3.pdf");
    const bytes = await readFile(pdfPath);
    expect(bytes.equals(preview)).toBe(true);
    expect(createHash("sha256").update(bytes).digest("hex")).toBe(entry[0]!.file_hash_sha256);
    await page.screenshot({ path: testInfo.outputPath("actual-X3-preview.png"), fullPage: true });
    const root = resolve(process.cwd(), "../..");
    const checked = spawnSync(process.env.REPORT_FOOTPRINT_PYTHON!, ["-X", "utf8",
      resolve(root, "scratch/verify_phase28i_ui_footprint.py"), "--run-file", testInfo.outputPath("actual-run.json"),
      "--pdf-file", pdfPath, "--output", testInfo.outputPath("actual-coverage.json")],
    { cwd: root, encoding: "utf8", timeout: 30_000, maxBuffer: 2*1024*1024 });
    await writeFile(testInfo.outputPath("geometry-check.log"), checked.stdout+checked.stderr);
    expect(checked.status, `X3_FOOTPRINT_ACTUAL_BROWSER_DOWNLOAD\n${checked.stdout}\n${checked.stderr}`).toBe(0);
  } finally {
    if (projectId && accessToken) {
      const headers = { Authorization: `Bearer ${accessToken}` };
      expect((await request.delete(`${api}/api/v1/projects/${projectId}`, { headers })).status()).toBe(204);
      expect((await request.get(`${api}/api/v1/projects/${projectId}`, { headers })).status()).toBe(404);
    }
    await saveOwned();
  }
});
