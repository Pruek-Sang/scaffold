import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { gunzipSync } from "node:zlib";
import { readAroundSheet } from "./planPixels";

/** Runs with the real Konva renderer. See the react-konva alias in vite.config.ts. */
test("leaves nothing of the earlier sheet when a system changes the sheet size", async ({
  page,
}) => {
  // A generated sample house, not a customer's.
  const { canvas, plan } = JSON.parse(
    gunzipSync(
      await readFile(new URL("./plan-redraw.json.gz", import.meta.url)),
    ).toString(),
  );
  const project = canvas.project_id;
  const run = canvas.run_id;
  const projectRow = {
    id: project,
    name: "House",
    code: "House",
    status: "draft",
  };
  await page.addInitScript(() => {
    const log: unknown[] = [];
    (window as unknown as { calls: unknown[] }).calls = log;
    const proto = CanvasRenderingContext2D.prototype;
    const depth = new WeakMap<object, number>();
    const { save, restore, clearRect } = proto;
    proto.save = function () {
      depth.set(this, (depth.get(this) ?? 0) + 1);
      return save.call(this);
    };
    proto.restore = function () {
      depth.set(this, (depth.get(this) ?? 0) - 1);
      return restore.call(this);
    };
    proto.clearRect = function (x, y, w, h) {
      if (this.canvas.isConnected) {
        const m = this.getTransform();
        log.push([
          Math.round(performance.now()),
          x,
          y,
          w,
          h,
          this.canvas.width,
          this.canvas.height,
          m.a,
          m.e,
          m.f,
          depth.get(this) ?? 0,
        ]);
      }
      return clearRect.call(this, x, y, w, h);
    };
  });
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    if (!path.startsWith("/api/v1/"))
      return url.hostname === "127.0.0.1" ? route.continue() : route.abort();
    const send = (json: unknown) => route.fulfill({ json });
    if (path.endsWith("/auth/refresh"))
      return send({
        access_token: "isolated",
        expires_in: 900,
        token_type: "bearer",
      });
    if (path === "/api/v1/me")
      return send({
        id: "reviewer",
        display_name: "QA",
        roles: ["Engineer"],
        is_active: true,
      });
    if (path === "/api/v1/projects")
      return send({ items: [projectRow], total: 1, limit: 20, offset: 0 });
    if (path === `/api/v1/projects/${project}`) return send(projectRow);
    if (path.endsWith("/canvas-data")) return send(canvas);
    if (path.endsWith("/scene.json")) return send(plan);
    if (path.endsWith("/layout-promotion")) return send(null);
    if (path.endsWith("/layout-drafts")) return send([]);
    return send({ items: [], total: 0, limit: 20, offset: 0 });
  });
  await page.setViewportSize({ width: 1536, height: 860 });
  await page.goto(`/projects/${project}/canvas?run_id=${run}`);
  const stage = page.locator(".konvajs-content");
  await expect(stage.locator("canvas")).toHaveCount(1);
  const menu = page.getByRole("region", { name: "ชั้นงานบนผัง" });
  const layer = (id: string) => menu.locator(`[data-layer="${id}"]`);
  const seen: Record<string, unknown> = {};
  const look = async (name: string) => {
    await page.waitForTimeout(400);
    await page.evaluate(() => window.scrollTo(0, 0));
    const png = await stage.screenshot({
      path: test.info().outputPath(`${name}.png`),
    });
    const { stray } = await page.evaluate(
      readAroundSheet,
      png.toString("base64"),
    );
    seen[name] = stray;
    return stray;
  };
  const calls = async (name: string) => {
    seen[`calls-${name}`] = await page.evaluate(() =>
      (window as unknown as { calls: unknown[] }).calls.splice(0),
    );
  };
  await look("before");
  await calls("before");
  await layer("supply").check();
  await look("supply");
  await calls("supply");
  await layer("site").check();
  await look("site");
  await calls("site");
  // DIAGNOSTIC: does the bitmap hold the old picture, and what removes it?
  const bitmap = await page.evaluate(
    () =>
      document
        .querySelector<HTMLCanvasElement>(".konvajs-content canvas")!
        .toDataURL()
        .split(",")[1]!,
  );
  seen.bitmap = (await page.evaluate(readAroundSheet, bitmap)).stray;
  await look("after-read");
  const change = (name: string) =>
    page.evaluate((step) => {
      type Node = {
        find(q: string): Node[];
        setAttrs(a: object): void;
        draw(): void;
        children: Node[];
      };
      const { Konva } = window as unknown as { Konva: { stages: Node[] } };
      const top = Konva.stages.at(-1)!;
      const sheet = top.find(".plan-sheet")[0]!;
      if (step === "noStrokeShadow")
        sheet.setAttrs({ shadowForStrokeEnabled: false });
      if (step === "noShadow") sheet.setAttrs({ shadowEnabled: false });
      if (step === "reset") {
        const node = document.querySelector<HTMLCanvasElement>(
          ".konvajs-content canvas",
        )!;
        node.width = node.width + 0;
      }
      top.draw();
    }, name);
  for (const name of ["draw", "noStrokeShadow", "noShadow", "reset"]) {
    await change(name);
    await look(name);
    await layer("site").uncheck();
    await look(`${name}-toggled`);
    await layer("site").check();
    await look(`${name}-again`);
  }
  console.log("PLAN-REDRAW", JSON.stringify(seen));
  expect(seen.site).toBe(0);
});
