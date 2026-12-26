import { expect, test } from "@playwright/test";
import { samplePlan } from "../src/components/Canvas2D/planLayers.fixture";
import { readAroundSheet } from "./planPixels";

const project = "redraw-project";
const run = "redraw-run";

/** Runs with the real Konva renderer. See the react-konva alias in vite.config.ts. */
test("leaves nothing of the earlier sheet when a system changes the sheet size", async ({
  page,
}) => {
  const plan = samplePlan();
  plan.project_id = project;
  plan.lineage.design_run_id = run;
  // This pipe leaves the building, so the sheet grows when the systems load.
  plan.layers.xyz[0]!.points.push([18, 14, 3.6]);
  const source = {
    source_spec_id: "spec",
    design_run_id: run,
    source_status: "preliminary",
    geometry_lineage_status: "run_scoped",
  };
  const floor = (id: string, number: number) => ({
    floor_id: id,
    floor_name: `Floor ${number}`,
    floor_number: number,
    wall_segments: [],
    openings: [],
    origin_x: 0,
    origin_y: 0,
    total_width: 10,
    total_length: 8,
    layout_variant: "area_rows",
    layout_source_status: "preliminary",
    geometry_lineage_status: "run_scoped",
    circulation_status: "needs_data",
    circulation_room_count: 1,
    circulation_connected_room_count: 0,
    circulation_component_count: 0,
    rooms: [
      {
        ...source,
        room_id: `room-${number}`,
        name: "Living",
        room_type: "living",
        dimension_source: "persisted_room",
        area_m2: 26,
        length: 5.2,
        width: 5,
        x: 1,
        y: 1,
      },
    ],
  });
  const projectRow = {
    id: project,
    name: project,
    code: project,
    status: "draft",
  };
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
    if (path.endsWith("/canvas-data"))
      return send({
        project_id: project,
        project_name: project,
        run_id: run,
        spec_version: 1,
        floors: [floor("f1", 1), floor("f2", 2)],
      });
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
  const settle = () => page.waitForTimeout(400);
  const look = async (name: string) => {
    await settle();
    await page.evaluate(() => window.scrollTo(0, 0));
    const png = (
      await stage.screenshot({ path: test.info().outputPath(`${name}.png`) })
    ).toString("base64");
    return page.evaluate(readAroundSheet, png);
  };
  const seen: Record<string, unknown> = {};
  seen.before = await look("before");
  await menu.locator('[data-layer="supply"]').check();
  seen.first = await look("first");
  await menu.locator('[data-layer="lights"]').check();
  seen.second = await look("second");
  // DIAGNOSTIC: which part of the frame keeps the earlier picture?
  const bitmap = async (name: string) => {
    seen[name] = await page.evaluate(
      readAroundSheet,
      await page.evaluate(
        () =>
          document
            .querySelector<HTMLCanvasElement>(".konvajs-content canvas")!
            .toDataURL()
            .split(",")[1]!,
      ),
    );
  };
  await bitmap("bitmap");
  seen.afterRead = await look("after-read");
  for (const [name, attrs] of [
    ["noStrokeShadow", { shadowForStrokeEnabled: false }],
    ["noShadow", { shadowEnabled: false }],
  ] as const) {
    await page.getByRole("tab", { name: /Floor 2/ }).click();
    await settle();
    await page.getByRole("tab", { name: /Floor 1/ }).click();
    await menu.getByRole("button", { name: "ค่าเริ่มต้น" }).click();
    await settle();
    seen[`${name}Start`] = await look(`${name}-start`);
    await page.evaluate((next) => {
      type Node = { find(q: string): Node[]; setAttrs(a: object): void };
      const { Konva } = window as unknown as { Konva: { stages: Node[] } };
      Konva.stages.at(-1)!.find(".plan-sheet")[0]!.setAttrs(next);
    }, attrs);
    await menu.locator('[data-layer="site"]').check();
    await menu.locator('[data-layer="supply"]').check();
    await page.getByRole("button", { name: "Zoom out" }).click();
    seen[name] = await look(name);
  }
  console.log("PLAN-REDRAW", JSON.stringify(seen));
  expect(seen.second).toEqual({ stages: 1, canvases: 1, stray: 0 });
});
