import { expect, test } from "@playwright/test";
import { createHash, randomBytes, randomUUID } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
import { DOCUMENTS } from "../src/components/documentsCatalog";

interface ExportResponse {
  id: string;
  metadata: {
    house_manifest: {
      project_id: string;
      spec_id: string;
      design_run_id: string;
      documents: Array<{ doc_code: string; export_id: string; file_hash_sha256: string }>;
    };
  };
}

const pdfDefinitions = DOCUMENTS.filter(document => document.format === "PDF");

for (const definition of pdfDefinitions) {
  test(`R17 real UI PDF lifecycle: ${definition.code}`, async ({ page, request }, testInfo) => {
    const apiBase = process.env.LIVE_API_URL!.replace(/\/$/, "");
    const marker = `report-ui-${randomUUID()}`;
    const email = `${marker}@scaffold-ci.example.com`;
    const password = `${randomBytes(24).toString("base64url")}!a9`;
    const registered = await request.post(`${apiBase}/api/v1/auth/register`, {
      data: { email, password, display_name: marker },
    });
    expect(registered.status(), "Owned local account registration").toBe(201);
    const user = await registered.json() as { id: string; email: string };
    expect(user.email).toBe(email);
    let projectId = "";
    let accessToken = "";
    const errors: Array<{ stage: string; error: string }> = [];
    const evidence: Record<string, unknown> = {
      scope: "REAL_LOCAL_PDF_UI_NOT_ORIGINAL_INCIDENT_OR_CLOUD",
      document_code: definition.code,
    };
    const runtimeErrors: Array<{ kind: string; message: string }> = [];
    page.on("pageerror", error => runtimeErrors.push({ kind: "pageerror", message: error.message }));
    page.on("requestfailed", request => {
      const url = new URL(request.url());
      runtimeErrors.push({ kind: "requestfailed", message: `${url.origin}${url.pathname}: ${request.failure()?.errorText}` });
    });
    const saveOwned = async (): Promise<void> => {
      await writeFile(testInfo.outputPath("owned-resources.json"), JSON.stringify({
        scope: "LOCAL_REAL_REPORT_BROWSER", user_id: user.id, email,
        project_ids: projectId ? [projectId] : [],
      }, null, 2));
    };
    const stage = async (name: string, action: () => Promise<void>): Promise<void> => {
      try {
        await action();
      } catch (error) {
        // Preserve a failing stage and continue independent download/paint checks.
        errors.push({ stage: name, error: error instanceof Error ? error.stack ?? error.message : String(error) });
      }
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
      await expect(page.getByTestId("dashboard-create-project-button")).toBeVisible();
      await page.getByTestId("dashboard-create-project-button").click();
      await page.getByTestId("project-name-input").fill(marker);
      await page.getByTestId("project-code-input").fill(`R17-${randomUUID()}`);
      const projectResponse = page.waitForResponse(response => new URL(response.url()).pathname === "/api/v1/projects"
        && response.request().method() === "POST");
      await page.getByTestId("create-project-submit").click();
      const project = await projectResponse;
      expect(project.status()).toBe(201);
      projectId = ((await project.json()) as { id: string }).id;
      await saveOwned();
      await expect(page).toHaveURL(new RegExp(`/projects/${projectId}/brief$`));
      await page.getByTestId("brief-input").fill(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        + "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        + "architecture electrical sanitary structural BOQ gable roof solar-ready",
      );
      const briefResponse = page.waitForResponse(response => new URL(response.url()).pathname
        === `/api/v1/brief/projects/${projectId}/turns` && response.request().method() === "POST");
      await page.getByTestId("brief-send-button").click();
      const brief = await briefResponse;
      expect(brief.status()).toBe(201);
      const spec = await brief.json() as { project_id: string; spec_id: string; spec_generated: boolean };
      expect(spec.project_id).toBe(projectId);
      expect(spec.spec_generated).toBe(true);
      await expect(page.getByTestId("brief-run-design-model-button")).toBeEnabled();
      const runResponse = page.waitForResponse(response => new URL(response.url()).pathname
        === `/api/v1/projects/${projectId}/design-runs` && response.request().method() === "POST");
      await page.getByTestId("brief-run-design-model-button").click();
      const runHttp = await runResponse;
      expect(runHttp.status()).toBe(201);
      const run = await runHttp.json() as { id: string; project_id: string; status: string };
      expect(run.project_id).toBe(projectId);
      expect(run.status).toBe("completed");
      await page.goto(`/projects/${projectId}/documents`, { waitUntil: "networkidle" });
      const card = page.getByTestId("document-card").filter({ hasText: definition.code });
      await expect(card).toHaveCount(1);
      const exportResponse = page.waitForResponse(response => new URL(response.url()).pathname
        === `/api/v1/design-runs/${run.id}/exports/${definition.code}` && response.request().method() === "POST");
      await card.getByRole("button", { name: "Generate", exact: true }).click();
      const exportHttp = await exportResponse;
      expect(exportHttp.status(), `Actual ${definition.code} generation`).toBe(200);
      const exported = await exportHttp.json() as ExportResponse;
      const manifest = exported.metadata.house_manifest;
      expect([manifest.project_id, manifest.spec_id, manifest.design_run_id]).toEqual([projectId, spec.spec_id, run.id]);
      const bound = manifest.documents.filter(document => document.doc_code === definition.code);
      expect(bound).toHaveLength(1);
      expect(bound[0]!.export_id).toBe(exported.id);
      Object.assign(evidence, { project_id: projectId, spec_id: spec.spec_id, design_run_id: run.id,
        export_id: exported.id, manifest_sha256: bound[0]!.file_hash_sha256 });
      const previewResponse = page.waitForResponse(response => new URL(response.url()).pathname
        === `/api/v1/exports/${exported.id}/download` && response.request().method() === "GET");
      await card.getByRole("button", { name: "Preview", exact: true }).click();
      const previewHttp = await previewResponse;
      expect(previewHttp.status()).toBe(200);
      expect(previewHttp.headers()["content-type"]).toContain("application/pdf");
      const dialog = page.getByRole("dialog");
      await expect(dialog).toHaveAttribute("data-preview-export-id", exported.id);
      await expect(dialog).toHaveAttribute("data-preview-object-url", /^blob:/);
      const objectUrl = await dialog.getAttribute("data-preview-object-url");
      const previewBytes = Buffer.from(await page.evaluate(async url => {
        const response = await fetch(url!);
        if (!response.ok) throw new Error(`Preview Blob HTTP${response.status}`);
        return Array.from(new Uint8Array(await response.arrayBuffer()));
      }, objectUrl));
      const hash = createHash("sha256").update(previewBytes).digest("hex");
      expect(previewBytes.subarray(0, 5).toString("ascii")).toBe("%PDF-");
      expect(hash).toBe(bound[0]!.file_hash_sha256);
      Object.assign(evidence, { preview_sha256: hash, preview_bytes: previewBytes.length });

      // Download is tested before waiting for PDF paint; a hung canvas cannot hide it.
      await stage("modal_browser_download", async () => {
        const pending = page.waitForEvent("download", { timeout: 20_000 });
        await dialog.getByRole("button", { name: /^Download / }).click();
        const download = await pending;
        const path = testInfo.outputPath(`${definition.code}-browser.pdf`);
        await download.saveAs(path);
        expect(await download.failure()).toBeNull();
        expect(download.suggestedFilename()).toBe(`${definition.code}.pdf`);
        const bytes = await readFile(path);
        expect(bytes.equals(previewBytes), "Saved download must equal the actual preview bytes").toBe(true);
        expect(createHash("sha256").update(bytes).digest("hex")).toBe(hash);
        Object.assign(evidence, { browser_download_path: path, browser_download_sha256: hash });
      });

      await stage("archival_same_download_bytes", async () => {
        const path = testInfo.outputPath(`${definition.code}-browser.pdf`);
        const output = testInfo.outputPath("pdfa-validation.json");
        const validator = resolve("../backend/tests/helpers/pdfa_validator.py");
        const python = process.env.SCAFFOLD_PYTHON ?? (process.platform === "win32" ? "py" : "python3");
        const args = [...(python === "py" ? ["-3"] : []), validator, "--pdf", path, "--output", output];
        execFileSync(python, args, { timeout: 200_000, stdio: "pipe" });
        const receipt = JSON.parse(await readFile(output, "utf-8")) as { sha256: string; exit_code: number };
        expect(receipt.sha256).toBe(hash);
        expect(receipt.exit_code).toBe(0);
        Object.assign(evidence, { archival: receipt });
      });

      await stage("actual_all_page_paint", async () => {
        const canvas = dialog.getByTestId("pdf-preview-canvas");
        await expect(canvas).toHaveAttribute("data-rendered", "true");
        const counter = dialog.getByTestId("pdf-preview-page-count");
        const text = await counter.innerText();
        const match = /^Page 1 \/ (\d+)$/.exec(text);
        expect(match, "Loaded PDF has a valid page count").not.toBeNull();
        const count = Number(match![1]);
        expect(count).toBeGreaterThan(0);
        const frames: Array<{ page_number: number; frame_sha256: string; pixel_coverage: number; dark_pixel_samples: number }> = [];
        let previousFrame = "";
        for (let number = 1; number <= count; number++) {
          await expect(counter).toHaveText(`Page ${number} / ${count}`);
          await expect(canvas).toHaveAttribute("data-rendered", "true");
          await expect.poll(() => canvas.evaluate(element => (element as HTMLCanvasElement).toDataURL()),
            { message: `PDF page${number} must paint a new frame` }).not.toBe(previousFrame);
          const frame = await canvas.evaluate(element => (element as HTMLCanvasElement).toDataURL());
          const coverage = Number(await canvas.getAttribute("data-pixel-coverage"));
          expect(coverage, `PDF page${number} must contain actual ink`).toBeGreaterThan(0.001);
          const darkPixels = await canvas.evaluate(element => {
            const node = element as HTMLCanvasElement;
            const context = node.getContext("2d");
            if (!context) throw new Error("Actual PDF canvas has no2D context");
            const rgba = context.getImageData(0, 0, node.width, node.height).data;
            let dark = 0;
            for (let offset = 0; offset < rgba.length; offset += 16) {
              if (rgba[offset + 3]! > 128 && rgba[offset]! < 200
                && rgba[offset + 1]! < 200 && rgba[offset + 2]! < 200) dark++;
            }
            return dark;
          });
          expect(darkPixels, `PDF page${number} independently sampled canvas ink`).toBeGreaterThan(10);
          frames.push({ page_number: number, frame_sha256: createHash("sha256").update(frame).digest("hex"),
            pixel_coverage: coverage, dark_pixel_samples: darkPixels });
          if (number === 1) await page.screenshot({ path: testInfo.outputPath("actual-pdf-first-page.png"), fullPage: true });
          previousFrame = frame;
          if (number < count) await dialog.getByRole("button", { name: "Next PDF page", exact: true }).click();
        }
        Object.assign(evidence, { page_count: count, painted_frames: frames });
        const beforeResize = await canvas.evaluate(element => {
          const node = element as HTMLCanvasElement;
          return { width: node.width, height: node.height };
        });
        await page.setViewportSize({ width: 900, height: 900 });
        await expect.poll(() => canvas.evaluate((element, before) => {
          const node = element as HTMLCanvasElement;
          return { resized: node.width < before.width && node.height < before.height,
            rendered: node.dataset.rendered === "true" };
        }, beforeResize), { message: "Resize must repaint the PDF at the new canvas size, not retain old rendered=true" })
          .toEqual({ resized: true, rendered: true });
        expect(Number(await canvas.getAttribute("data-pixel-coverage"))).toBeGreaterThan(0.001);
        const afterResize = await canvas.evaluate(element => {
          const node = element as HTMLCanvasElement;
          return { width: node.width, height: node.height, frame: node.toDataURL() };
        });
        expect(afterResize.frame).not.toBe(previousFrame);
        Object.assign(evidence, { resize: { before: beforeResize,
          after: { width: afterResize.width, height: afterResize.height },
          frame_sha256: createHash("sha256").update(afterResize.frame).digest("hex") } });
      });
      await dialog.getByRole("button", { name: "Close", exact: true }).click();
      await expect(dialog).toHaveCount(0);
      await stage("reopen_same_export", async () => {
        await card.getByRole("button", { name: "Preview", exact: true }).click();
        const reopened = page.getByRole("dialog");
        await expect(reopened).toHaveAttribute("data-preview-export-id", exported.id);
        await expect(reopened.getByTestId("pdf-preview-canvas")).toHaveAttribute("data-rendered", "true");
        await expect(reopened.getByTestId("pdf-preview-page-count")).toHaveText(`Page 1 / ${evidence.page_count}`);
        expect(Number(await reopened.getByTestId("pdf-preview-canvas").getAttribute("data-pixel-coverage"))).toBeGreaterThan(0.001);
        const reopenedBlob = await reopened.getAttribute("data-preview-object-url");
        const reopenedBytes = Buffer.from(await page.evaluate(async url => {
          const response = await fetch(url!);
          if (!response.ok) throw new Error(`Reopened Blob HTTP${response.status}`);
          return Array.from(new Uint8Array(await response.arrayBuffer()));
        }, reopenedBlob));
        expect(createHash("sha256").update(reopenedBytes).digest("hex")).toBe(hash);
        Object.assign(evidence, { reopened_same_export_sha256: hash });
      });
      expect(errors, "R17-PDF-1/2: independent real PDF UI stages failed").toEqual([]);
      expect(runtimeErrors.filter(error => error.kind === "pageerror"), "Actual browser page errors").toEqual([]);
    } finally {
      Object.assign(evidence, { errors, browser_diagnostics: runtimeErrors });
      await writeFile(testInfo.outputPath("actual-pdf-ui-readback.json"), JSON.stringify(evidence, null, 2));
      if (projectId && accessToken) {
        const headers = { Authorization: `Bearer ${accessToken}` };
        const archived = await request.delete(`${apiBase}/api/v1/projects/${projectId}`, { headers });
        expect(archived.status(), "Archive only this test-owned project").toBe(204);
        expect((await request.get(`${apiBase}/api/v1/projects/${projectId}`, { headers })).status()).toBe(404);
      }
      await saveOwned();
    }
  });
}
