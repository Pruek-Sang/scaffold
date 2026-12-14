import { expect, test } from "@playwright/test";
import { createHash, randomBytes, randomUUID } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";

interface RuntimeValue { value: number; provenance: { source: string; is_assumption: boolean } }
interface Circuit { circuit_id: string; type: string; wire_mm2: number; minimum_wire_size_mm2: number; room_ids: string[] }
interface RunResponse {
  id: string;
  project_id: string;
  status: string;
  input_snapshot: {
    land_area_sqw: RuntimeValue;
    architecture_geometry: {
      project_id: string; spec_id: string; design_run_id: string;
      rooms: Array<{ id: string; name: string; room_type: string }>;
    };
  };
}

test("Phase28I report: actual UI design preserves lot area and engineering source", async ({ page, request }, testInfo) => {
  const apiBase = process.env.LIVE_API_URL!.replace(/\/$/, "");
  const marker = `report-ui-${randomUUID()}`;
  const email = `${marker}@scaffold-ci.example.com`;
  const password = `${randomBytes(24).toString("base64url")}!a9`;
  const registered = await request.post(`${apiBase}/api/v1/auth/register`, {
    data: { email, password, display_name: marker },
  });
  expect(registered.status(), "Actual throwaway account registration must succeed").toBe(201);
  const user = await registered.json() as { id: string; email: string };
  expect(user.email).toBe(email);
  expect(user.id).toMatch(/^[0-9a-f-]{36}$/);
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
    const loginResponse = page.waitForResponse(response => new URL(response.url()).pathname === "/api/v1/auth/login"
      && response.request().method() === "POST");
    await page.locator('button[type="submit"]').click();
    const login = await loginResponse;
    expect(login.status()).toBe(200);
    accessToken = ((await login.json()) as { access_token: string }).access_token;
    expect(accessToken.length).toBeGreaterThan(100);
    await expect(page.getByTestId("dashboard-create-project-button")).toBeVisible();
    await page.getByTestId("dashboard-create-project-button").click();
    await page.getByTestId("project-name-input").fill(marker);
    await page.getByTestId("project-code-input").fill(`R16-${randomUUID()}`);
    const createdResponse = page.waitForResponse(response => new URL(response.url()).pathname === "/api/v1/projects"
      && response.request().method() === "POST");
    await page.getByTestId("create-project-submit").click();
    const created = await createdResponse;
    expect(created.status()).toBe(201);
    projectId = ((await created.json()) as { id: string }).id;
    await saveOwned();
    await expect(page).toHaveURL(new RegExp(`/projects/${projectId}/brief$`));
    const prompt = "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
      + "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
      + "architecture electrical sanitary structural BOQ gable roof solar-ready";
    await page.getByTestId("brief-input").fill(prompt);
    const briefResponse = page.waitForResponse(
      response => new URL(response.url()).pathname
        === `/api/v1/brief/projects/${projectId}/turns` && response.request().method() === "POST",
      { timeout: 60_000 },
    );
    await page.getByTestId("brief-send-button").click();
    const brief = await briefResponse;
    expect(brief.status()).toBe(201);
    const briefBody = await brief.json() as { project_id: string; spec_generated: boolean; spec_id: string };
    expect(briefBody.project_id).toBe(projectId);
    expect(briefBody.spec_generated).toBe(true);
    await expect(page.getByTestId("brief-run-design-model-button")).toBeEnabled();
    const runResponse = page.waitForResponse(
      response => new URL(response.url()).pathname
        === `/api/v1/projects/${projectId}/design-runs` && response.request().method() === "POST",
      { timeout: 90_000 },
    );
    const canvasResponse = page.waitForResponse(
      response => new URL(response.url()).pathname
        === `/api/v1/projects/${projectId}/canvas-data` && response.request().method() === "GET",
      { timeout: 120_000 },
    );
    await page.getByTestId("brief-run-design-model-button").click();
    const runHttp = await runResponse;
    expect(runHttp.status()).toBe(201);
    const run = await runHttp.json() as RunResponse;
    expect(run.status).toBe("completed");
    expect(run.project_id).toBe(projectId);
    expect(run.input_snapshot.architecture_geometry.spec_id).toBe(briefBody.spec_id);
    expect(run.input_snapshot.architecture_geometry.design_run_id).toBe(run.id);
    const canvasHttp = await canvasResponse;
    expect(canvasHttp.status()).toBe(200);
    const canvas = await canvasHttp.json() as { run_id: string; floors: Array<{ rooms: Array<{ room_id: string }> }> };
    expect(canvas.run_id).toBe(run.id);
    expect(canvas.floors).toHaveLength(2);
    expect(canvas.floors.flatMap(floor => floor.rooms.map(room => room.room_id)).sort()).toEqual(
      run.input_snapshot.architecture_geometry.rooms.map(room => room.id).sort());
    await expect(page.getByTestId("canvas-workbench")).toBeVisible();
    expect(await page.locator("canvas").count(), "Real Konva Canvas must render, not the E2E shim").toBeGreaterThan(0);
    await page.screenshot({ path: testInfo.outputPath("actual-canvas.png"), fullPage: true });
    const calcHttp = await request.get(`${apiBase}/api/v1/design-runs/${run.id}/calc-results`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    });
    expect(calcHttp.status()).toBe(200);
    const calculations = await calcHttp.json() as Array<{ discipline: string; output_data: { circuits?: Circuit[] } }>;
    const electrical = calculations.find(row => row.discipline === "electrical");
    expect(electrical?.output_data.circuits?.length).toBeGreaterThan(0);
    const circuits = electrical!.output_data.circuits!;
    const rendered = await page.evaluate((roomNames) => {
      const konva = (window as unknown as { Konva: typeof import("konva").default }).Konva;
      const labels = konva.stages.flatMap(stage => stage.find("Text").flatMap(node => {
        const name: unknown = node.getAttr("text");
        if (typeof name !== "string" || !roomNames.includes(name)) return [];
        const area = node.getParent()?.getChildren().find(sibling => {
          const text: unknown = sibling.getAttr("text");
          return sibling.getClassName() === "Text" && typeof text === "string" && /^\d+\.\d m\u00b2$/.test(text);
        });
        const nameBox = node.getClientRect();
        const areaBox = area?.getClientRect() ?? null;
        const overlap = areaBox ? Math.max(0, Math.min(nameBox.x + nameBox.width, areaBox.x + areaBox.width)
          - Math.max(nameBox.x, areaBox.x)) * Math.max(0, Math.min(nameBox.y + nameBox.height, areaBox.y + areaBox.height)
          - Math.max(nameBox.y, areaBox.y)) : null;
        return [{ name, nameBox, areaBox, overlap_px2: overlap }];
      }));
      const ink = Array.from(document.querySelectorAll("canvas")).map(canvasElement => {
        const context = canvasElement.getContext("2d");
        const visible = canvasElement.getBoundingClientRect();
        if (!context || visible.width === 0 || visible.height === 0) return 0;
        const pixels = context.getImageData(0, 0, canvasElement.width, canvasElement.height).data;
        let count = 0;
        for (let index = 0; index < pixels.length; index += 16) {
          if (pixels[index + 3]! > 128 && pixels[index]! < 180 && pixels[index + 1]! < 180 && pixels[index + 2]! < 180) count++;
        }
        return count;
      });
      return { labels, dark_ink_samples: ink };
    }, run.input_snapshot.architecture_geometry.rooms.map(room => room.name));
    expect(rendered.labels).toHaveLength(canvas.floors[0]!.rooms.length);
    expect(Math.max(...rendered.dark_ink_samples), "Actual Canvas must contain painted model ink").toBeGreaterThan(100);
    await writeFile(testInfo.outputPath("actual-canvas-metrics.json"), JSON.stringify(rendered, null, 2));
    await writeFile(testInfo.outputPath("actual-source-readback.json"), JSON.stringify({
      scope: "REAL_BROWSER_UI_RUN_NOT_CLOUD", project_id: projectId, spec_id: briefBody.spec_id,
      design_run_id: run.id, run, canvas, circuits,
    }, null, 2));
    expect.soft(run.input_snapshot.land_area_sqw.value, "R16-A101-1/R16-X-1: UI-run explicit50sqwah became runtime default").toBe(50);
    expect.soft(run.input_snapshot.land_area_sqw.provenance.source, "Explicit lot input provenance must survive UI design").toBe("user");
    expect.soft(circuits.filter(row => row.wire_mm2 < row.minimum_wire_size_mm2),
      "R16-E601-1/E602-1: actual UI design contains wires below its own profile minimum").toEqual([]);
    const roomTypes = new Map(run.input_snapshot.architecture_geometry.rooms.map(room => [room.id, room.room_type]));
    const implicitAc = circuits.filter(row => row.type === "air_conditioner"
      && row.room_ids.some(id => ["parking", "utility", "utility_room", "hallway"].includes(roomTypes.get(id) ?? "")));
    expect.soft(implicitAc, "R16-E201-1/E202-1: actual UI created unselected unconditioned-room AC").toEqual([]);
    expect.soft(rendered.labels.filter(label => label.areaBox === null || (label.overlap_px2 ?? 0) > 0.25),
      "R16-X-1: actual Canvas room-name/area bounds overlap or lose their area label").toEqual([]);
    await page.goto(`/projects/${projectId}/documents`, { waitUntil: "networkidle" });
    const pumpCard = page.getByTestId("document-card").filter({ hasText: "PUMP-CALC" });
    await expect(pumpCard).toHaveCount(1);
    const exportResponse = page.waitForResponse(response => new URL(response.url()).pathname
      === `/api/v1/design-runs/${run.id}/exports/PUMP-CALC` && response.request().method() === "POST");
    await pumpCard.getByRole("button", { name: "Generate", exact: true }).click();
    const exportedHttp = await exportResponse;
    expect(exportedHttp.status()).toBe(200);
    const exported = await exportedHttp.json() as { id: string; metadata: {
      house_manifest: { project_id: string; spec_id: string; design_run_id: string;
        documents: Array<{ doc_code: string; export_id: string; file_hash_sha256: string }> };
      engineer_review_required: boolean;
    } };
    expect(exported.metadata.house_manifest.project_id).toBe(projectId);
    expect(exported.metadata.house_manifest.spec_id).toBe(briefBody.spec_id);
    expect(exported.metadata.house_manifest.design_run_id).toBe(run.id);
    expect(exported.metadata.engineer_review_required).toBe(true);
    const previewResponse = page.waitForResponse(response => new URL(response.url()).pathname
      === `/api/v1/exports/${exported.id}/download` && response.request().method() === "GET");
    await pumpCard.getByRole("button", { name: "Preview", exact: true }).click();
    const previewHttp = await previewResponse;
    expect(previewHttp.status()).toBe(200);
    const dialog = page.getByRole("dialog");
    await expect(dialog).toHaveAttribute("data-preview-export-id", exported.id);
    await expect(dialog).toHaveAttribute("data-preview-object-url", /^blob:/);
    const previewBlobUrl = await dialog.getAttribute("data-preview-object-url");
    const actualPreviewValues = await page.evaluate(async url => {
      const response = await fetch(url!);
      if (!response.ok) throw new Error(`Actual Preview Blob returned${response.status}`);
      return Array.from(new Uint8Array(await response.arrayBuffer()));
    }, previewBlobUrl);
    const previewBytes = Buffer.from(actualPreviewValues);
    expect(previewBytes.subarray(0, 5).toString("ascii")).toBe("%PDF-");
    await expect(dialog).toHaveAttribute("data-preview-byte-size", String(previewBytes.length));
    const pdfCanvas = dialog.getByTestId("pdf-preview-canvas");
    await expect(pdfCanvas).toHaveAttribute("data-rendered", "true");
    await expect(dialog.getByTestId("pdf-preview-page-count")).toHaveText("Page 1 / 2");
    expect(Number(await pdfCanvas.getAttribute("data-pixel-coverage"))).toBeGreaterThan(0.001);
    const firstPdfFrame = await pdfCanvas.evaluate(canvasElement => (canvasElement as HTMLCanvasElement).toDataURL());
    await page.screenshot({ path: testInfo.outputPath("actual-pump-preview-1.png"), fullPage: true });
    await dialog.getByRole("button", { name: "Next PDF page", exact: true }).click();
    await expect(dialog.getByTestId("pdf-preview-page-count")).toHaveText("Page 2 / 2");
    await expect(pdfCanvas).toHaveAttribute("data-rendered", "true");
    await expect.poll(async () => pdfCanvas.evaluate((canvasElement, firstFrame) => ({
      rendered: canvasElement.getAttribute("data-rendered"),
      differentFrame: (canvasElement as HTMLCanvasElement).toDataURL() !== firstFrame,
    }), firstPdfFrame), { message: "PDF page2 must paint a new non-stale frame" }).toEqual({
      rendered: "true", differentFrame: true,
    });
    expect(Number(await pdfCanvas.getAttribute("data-pixel-coverage"))).toBeGreaterThan(0.001);
    const secondPdfFrame = await pdfCanvas.evaluate(canvasElement => (canvasElement as HTMLCanvasElement).toDataURL());
    await page.screenshot({ path: testInfo.outputPath("actual-pump-preview-2.png"), fullPage: true });
    const downloadPromise = page.waitForEvent("download");
    await dialog.getByRole("button", { name: /^Download / }).click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toMatch(/\.pdf$/i);
    const downloadedPath = testInfo.outputPath("PUMP-CALC-browser.pdf");
    await download.saveAs(downloadedPath);
    const downloadedBytes = await readFile(downloadedPath);
    expect(downloadedBytes.equals(previewBytes), "Browser Download must preserve the exact Preview bytes").toBe(true);
    const digest = createHash("sha256").update(downloadedBytes).digest("hex");
    const bound = exported.metadata.house_manifest.documents.filter(row => row.doc_code === "PUMP-CALC");
    expect(bound).toHaveLength(1);
    expect(bound[0]!.export_id).toBe(exported.id);
    expect(bound[0]!.file_hash_sha256).toBe(digest);
    await writeFile(testInfo.outputPath("actual-pump-ui-readback.json"), JSON.stringify({
      project_id: projectId, spec_id: briefBody.spec_id, design_run_id: run.id,
      export_id: exported.id, sha256: digest, exported,
      preview_download_identical: true, pdf_pages_rendered: 2, browser_filename: download.suggestedFilename(),
      page1_frame_sha256: createHash("sha256").update(firstPdfFrame).digest("hex"),
      page2_frame_sha256: createHash("sha256").update(secondPdfFrame).digest("hex"),
    }, null, 2));
    await dialog.getByRole("button", { name: "Close", exact: true }).click();
    const electricalExports: Array<{ doc_code: string; export_id: string; filename: string; sha256: string }> = [];
    for (const code of ["SLD", "FLR-PLAN-DXF"]) {
      const card = page.getByTestId("document-card").filter({ hasText: code });
      await expect(card).toHaveCount(1);
      const generatedResponse = page.waitForResponse(response => new URL(response.url()).pathname
        === `/api/v1/design-runs/${run.id}/exports/${code}` && response.request().method() === "POST",
      { timeout: 180_000 });
      await card.getByRole("button", { name: "Generate", exact: true }).click();
      const generatedHttp = await generatedResponse;
      expect(generatedHttp.status()).toBe(200);
      const generated = await generatedHttp.json() as typeof exported;
      expect(generated.metadata.house_manifest.project_id).toBe(projectId);
      expect(generated.metadata.house_manifest.spec_id).toBe(briefBody.spec_id);
      expect(generated.metadata.house_manifest.design_run_id).toBe(run.id);
      await card.getByRole("button", { name: "Preview", exact: true }).click();
      await expect(dialog).toHaveAttribute("data-preview-export-id", generated.id);
      await expect(dialog).toHaveAttribute("data-preview-object-url", /^blob:/);
      let preview: Buffer | undefined;
      if (code === "SLD") {
        await expect(dialog.getByTestId("pdf-preview-canvas")).toHaveAttribute("data-rendered", "true");
        expect(Number(await dialog.getByTestId("pdf-preview-canvas").getAttribute("data-pixel-coverage"))).toBeGreaterThan(0.001);
        const url = await dialog.getAttribute("data-preview-object-url");
        const bytes = await page.evaluate(async blobUrl => {
          const actual = await fetch(blobUrl!);
          if (!actual.ok) throw new Error(`Actual SLD Preview returned ${actual.status}`);
          return Array.from(new Uint8Array(await actual.arrayBuffer()));
        }, url);
        preview = Buffer.from(bytes);
      } else {
        await expect(dialog.getByText("E-ELECTRICAL.dxf", { exact: false }).first()).toBeVisible();
      }
      const actualDownload = page.waitForEvent("download");
      await dialog.getByRole("button", { name: /^Download / }).click();
      const file = await actualDownload;
      const filename = code === "SLD" ? "SLD-browser.pdf" : "CAD-browser.zip";
      await file.saveAs(testInfo.outputPath(filename));
      const content = await readFile(testInfo.outputPath(filename));
      expect(content.subarray(0, code === "SLD" ? 5 : 2).toString("ascii")).toBe(code === "SLD" ? "%PDF-" : "PK");
      if (preview) expect(content.equals(preview), "SLD Preview and browser Download must use identical bytes").toBe(true);
      const sha256 = createHash("sha256").update(content).digest("hex");
      const manifestRows = generated.metadata.house_manifest.documents.filter(row => row.doc_code === code);
      expect(manifestRows).toHaveLength(1);
      expect(manifestRows[0]!.export_id).toBe(generated.id);
      expect(manifestRows[0]!.file_hash_sha256).toBe(sha256);
      electricalExports.push({ doc_code: code, export_id: generated.id, filename, sha256 });
      await dialog.getByRole("button", { name: "Close", exact: true }).click();
    }
    await writeFile(testInfo.outputPath("actual-sld-cad-ui-readback.json"), JSON.stringify({
      project_id: projectId, spec_id: briefBody.spec_id, design_run_id: run.id,
      electrical: electrical!.output_data, exports: electricalExports,
      scope: "ACTUAL_UI_GENERATE_PREVIEW_DOWNLOAD_REQUIRES_SEPARATE_FILE_CONTENT_GATE",
    }, null, 2));
  } finally {
    if (projectId && accessToken) {
      const headers = { Authorization: `Bearer ${accessToken}` };
      const archived = await request.delete(`${apiBase}/api/v1/projects/${projectId}`, { headers, timeout: 60_000 });
      expect(archived.status(), "Cleanup must archive only the project created by this test").toBe(204);
      const readback = await request.get(`${apiBase}/api/v1/projects/${projectId}`, { headers, timeout: 60_000 });
      expect(readback.status(), "Archived test project must disappear from product access").toBe(404);
    }
    // Exact-owned local SQL purge/account cleanup is independently verified by
    // the runner; this archive step is not claimed as a Cloud hard-purge API.
    await saveOwned();
  }
});
