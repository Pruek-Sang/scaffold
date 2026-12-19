import { expect, test } from "@playwright/test";
import { readFile, readdir } from "node:fs/promises";
import { join } from "node:path";

// Sculpting aid only. The evidence suite is viewer-evidence.spec.ts.
const input = process.env.RF05_INPUT;
const output = process.env.LOOK_OUTPUT;
test.use({
  video: "off",
  viewport: { width: 1536, height: 860 },
  launchOptions: {
    args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
  },
});
const all = ["cover", "front", "left", "right", "rear", "frontLeft", "frontRight", "rearLeft", "rearRight", "low", "overview"];
if (input && output)
  for (const [hand, views] of [
    ["muji-left", all],
    ["hip-left", all],
    ["muji-right", ["cover", "right", "rear"]],
    ["hip-right", ["cover", "right", "rear"]],
  ] as const)
    test(hand, async ({ page }) => {
      test.setTimeout(400_000);
      test.skip(process.env.LOOK_MODEL !== "all" && hand.endsWith("right"));
      const path = (await readdir(input, { recursive: true })).find((name) =>
        name.endsWith(`/viewer-${hand}.json`),
      )!;
      const { canvas, scene } = JSON.parse((await readFile(join(input, path))).toString());
      await page.addInitScript(() => {
        const w = window as unknown as { gpu: Record<string, number> };
        w.gpu = { calls: 0, triangles: 0, links: 0, linkMs: 0 };
        const w2 = window as unknown as { ask: string[] };
        w2.ask = [];
        const raf = window.requestAnimationFrame;
        window.requestAnimationFrame = (run) => {
          const from = (new Error().stack ?? "").split("\n").slice(2, 9).map((l) => l.trim().replace(/https?:\/\/[^/]+\//, "").replace(/\?[^:)]*/, "").slice(3, 90)).join(" < ");
          return raf.call(window, (t) => {
            const before = w.gpu.calls!;
            run(t);
            if (w.gpu.calls !== before) w2.ask.push(`${Math.round(performance.now())} calls=${w.gpu.calls! - before} ${from}`);
          });
        };
        const gl = WebGL2RenderingContext.prototype;
        for (const name of ["drawArrays", "drawElements"] as const) {
          const draw = gl[name] as (...a: number[]) => void;
          (gl as unknown as Record<string, unknown>)[name] = function (this: unknown, ...a: number[]) {
            w.gpu.calls! += 1;
            w.gpu.triangles! += (name === "drawArrays" ? a[2]! : a[1]!) / 3;
            return draw.apply(this, a);
          };
        }
        const status = gl.getProgramParameter;
        gl.getProgramParameter = function (p, n) {
          const at = performance.now();
          const value = status.call(this, p, n);
          w.gpu.links! += 1;
          w.gpu.linkMs! += performance.now() - at;
          return value;
        };
      });
      const project = scene.project_id,
        run = scene.lineage.design_run_id;
      const prefix = "/api/v1/projects/" + project;
      const row = { id: project, name: hand, code: hand, status: "draft" };
      page.on("pageerror", (error) => console.log(hand, error.message));
      page.on("console", (m) => m.type() === "error" && console.log(hand, m.text().slice(0, 400)));
      await page.route("**/api/v1/**", (route) => {
        const at = new URL(route.request().url()).pathname;
        const send = (json: unknown) => route.fulfill({ json });
        if (at.endsWith("/auth/refresh")) return send({ access_token: "x", expires_in: 900, token_type: "bearer" });
        if (at === "/api/v1/me") return send({ id: "r", display_name: "QA", roles: ["Engineer"], is_active: true });
        if (at === "/api/v1/projects") return send({ items: [row], total: 1, limit: 20, offset: 0 });
        if (at === prefix) return send(row);
        if (at.endsWith("/canvas-data")) return send(canvas);
        if (at.endsWith("/scene.json")) return send(scene);
        if (at.endsWith("/layout-promotion")) return send(null);
        return send({ items: [], total: 0, limit: 20, offset: 0 });
      });
      await page.goto(`/projects/${project}/canvas?run_id=${run}`);
      await page.getByRole("button", { name: "ตรวจแบบ 3 มิติ", exact: true }).click();
      const dialog = page.getByRole("dialog", { name: "ตรวจแบบ 3 มิติ" });
      const surface = dialog.getByTestId("bim-stage").locator("canvas");
      await expect(surface).toBeVisible();
      for (const view of process.env.LOOK_MODEL === "all" ? views : views.slice(0, 4)) {
        if (view !== "cover") await dialog.getByRole("combobox", { name: "มุมกล้อง" }).selectOption(view);
        await expect(surface).toHaveAttribute("data-camera", new RegExp(`"view":"${view}"`));
        const began = Date.now();
        await surface.evaluate(() => new Promise<void>((done) => requestAnimationFrame(() => requestAnimationFrame(() => done()))));
        const settled = Date.now() - began;
        await surface.screenshot({ path: join(output, `${hand}-${view}.png`), timeout: 60_000 });
        const first = Date.now() - began;
        await surface.screenshot({ timeout: 60_000 });
        const gpu = await page.evaluate(() => {
          const w = window as unknown as { gpu: Record<string, number> };
          const seen = { ...w.gpu, ask: (window as unknown as { ask: string[] }).ask.splice(0) };
          w.gpu = { calls: 0, triangles: 0, links: 0, linkMs: 0 };
          return seen;
        });
        console.log(`LOOK ${hand} ${view} settled=${settled} first=${first} second=${Date.now() - began - first} ${JSON.stringify(gpu)}`);
      }
    });
