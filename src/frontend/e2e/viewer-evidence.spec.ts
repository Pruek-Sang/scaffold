import { expect, test } from "@playwright/test";
import { readFile, readdir, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { createHash } from "node:crypto";

// Only the isolated CircleCI job supplies these synthetic, same-workflow responses.
// No scene construction or second renderer in this test.
const input = process.env.RF05_INPUT;
const output = process.env.RF05_OUTPUT;
test.use({
  viewport: { width: 1536, height: 860 },
  launchOptions: { args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] },
});

if (input && output) {
  for (const hand of ["muji-left", "muji-right", "hip-left", "hip-right"]) {
    test(`actual Viewer3D from fixed-frame API · ${hand}`, async ({ page }) => {
      const paths = (await readdir(input, { recursive: true }))
        .filter((name) => name.endsWith(`/viewer-${hand}.json`));
      expect(paths).toHaveLength(1);
      const file = await readFile(join(input, paths[0]!));
      const { source, workflow, canvas, scene } = JSON.parse(file.toString());
      expect(source).toBe(process.env.CIRCLE_SHA1);
      expect(workflow).toBe(process.env.CIRCLE_WORKFLOW_ID);
      const project = scene.project_id;
      const run = scene.lineage.design_run_id;
      expect(canvas.project_id).toBe(project);
      expect(canvas.run_id).toBe(run);
      const prefix = "/api/v1/projects/" + project;
      const projectRow = { id: project, name: hand, code: hand, status: "draft" };
      const errors: string[] = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await page.route("**/*", async (route) => {
        const url = new URL(route.request().url());
        const path = url.pathname;
        if (!path.startsWith("/api/v1/")) return url.hostname === "127.0.0.1" ? route.continue() : route.abort();
        const send = (json: unknown) => route.fulfill({ json });
        if (path === "/api/v1/auth/refresh") return send({ access_token: "isolated-review", expires_in: 900, token_type: "bearer" });
        if (path === "/api/v1/me") return send({ id: "reviewer", display_name: "QA", roles: ["Engineer"], is_active: true });
        if (path === "/api/v1/projects") return send({ items: [projectRow], total: 1, limit: 20, offset: 0 });
        if (path === prefix) return send(projectRow);
        if (path === prefix + "/canvas-data" && url.searchParams.get("run_id") === run) return send(canvas);
        if (path === prefix + "/design-runs/" + run + "/bim/scene.json") return send(scene);
        if (path.endsWith("/scene.json") || path.endsWith("/canvas-data")) return route.abort();
        return send({ items: [], total: 0, limit: 20, offset: 0 });
      });
      const shots: Record<string, string> = {};
      await page.goto(`/projects/${project}/canvas?run_id=${run}`);
      await page.getByRole("button", { name: "ตรวจแบบ 3 มิติ", exact: true }).click();
      const dialog = page.getByRole("dialog", { name: "ตรวจแบบ 3 มิติ" });
      const surface = dialog.getByTestId("bim-stage").locator("canvas");
      await expect(surface).toHaveCount(1);
      await expect(surface).toBeVisible();
      await expect(dialog).toContainText(run.slice(0, 8).toUpperCase());
      const capture = async (name: string) => {
        await surface.evaluate(() => new Promise<void>((done) =>
          requestAnimationFrame(() => requestAnimationFrame(() => done()))));
        const png = await surface.screenshot({ path: join(output, hand + "-" + name + ".png") });
        expect(png.length).toBeGreaterThan(12000);
        shots[name] = createHash("sha256").update(png).digest("hex");
      };
      await capture("cover");
      await dialog.locator('[data-layer="roof"]').uncheck();
      await capture("roof-off");
      expect(shots["roof-off"]).not.toBe(shots.cover);
      expect(errors).toEqual([]);
      await writeFile(join(output, hand + ".json"), JSON.stringify({
        source, workflow, project, run, spec: scene.lineage.spec_id, hand,
        response_sha256: createHash("sha256").update(file).digest("hex"), shots,
      }, null, 2));
    });
  }
}
