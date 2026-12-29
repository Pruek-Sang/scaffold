import { expect, test } from "@playwright/test";
import { createHash, randomBytes, randomUUID } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { issuedExport } from "./issued-export";

interface PanelExport {
  id: string;
  metadata: {
    connected_load_va: number;
    demand_load_va: number;
    panel_presentation: { pages: Array<{ kind: string; sheet_name: string; cells: Array<{ field: string; circuit_id: string }> }> };
    house_manifest: { project_id: string; spec_id: string; design_run_id: string;
      documents: Array<{ doc_code: string; export_id: string; file_hash_sha256: string }> };
  };
}

for (const phaseCount of [1, 3]) {
test(`R16 E602 actual Documents UI exposes every main worksheet circuit and totals ${phaseCount}P`, async ({ page, request }, testInfo) => {
  const apiBase = process.env.LIVE_API_URL!.replace(/\/$/, "");
  const marker = `report-ui-${randomUUID()}`;
  const email = `${marker}@scaffold-ci.example.com`;
  const password = `${randomBytes(24).toString("base64url")}!a9`;
  const registered = await request.post(`${apiBase}/api/v1/auth/register`, {
    data: { email, password, display_name: marker },
  });
  expect(registered.status()).toBe(201);
  const user = await registered.json() as { id: string; email: string };
  expect(user.email).toBe(email);
  let projectId = "";
  let accessToken = "";
  const evidence: Record<string, unknown> = {
    scope: "REAL_LOCAL_DOCUMENT_UI_WITH_REAL_API_DESIGN_VARIATION_NOT_CLOUD_OR_NATIVE", phase_count: phaseCount,
  };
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
    const loginPromise = page.waitForResponse(response => new URL(response.url()).pathname === "/api/v1/auth/login"
      && response.request().method() === "POST");
    await page.locator('button[type="submit"]').click();
    const login = await loginPromise;
    expect(login.status()).toBe(200);
    accessToken = ((await login.json()) as { access_token: string }).access_token;
    await expect(page.getByTestId("dashboard-create-project-button")).toBeVisible();
    await page.getByTestId("dashboard-create-project-button").click();
    await page.getByTestId("project-name-input").fill(marker);
    await page.getByTestId("project-code-input").fill(`R16-${randomUUID()}`);
    const projectPromise = page.waitForResponse(response => new URL(response.url()).pathname === "/api/v1/projects"
      && response.request().method() === "POST");
    await page.getByTestId("create-project-submit").click();
    const projectResponse = await projectPromise;
    expect(projectResponse.status()).toBe(201);
    projectId = ((await projectResponse.json()) as { id: string }).id;
    await saveOwned();
    await expect(page).toHaveURL(new RegExp(`/projects/${projectId}/brief$`));
    await page.getByTestId("brief-input").fill(
      "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
      + "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
      + "architecture electrical sanitary structural BOQ gable roof solar-ready",
    );
    const briefPromise = page.waitForResponse(response => new URL(response.url()).pathname
      === `/api/v1/brief/projects/${projectId}/turns` && response.request().method() === "POST");
    await page.getByTestId("brief-send-button").click();
    const briefHttp = await briefPromise;
    expect(briefHttp.status()).toBe(201);
    const spec = await briefHttp.json() as { project_id: string; spec_id: string; spec_generated: boolean };
    expect(spec.project_id).toBe(projectId);
    expect(spec.spec_generated).toBe(true);
    const headers = { Authorization: `Bearer ${accessToken}` };
    const revisedHttp = await request.post(`${apiBase}/api/v1/projects/${projectId}/specs/${spec.spec_id}/revise`, {
      headers, data: { edits: { "electrical.phases": phaseCount, "electrical.voltage": 230, "electrical.voltage_ll": 400 } },
    });
    expect(revisedHttp.status()).toBe(200);
    const revised = await revisedHttp.json() as { id: string; project_id: string; is_latest: boolean };
    expect(revised.project_id).toBe(projectId);
    expect(revised.is_latest).toBe(true);
    const runHttp = await request.post(`${apiBase}/api/v1/projects/${projectId}/design-runs`, {
      headers, data: { spec_id: revised.id },
    });
    expect(runHttp.status()).toBe(201);
    const run = await runHttp.json() as { id: string; project_id: string; status: string };
    expect(run.project_id).toBe(projectId);
    expect(run.status).toBe("completed");
    const calculationHttp = await request.get(`${apiBase}/api/v1/design-runs/${run.id}/calc-results`, { headers });
    expect(calculationHttp.status()).toBe(200);
    const calculations = await calculationHttp.json() as Array<{ discipline: string; output_data: {
      circuits: Array<{ circuit_id: string }>; total_connected_va: number; total_demand_va: number } }>;
    const electrical = calculations.find(row => row.discipline === "electrical")!.output_data;
    const expectedIds = electrical.circuits.map(row => row.circuit_id);
    expect(expectedIds.length).toBeGreaterThan(0);
    await page.goto(`/projects/${projectId}/documents`, { waitUntil: "networkidle" });
    const card = page.getByTestId("document-card").filter({ hasText: "LOAD-SCHEDULE" });
    await expect(card).toHaveCount(1);
    const exportPromise = page.waitForResponse(response => new URL(response.url()).pathname
      === `/api/v1/design-runs/${run.id}/exports/LOAD-SCHEDULE` && response.request().method() === "POST");
    await card.getByRole("button", { name: "Generate", exact: true }).click();
    const exportHttp = await exportPromise;
    const exported = await issuedExport(page, exportHttp, "LOAD-SCHEDULE") as PanelExport;
    const manifest = exported.metadata.house_manifest;
    expect([manifest.project_id, manifest.spec_id, manifest.design_run_id]).toEqual([projectId, revised.id, run.id]);
    const bound = manifest.documents.filter(row => row.doc_code === "LOAD-SCHEDULE");
    expect(bound).toHaveLength(1);
    expect(bound[0]!.export_id).toBe(exported.id);
    expect(exported.metadata.connected_load_va).toBeCloseTo(electrical.total_connected_va, 2);
    expect(exported.metadata.demand_load_va).toBeCloseTo(electrical.total_demand_va, 2);
    Object.assign(evidence, { project_id: projectId, spec_id: revised.id, design_run_id: run.id,
      export_id: exported.id, expected_ids: expectedIds, connected_va: exported.metadata.connected_load_va,
      demand_va: exported.metadata.demand_load_va, manifest_sha256: bound[0]!.file_hash_sha256 });
    await card.getByRole("button", { name: "Preview", exact: true }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toHaveAttribute("data-preview-export-id", exported.id);
    await expect(dialog).toHaveAttribute("data-preview-object-url", /^blob:/);
    const url = await dialog.getAttribute("data-preview-object-url");
    const blobBytes = Buffer.from(await page.evaluate(async objectUrl => {
      const response = await fetch(objectUrl!);
      if (!response.ok) throw new Error(`Preview Blob ${response.status}`);
      return Array.from(new Uint8Array(await response.arrayBuffer()));
    }, url));
    expect(createHash("sha256").update(blobBytes).digest("hex")).toBe(bound[0]!.file_hash_sha256);
    const downloadPromise = page.waitForEvent("download");
    await dialog.getByRole("button", { name: /^Download / }).click();
    const download = await downloadPromise;
    const file = testInfo.outputPath("LOAD-SCHEDULE-browser.xlsx");
    await download.saveAs(file);
    expect(await download.failure()).toBeNull();
    expect(download.suggestedFilename()).toBe("LOAD-SCHEDULE.xlsx");
    expect((await readFile(file)).equals(blobBytes)).toBe(true);
    Object.assign(evidence, { browser_download_sha256: createHash("sha256").update(await readFile(file)).digest("hex") });
    const table = dialog.getByRole("table");
    await expect(table).toBeVisible();
    const mainPages = exported.metadata.panel_presentation.pages.filter(row => row.kind === "main");
    expect(mainPages.length).toBeGreaterThan(0);
    const selector = dialog.getByRole("combobox", { name: /worksheet/i });
    const errors: Array<Record<string, unknown>> = [];
    const observed: Array<{ sheet_name: string; text: string }> = [];
    if (mainPages.length > 1 && await selector.count() !== 1) {
      errors.push({ issue: "R16-E602-2", reason: "Continuation worksheets are not accessible", sheets: mainPages.map(row => row.sheet_name) });
    }
    for (const sheet of mainPages) {
      if (sheet !== mainPages[0] && await selector.count() !== 1) continue;
      if (await selector.count() === 1) {
        await selector.selectOption({ label: sheet.sheet_name });
        const firstId = sheet.cells.find(cell => cell.field === "main_circuit_id")?.circuit_id;
        if (firstId) await expect(table).toContainText(firstId);
      }
      observed.push({ sheet_name: sheet.sheet_name, text: await table.innerText() });
    }
    const text = observed.map(row => row.text).join("\n");
    const missing = expectedIds.filter(id => !text.includes(id));
    if (missing.length) errors.push({ issue: "R16-E602-1/R16-X-1", reason: "Calculated circuits absent from accessible visible preview", missing });
    const normalized = text.replace(/,/g, "");
    for (const [name, value] of [["connected", exported.metadata.connected_load_va], ["demand", exported.metadata.demand_load_va]] as const) {
      if (!normalized.includes(value.toFixed(2))) errors.push({ issue: "R16-X-1", reason: "Actual source total absent from accessible visible preview", field: name, expected: value });
    }
    Object.assign(evidence, { browser_download_sha256: createHash("sha256").update(await readFile(file)).digest("hex"),
      observed_main_worksheets: observed, visibility_errors: errors });
    await page.screenshot({ path: testInfo.outputPath("actual-panel-preview.png"), fullPage: true });
    expect(errors, "R16-E602/R16-X-1: actual workbook content is not accessible in Documents preview").toEqual([]);
  } finally {
    if (await page.getByRole("dialog").count() === 1) {
      evidence.actual_dialog_text = await page.getByRole("dialog").innerText();
    }
    await writeFile(testInfo.outputPath("actual-panel-ui-readback.json"), JSON.stringify(evidence, null, 2));
    if (projectId && accessToken) {
      const headers = { Authorization: `Bearer ${accessToken}` };
      const archived = await request.delete(`${apiBase}/api/v1/projects/${projectId}`, { headers });
      expect(archived.status()).toBe(204);
      expect((await request.get(`${apiBase}/api/v1/projects/${projectId}`, { headers })).status()).toBe(404);
    }
    await saveOwned();
  }
});
}
