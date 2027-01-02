import { expect, test } from "@playwright/test";
import { readAroundSheet } from "./planPixels";
import { readFile, readdir, writeFile } from "node:fs/promises";
import { basename, dirname, join } from "node:path";
import { createHash } from "node:crypto";
import {
  Box3,
  Mesh,
  PerspectiveCamera,
  Raycaster,
  Vector2,
  Vector3,
} from "three";
import type { PlanModel } from "../src/components/Canvas2D/planLayers";
import {
  applyView,
  buildModel,
  disposeModel,
  resolvePickedElement,
} from "../src/components/Viewer3D/model";
import {
  applyExplode,
  buildExploded,
  disposeExploded,
  partGroups,
  systemGroups,
} from "../src/components/Viewer3D/explode";
import type { Scene } from "../src/components/Viewer3D/scene";
import type { CanvasDataDTO } from "../src/services/scaffoldApi";

// Only the isolated GitHub Actions job supplies these synthetic, same-workflow responses.
// No scene construction or second renderer in this test.
const input = process.env.RF05_INPUT;
const output = process.env.RF05_OUTPUT;
test.use({
  video: "off",
  viewport: { width: 1536, height: 860 },
  launchOptions: {
    args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
  },
});

type Pose = {
  fov: number;
  position: [number, number, number];
  target: [number, number, number];
  viewport: [number, number];
};

/** The camera that the page reports, rebuilt to find where a part is on screen. */
function lens(pose: Pose) {
  const [w, h] = pose.viewport;
  const camera = new PerspectiveCamera(pose.fov, w / h, 0.03, 2000);
  camera.position.fromArray(pose.position);
  camera.up.set(0, 0, 1);
  camera.lookAt(new Vector3().fromArray(pose.target));
  camera.updateMatrixWorld();
  return camera;
}

/** Every system item that the plan really drew, read from the Konva stage in world metres. */
function readDrawnSystems() {
  type Node = {
    id(): string;
    x(): number;
    y(): number;
    scaleY(): number;
    points(): number[];
    getClassName(): string;
    find(selector: string): Node[];
  };
  const { Konva } = window as unknown as { Konva: { stages: Node[] } };
  const stage = Konva.stages.at(-1)!;
  // Walls and openings use this transform, so systems must match it.
  const walls = stage.find(".plan-geometry")[0]!;
  const world = (x: number, y: number) => [
    x / 40,
    (y - walls.y()) / 40 / walls.scaleY(),
  ];
  const pairs = (points: number[]) =>
    points.flatMap((value, i) => (i % 2 ? [] : [world(value, points[i + 1]!)]));
  return stage.find(".system-item").map((item) => {
    const line = item.find(".system-path")[0];
    return {
      id: item.id(),
      at: world(item.x(), item.y()),
      path: line ? pairs(line.points()) : [],
      risers: item.find(".system-riser").length,
    };
  });
}

if (input && output) {
  for (const hand of [
    "muji-left",
    "muji-right",
    "hip-left",
    "hip-right",
    "mujiswap-left",
    "mujiswap-right",
    "hipswap-left",
    "hipswap-right",
    "mujiback-left",
    "mujiback-right",
    "hipback-left",
    "hipback-right",
  ]) {
    test(`actual Viewer3D from fixed-frame API · ${hand}`, async ({ page }) => {
      // A runner with two CPUs needs about 300 s, or 400 s with the exploded view.
      const explodes = /^(hip|muji)-left$/.test(hand);
      test.setTimeout(explodes ? 900_000 : 600_000);
      const paths = (await readdir(input, { recursive: true })).filter(
        (name) => basename(name) === `viewer-${hand}.json`,
      );
      expect(paths).toHaveLength(1);
      const file = await readFile(join(input, paths[0]!));
      const {
        source,
        workflow,
        attempt,
        canvas,
        scene,
        plan: model,
        promotion,
      } = JSON.parse(file.toString());
      expect(source).toBe(process.env.GITHUB_SHA);
      expect(workflow).toBe(process.env.GITHUB_RUN_ID);
      expect(attempt).toBe(process.env.GITHUB_RUN_ATTEMPT);
      const cad = await readFile(
        join(
          input,
          paths[0]!.replace(
            `viewer-${hand}.json`,
            `document-${hand}-FLR-PLAN-DXF.zip`,
          ),
        ),
      );
      const project = scene.project_id;
      const run = scene.lineage.design_run_id;
      expect(canvas.project_id).toBe(project);
      expect(canvas.run_id).toBe(run);
      const prefix = "/api/v1/projects/" + project;
      const projectRow = {
        id: project,
        name: hand,
        code: hand,
        status: "draft",
      };
      const errors: string[] = [];
      page.on("pageerror", (error) => errors.push(error.message));
      page.on("console", (message) => {
        if (
          /Shader Error|VALIDATE_STATUS false|WebGL context lost/i.test(
            message.text(),
          )
        )
          errors.push(message.text().slice(0, 180));
      });
      await page.route("**/*", async (route) => {
        const url = new URL(route.request().url());
        const path = url.pathname;
        if (!path.startsWith("/api/v1/"))
          return url.hostname === "127.0.0.1"
            ? route.continue()
            : route.abort();
        const send = (json: unknown) => route.fulfill({ json });
        if (path === "/api/v1/auth/refresh")
          return send({
            access_token: "isolated-review",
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
        if (path === prefix) return send(projectRow);
        if (
          path === prefix + "/canvas-data" &&
          url.searchParams.get("run_id") === run
        )
          return send(canvas);
        if (path === "/api/v1/issued-cad.zip")
          return route.fulfill({ body: cad, contentType: "application/zip" });
        if (path === prefix + "/design-runs/" + run + "/bim/scene.json")
          return send(url.searchParams.get("view") === "plan" ? model : scene);
        if (path.endsWith("/scene.json") || path.endsWith("/canvas-data"))
          return route.abort();
        if (path.endsWith("/layout-promotion")) return send(promotion ?? null);
        if (path.endsWith("/layout-drafts")) return send([]);
        return send({ items: [], total: 0, limit: 20, offset: 0 });
      });
      const shots: Record<string, string> = {};
      const plans: Record<string, string> = {};
      const capturePlan = async (name: string) => {
        // Ticking a layer far down the menu scrolls the plan out of the picture.
        await page.evaluate(() => window.scrollTo(0, 0));
        const path = join(output, `${hand}-${name}.png`);
        // One plan picture took 23 s on two CPUs.
        const png = await page.screenshot({ path, timeout: 60_000 });
        plans[name] = createHash("sha256").update(png).digest("hex");
      };
      const cameras: Record<
        string,
        {
          position: number[];
          target: number[];
          view: string;
          fov: number;
          viewport: [number, number];
        }
      > = {};
      await page.goto(`/projects/${project}/canvas?run_id=${run}`);
      const plan = page.getByTestId("canvas-viewport-fill");
      await expect(plan).toHaveAttribute(
        "data-architectural-detail",
        "rendered",
      );
      await expect(
        plan.locator(".konvajs-content canvas").first(),
      ).toBeVisible();
      await page.evaluate(
        () =>
          new Promise<void>((done) =>
            requestAnimationFrame(() => requestAnimationFrame(() => done())),
          ),
      );
      await expect(page.getByTestId("room-swap-panel")).toBeVisible();
      await capturePlan("plan-2d");
      const systemIds = [
        "lights",
        "switches",
        "outlets",
        "equipment",
        "conduits",
        "communication",
        "supply",
        "drain",
        "soil",
        "vent",
        "site",
        "axes",
        "columns",
        "beams",
        "footings",
      ];
      // FIND-08: every system of this floor stands on the plan where the run puts it.
      const checkSystems = async (
        floor: string,
        layer: (id: string) => ReturnType<typeof page.locator>,
      ) => {
        const { layers, columns, beams, grids, foundations, storeys } =
          model as PlanModel;
        const own = <T extends { floor_id: string }>(rows: T[]) =>
          rows.filter((row) => row.floor_id === floor);
        const ground = [...storeys].sort(
          (a, b) => a.elevation_m - b.elevation_m,
        )[0]!.id;
        const kinds: Record<string, string> = {
          light: "lights",
          switch: "switches",
          receptacle: "outlets",
        };
        const points = new Map(
          own([...layers.lighting, ...layers.power]).map((row) => [
            `${kinds[row.type!] ?? "equipment"}:${row.id}`,
            [row.x_m, row.y_m],
          ]),
        );
        const routes = new Map(
          [
            ...[...layers.xyz, ...layers.xy].map((row) => ({
              ...row,
              layer: row.system,
            })),
            ...layers.conduits!.map((row) => ({ ...row, layer: "conduits" })),
            ...layers.site_routes!.map((row) => ({ ...row, layer: "site" })),
            ...layers.communication_routes!.map((row) => ({
              ...row,
              layer: "communication",
            })),
            // The rack and each point are one spot.
            ...layers.communication_points!.map((row) => ({
              id: row.id,
              layer: "communication",
              floor_id: row.floor_id,
              points: [[row.x_m, row.y_m, row.z_m]] as [
                number,
                number,
                number,
              ][],
            })),
          ]
            .filter((row) => row.floor_id === floor)
            .map((row) => [`${row.layer}:${row.id}`, row.points] as const),
        );
        const others = [
          ...grids.map((row) => `axes:${row.id}`),
          ...own(columns).map((row) => `columns:${row.id}`),
          ...own(beams).map((row) => `beams:${row.id}`),
          ...(floor === ground ? foundations : []).map(
            (row) => `footings:${row.id}`,
          ),
        ];
        for (const id of systemIds) await layer(id).check();
        const expected = [...points.keys(), ...routes.keys(), ...others].sort();
        // A pipe of another storey may pass this floor. It shows only as a riser.
        const read = async () =>
          (await page.evaluate(readDrawnSystems)).filter(
            (item) => expected.includes(item.id) || item.path.length,
          );
        await expect
          .poll(async () => (await read()).map((item) => item.id).sort())
          .toEqual(expected);
        const drawn = await read();
        const near = (a: number[], b: readonly (number | null)[]) =>
          Math.hypot(a[0]! - b[0]!, a[1]! - b[1]!) < 0.001;
        for (const item of drawn) {
          const point = points.get(item.id);
          if (point) expect(near(item.at, point), item.id).toBe(true);
          const source = routes.get(item.id);
          if (!source) continue;
          // The drawn line and the marks together cover every point of the route.
          const flat = source.filter(
            (p, i) =>
              !i ||
              Math.hypot(p[0] - source[i - 1]![0], p[1] - source[i - 1]![1]) >
                1e-4,
          );
          if (flat.length < 2) {
            expect(item.path, item.id).toEqual([]);
            expect(item.risers, item.id).toBe(1);
            continue;
          }
          expect(item.path, item.id).toHaveLength(flat.length);
          for (const [i, p] of item.path.entries())
            expect(near(p, flat[i]!), `${item.id} ${i}`).toBe(true);
        }
        // One system off leaves every other system in place.
        await layer("lights").uncheck();
        await expect
          .poll(async () => (await read()).map((item) => item.id).sort())
          .toEqual(expected.filter((id) => !id.startsWith("lights:")));
        await layer("lights").check();
        await expect
          .poll(async () => (await read()).length)
          .toBe(expected.length);
      };
      // FIND-05: the 2D plan shows the fixtures of the 3D view, in every wet room.
      const checkFixtures = async (index: number) => {
        const floor = (canvas as CanvasDataDTO).floors[index]!;
        const placed = (scene as Scene).layers.fixtures.filter(
          (fixture) => fixture.floor_id === floor.floor_id,
        );
        const marks = floor.fixtures!;
        expect(marks.map((mark) => mark.fixture_id).sort()).toEqual(
          placed.map((fixture) => fixture.id).sort(),
        );
        for (const mark of marks) {
          const fixture = placed.find((row) => row.id === mark.fixture_id)!;
          const [x0, y0, , x1, y1] = fixture.body_m!;
          const parts = Object.values(mark.parts_m);
          expect(mark.tag).toBe(fixture.tag);
          expect(Math.min(...parts.map((p) => p[0]))).toBeCloseTo(x0, 6);
          expect(Math.min(...parts.map((p) => p[1]))).toBeCloseTo(y0, 6);
          expect(Math.max(...parts.map((p) => p[2]))).toBeCloseTo(x1, 6);
          expect(Math.max(...parts.map((p) => p[3]))).toBeCloseTo(y1, 6);
        }
        for (const room of floor.rooms.filter(
          (row) => row.room_type === "bathroom",
        )) {
          const kinds = marks
            .filter((mark) => mark.room_id === room.room_id)
            .map((mark) => mark.kind);
          expect(kinds, room.name).toEqual(
            expect.arrayContaining(["water_closet", "shower", "floor_drain"]),
          );
        }
        const menu = page.getByRole("region", { name: "ชั้นงานบนผัง" });
        const layer = (id: string) => menu.locator(`[data-layer="${id}"]`);
        for (const id of ["supply", "drain", "soil", "vent"])
          await layer(id).check();
        await expect(menu.getByRole("status")).toHaveCount(0);
        // Counted in the drawn Konva stage, not in the response.
        await expect(plan).toHaveAttribute(
          "data-rendered-fixture-count",
          String(marks.length),
        );
        await page.getByText("รหัสสุขภัณฑ์บนผัง").click();
        const list = page.getByRole("region", { name: "สุขภัณฑ์บนผัง" });
        for (const mark of marks) await expect(list).toContainText(mark.tag);
        await capturePlan(`plan-2d-sanitary-${index + 1}`);
        await page.getByText("รหัสสุขภัณฑ์บนผัง").click();
        await checkSystems(floor.floor_id, layer);
        await capturePlan(`plan-2d-systems-${index + 1}`);
        // Nothing of an earlier frame is left around the sheet.
        const seen = await plan.locator(".konvajs-content").screenshot();
        expect(
          await page.evaluate(readAroundSheet, seen.toString("base64")),
        ).toEqual({ stages: 1, canvases: 1, stray: 0 });
        for (const id of systemIds)
          if (id !== "communication") await layer(id).uncheck();
        await capturePlan(`plan-2d-communication-${index + 1}`);
        await layer("fixtures").uncheck();
        await expect(plan).toHaveAttribute("data-rendered-fixture-count", "0");
        await menu.getByRole("button", { name: "ค่าเริ่มต้น" }).click();
        await expect(plan).toHaveAttribute(
          "data-rendered-fixture-count",
          String(marks.length),
        );
        await expect
          .poll(async () => (await page.evaluate(readDrawnSystems)).length)
          .toBe(0);
      };
      await checkFixtures(0);
      const floors = page.getByRole("tablist").getByRole("tab");
      for (let index = 1; index < (await floors.count()); index += 1) {
        await floors.nth(index).click();
        await expect(plan).toHaveAttribute(
          "data-architectural-detail",
          "rendered",
        );
        await page.evaluate(
          () =>
            new Promise<void>((done) =>
              requestAnimationFrame(() => requestAnimationFrame(() => done())),
            ),
        );
        await capturePlan(`plan-2d-floor-${index + 1}`);
        await checkFixtures(index);
      }
      await page
        .getByRole("button", { name: "ตรวจแบบ 3 มิติ", exact: true })
        .click();
      const dialog = page.getByRole("dialog", { name: "ตรวจแบบ 3 มิติ" });
      const surface = dialog.getByTestId("bim-stage").locator("canvas");
      await expect(surface).toHaveCount(1);
      await expect(surface).toBeVisible();
      // WEB175-01: a successful scene request and visible controls are
      // insufficient. Read the first retained frame before moving the camera.
      await expect(dialog.getByTestId("bim-stage")).toHaveAttribute(
        "data-frame",
        "ready",
        { timeout: 45000 },
      );
      const opaquePixels = await surface.evaluate(async (node) => {
        await new Promise<void>((done) => requestAnimationFrame(() => done()));
        const copy = document.createElement("canvas");
        copy.width = 96;
        copy.height = 64;
        const ctx = copy.getContext("2d")!;
        ctx.drawImage(node as HTMLCanvasElement, 0, 0, copy.width, copy.height);
        const data = ctx.getImageData(0, 0, copy.width, copy.height).data;
        const shades = new Set<number>();
        let pixels = 0;
        for (let i = 0; i < data.length; i += 4) {
          if (data[i + 3]! < 128) continue;
          pixels++;
          shades.add((data[i]! << 16) | (data[i + 1]! << 8) | data[i + 2]!);
        }
        return { pixels, shades: shades.size };
      });
      expect(opaquePixels.pixels).toBeGreaterThan(120);
      expect(opaquePixels.shades).toBeGreaterThan(12);
      const originalCanvas = await surface.elementHandle();
      await expect(dialog).toContainText(run.slice(0, 8).toUpperCase());
      const settle = async (preset: string) => {
        await expect(surface).toHaveCount(1);
        expect(
          await surface.evaluate(
            (node, first) => node === first,
            originalCanvas,
          ),
        ).toBe(true);
        await expect(surface).toHaveAttribute(
          "data-camera",
          new RegExp('"view":"' + preset + '"'),
        );
        await surface.evaluate(
          () =>
            new Promise<void>((done) =>
              requestAnimationFrame(() => requestAnimationFrame(() => done())),
            ),
        );
        return JSON.parse((await surface.getAttribute("data-camera"))!);
      };
      // Camera metadata is set before the on-demand WebGL frame is painted.
      // Require consecutive identical PNGs and an actual change after each UI
      // action. Restoring materials must converge to the original exact bytes.
      let previous = "";
      const stableFrame = async (expected?: string) => {
        let last = "";
        let png: Buffer;
        await expect
          .poll(
            async () => {
              png = await surface.screenshot({ timeout: 30000 });
              const hash = createHash("sha256").update(png).digest("hex");
              const stable = hash === last && hash !== previous;
              last = hash;
              return stable && (!expected || hash === expected);
            },
            { timeout: 90000, intervals: [100, 200, 400] },
          )
          .toBe(true);
        previous = last;
        return { png: png!, hash: last };
      };
      const capture = async (name: string, preset = name) => {
        cameras[name] = await settle(preset);
        const { png, hash } = await stableFrame();
        expect(png.length).toBeGreaterThan(12000);
        await writeFile(join(output, hand + "-" + name + ".png"), png);
        shots[name] = hash;
      };
      await capture("cover");
      const camera = cameras.cover!;
      expect(scene.parking_side).toBe(hand.split("-")[1]);
      expect(camera.position[0]! < camera.target[0]!).toBe(
        hand.endsWith("-left"),
      );
      const neutral = dialog.locator('[data-layer="neutral"]');
      await expect(neutral).not.toBeChecked();
      await neutral.check();
      await capture("neutral", "cover");
      expect(cameras.neutral).toEqual(camera);
      expect(shots.neutral).not.toBe(shots.cover);
      await neutral.uncheck();
      // Reuse the original viewpoint and canvas. Compare in memory so the
      // evidence package contains only one finished cover per run.
      expect(await settle("cover")).toEqual(camera);
      const { hash: restored } = await stableFrame(shots.cover);
      expect(await settle("cover")).toEqual(camera);
      expect(restored).toBe(shots.cover);
      const preset = dialog.getByRole("combobox", { name: "มุมกล้อง" });
      const picks: { id: string; wall: string }[] = [];
      for (const view of [
        "front",
        "left",
        "rear",
        "right",
        "low",
        "frontLeft",
        "frontRight",
        "rearLeft",
        "rearRight",
        "top",
        "overview",
      ]) {
        await preset.selectOption(view);
        await capture(view);
      }
      // The catalogue look is decoration. The measured model under it must stay
      // reachable from the same viewpoint, and carries every check below.
      const look = dialog.locator('[data-layer="look"]');
      await expect(look).toBeChecked();
      await look.uncheck();
      await capture("coordination", "overview");
      expect(cameras.coordination).toEqual(cameras.overview);
      {
        if (hand.startsWith("muji")) {
          const view = scene.parking_side as string;
          await preset.selectOption(view);
          expect(await settle(view)).toEqual(cameras[view]);
          await stableFrame();
          // Project each pane centre, then exercise the web viewer's own raycast.
          // A second, uncut wall hiding a valid window must fail this check.
          const pose = cameras[view]!;
          const [w, h] = pose.viewport;
          const projection = lens(pose);
          const fixed = (canvas as CanvasDataDTO).floors[0]!.openings.filter(
            (op) => op.opening_subtype === "fixed",
          );
          expect(fixed).toHaveLength(3);
          for (const opening of fixed) {
            const pane = (scene as Scene).element_ranges!.glass!.find(
              (range) => range.id === opening.opening_id,
            )!;
            expect(pane.category).toBe("window");
            const point = new Box3()
              .setFromArray(
                scene.surfaces.glass.slice(
                  9 * pane.start,
                  9 * (pane.start + pane.count),
                ),
              )
              .getCenter(new Vector3())
              .project(projection);
            await surface.click({
              position: {
                x: ((1 + point.x) * w) / 2,
                y: ((1 - point.y) * h) / 2,
              },
            });
            // The note prints the drawing code. The exact part is on the element.
            const note = dialog.locator(".bim-note");
            await expect(note).toHaveAttribute(
              "data-element",
              opening.opening_id,
              { timeout: 5000 },
            );
            await expect(note).toContainText(/หน้าต่าง W\d+/);
            picks.push({
              id: opening.opening_id,
              wall: opening.wall_segment_id,
            });
          }
          expect(picks).toHaveLength(3);
          await dialog.getByRole("button", { name: "กลับมุมเริ่มต้น" }).click();
          await preset.selectOption("overview");
          await settle("overview");
          await stableFrame();
        }
      }
      await dialog.locator('[data-layer="roof"]').uncheck();
      await capture("roof-off", "overview");
      expect(cameras["roof-off"]).toEqual(cameras.overview);
      expect(new Set(Object.values(shots)).size).toBe(
        Object.keys(shots).length,
      );
      await dialog.locator('[data-mode="cutaway"]').click();
      await capture("cutaway", "overview");
      expect(cameras.cutaway).toEqual(cameras.overview);
      expect(shots.cutaway).not.toBe(shots["roof-off"]);
      await dialog.locator('[data-layer="sanitary"]').check();
      await capture("sanitary", "overview");
      const study = dialog.getByRole("combobox", { name: "ท่อน้ำร้อนร่าง" });
      await expect(study).toHaveValue("");
      for (const arrangement of ["multipoint", "central"]) {
        await study.selectOption(arrangement);
        await capture("hot-" + arrangement, "overview");
      }
      await study.selectOption("");
      await stableFrame(shots.sanitary);
      const pipes = dialog.getByRole("combobox", { name: "เลือกท่อในบ้าน" });
      const housePipes = (scene as Scene).layers.xyz;
      await expect(pipes.locator("option")).toHaveCount(housePipes.length + 1);
      // The text of every option, not only the ones an open list shows.
      const pipeLabels = await pipes.locator("option").allTextContents();
      expect(pipeLabels.slice(1)).toEqual(
        housePipes.map((pipe) => `${pipe.mark ?? pipe.id} · DN ${pipe.dn_mm}`),
      );
      await pipes.selectOption(housePipes[0]!.id);
      await expect(dialog.locator(".bim-note")).toContainText(
        housePipes[0]!.id,
      );
      await expect(dialog.getByTestId("pipe-source")).toContainText("BOQ-SAN");
      await capture("sanitary-pipe", "overview");
      await pipes.selectOption("");
      await stableFrame(shots.sanitary);
      const storey = dialog.getByRole("combobox", {
        name: "ชั้นสำหรับตัดและแปลน",
      });
      const inset = dialog.getByTestId("bim-inset");
      for (const floor of (scene as Scene).storeys) {
        await storey.selectOption(floor.id);
        const expected = (scene as Scene).layers.fixtures.filter(
          (fixture) => fixture.floor_id === floor.id,
        );
        const layers = (scene as Scene).layers;
        const routes = [
          ...layers.xyz,
          ...layers.xy,
          ...(layers.site_routes ?? []),
        ].filter(
          (route) => route.floor_id === floor.id && route.points.length > 1,
        );
        const paths = inset.locator("svg polyline");
        await expect(paths).toHaveCount(routes.length);
        const drawn = await paths.evaluateAll((lines) =>
          lines.map((line) => line.getAttribute("points")).sort(),
        );
        expect(drawn).toEqual(
          routes
            .map((r) => r.points.map(([x, y]) => [x, y].join(",")).join(" "))
            .sort(),
        );
        const tags = inset.locator("svg rect title");
        await expect(tags).toHaveCount(expected.length);
        const titles = await tags.allTextContents();
        for (const fixture of expected) {
          expect(fixture.tag).toBeTruthy();
          expect(titles.some((text) => text.startsWith(fixture.tag!))).toBe(
            true,
          );
          if (fixture.clearances?.wet_zone_review) {
            expect(
              titles.some(
                (text) =>
                  text.startsWith(fixture.tag!) &&
                  text.includes("ทบทวนโซนเปียก"),
              ),
            ).toBe(true);
          }
        }
        await capturePlan("sanitary-floor-" + floor.floor_number);
      }
      await dialog.locator('[data-layer="sanitary"]').uncheck();
      await dialog.locator('[data-mode="down"]').click();
      const route = dialog.getByRole("combobox", { name: "เลือกช่วงท่อ" });
      for (const key of ["conduits", "site", "communication"] as const) {
        const toggle = dialog.locator(`[data-layer="${key}"]`);
        await toggle.check();
        const { layers } = scene as Scene;
        const rows = {
          conduits: layers.conduits!,
          site: layers.site_routes!,
          communication: layers.communication_routes!,
        }[key];
        expect(rows.length).toBeGreaterThan(0);
        await expect(route.locator("option")).toHaveCount(rows.length + 1);
        await capture(key, "overview");
        const row =
          rows.find((r) => r.id === "SW-04" || r.from.includes("ER-1")) ??
          rows[0]!;
        await route.selectOption(row.id);
        await expect(dialog.locator(".bim-note")).toContainText(row.id);
        await expect(dialog.getByTestId("route-ends")).toContainText(
          row.points[0]!.map((v) => v.toFixed(3)).join(", "),
        );
        await toggle.uncheck();
        await expect(route).toHaveCount(0);
      }
      // Q20: footings and pedestals share one layer switch. Click real pixels
      // of both, then the empty background, then the footing while it is hidden.
      // The first runs cover both houses and both sides. Swaps add only time.
      const structure: { id: string; note: string; view: string }[] = [];
      if (!/swap|back/.test(hand)) {
        const source = scene as Scene;
        const note = dialog.locator(".bim-note");
        const switchLayer = dialog.locator('[data-layer="foundation"]');
        await switchLayer.check();
        const model = buildModel(source);
        applyView(model, {
          wall: "down",
          section: false,
          cut: 0,
          level: source.storeys[0]!.elevation_m,
          roof: false,
          power: false,
          lighting: false,
          sanitary: false,
          foundation: true,
        });
        model.updateMatrixWorld(true);
        const seen = model.children.filter((part) => part.visible);
        const pads = new Set(source.foundations.map((f) => f.code));
        const kinds = {
          pedestal: source.pedestals.filter((p) => pads.has(p.footing_code)),
          footing: source.foundations,
        };
        // A pixel counts when the part is in front there and just around it.
        const findPixel = (ids: string[], pose: Pose) => {
          const [w, h] = pose.viewport;
          const camera = lens(pose);
          const ray = new Raycaster();
          const front = (x: number, y: number) => {
            ray.setFromCamera(
              new Vector2((2 * x) / w - 1, 1 - (2 * y) / h),
              camera,
            );
            return ray.intersectObjects(seen, false)[0]?.object.name;
          };
          for (const id of ids) {
            const part = model.getObjectByName(id) as Mesh;
            const { min, max } = new Box3().setFromObject(part);
            for (const fx of [0, 0.5, 1])
              for (const fy of [0, 0.5, 1])
                for (const fz of [0.25, 0.5, 0.75]) {
                  const point = new Vector3(
                    min.x + (max.x - min.x) * fx,
                    min.y + (max.y - min.y) * fy,
                    min.z + (max.z - min.z) * fz,
                  ).project(camera);
                  const x = Math.round(((1 + point.x) * w) / 2);
                  const y = Math.round(((1 - point.y) * h) / 2);
                  // The note covers the top of the canvas.
                  if (x < 8 || y < 90 || x > w - 8 || y > h - 8) continue;
                  const around = [
                    [0, 0],
                    [-3, 0],
                    [3, 0],
                    [0, -3],
                    [0, 3],
                  ];
                  if (around.every(([a, b]) => front(x + a!, y + b!) === id))
                    return { id, position: { x, y } };
                }
          }
          return null;
        };
        const pickKind = async (kind: keyof typeof kinds) => {
          for (const view of ["overview", "front", "low"]) {
            await preset.selectOption(view);
            const pose = (await settle(view)) as Pose;
            const spot = findPixel(
              kinds[kind].map((part) => part.id),
              pose,
            );
            if (!spot) continue;
            await surface.click({ position: spot.position });
            await expect(note).toHaveAttribute("data-element", spot.id, {
              timeout: 5000,
            });
            const mark = source.part_marks![spot.id]!.mark;
            const text = (await note.textContent())!;
            structure.push({ id: spot.id, note: text, view });
            return { ...spot, mark, text, pose };
          }
          throw new Error("No visible " + kind + " in " + hand);
        };
        const pedestal = await pickKind("pedestal");
        const host = kinds.pedestal.find((p) => p.id === pedestal.id)!;
        expect(pedestal.text).toContain(
          "ตอม่อ " + pedestal.mark + " · ตั้งบน " + host.footing_code,
        );
        expect(pedestal.text).not.toContain("ฐานราก");
        // Nothing of the model, shown or hidden, lies behind this corner.
        const [w, h] = pedestal.pose.viewport;
        const ray = new Raycaster();
        const corner = [
          { x: w - 10, y: 10 },
          { x: w - 10, y: h - 10 },
          { x: 10, y: h - 10 },
        ].find(({ x, y }) => {
          ray.setFromCamera(
            new Vector2((2 * x) / w - 1, 1 - (2 * y) / h),
            lens(pedestal.pose),
          );
          return !ray.intersectObjects(model.children, false).length;
        });
        expect(corner).toBeDefined();
        await surface.click({ position: corner! });
        await expect(note).not.toHaveAttribute("data-element", /./, {
          timeout: 5000,
        });
        const footing = await pickKind("footing");
        expect(footing.text).toContain("ฐานราก " + footing.mark);
        expect(footing.text).not.toContain("ตอม่อ");
        await switchLayer.uncheck();
        await surface.click({ position: footing.position });
        await expect(note).not.toHaveAttribute("data-element", footing.id, {
          timeout: 5000,
        });
        disposeModel(model);
      }
      // The exploded view: apart and back, by storey, element and system.
      const exploded: Record<string, unknown> = {};
      // Every version, swapped rooms included, sends each storey's walls and the
      // same roof area as its own BOQ budget.
      const budget = JSON.parse(
        await readFile(
          join(input, dirname(paths[0]!), `budget-${hand}.json`),
          "utf8",
        ),
      ) as { run: string; items: { ref: string; quantity: number }[] };
      expect(budget.run).toBe(run);
      const sent = (scene as Scene).takeoff!.lines;
      const sum = (rows: { quantity: number }[]) =>
        rows.reduce((total, row) => total + row.quantity, 0);
      const roof = sum(sent.filter((l) => l.section === "roof_covering"));
      expect(roof).toBeGreaterThan(0);
      expect(roof).toBeCloseTo(
        sum(budget.items.filter((i) => i.ref.startsWith("finish.roof."))),
        2,
      );
      expect(
        sent
          .filter((l) => l.section === "wall_volume" && l.quantity > 0)
          .map((l) => l.floor_id)
          .sort(),
      ).toEqual((scene as Scene).storeys.map((f) => f.id).sort());
      exploded.roof_m2 = roof;
      if (!explodes) {
        // Without pictures: the parts of this version move the same way, and a
        // ray on every moved part still finds its own ID.
        const measured = buildModel(scene as Scene);
        const copy = buildExploded(scene as Scene, measured);
        const top = copy.floors.at(-1)!.id;
        const ray = new Raycaster();
        for (const mode of ["floor", "element", "systems"] as const) {
          applyExplode(copy, {
            mode,
            amount: 1,
            groups: new Set(partGroups),
            floor: "",
            wall: "up",
            section: false,
            cut: 0,
            neutral: false,
          });
          copy.root.updateMatrixWorld(true);
          for (const { position, userData } of copy.meshes) {
            const { group, floor } = userData;
            if (mode === "systems") {
              const side =
                group === "electrical" || group === "water"
                  ? 1
                  : group === "communication" || group === "drain"
                    ? -1
                    : 0;
              if (side) expect(Math.sign(position.x)).toBe(side);
              if (!systemGroups.includes(group))
                expect(position.length()).toBe(0);
            } else {
              if (group !== "outside" && !systemGroups.includes(group))
                expect([position.x, position.y]).toEqual([0, 0]);
              if (group === "base") expect(position.z).toBeLessThan(0);
              if (group === "roof") expect(position.z).toBeGreaterThan(0);
              if (mode === "floor" && group === "wall" && floor === top)
                expect(position.z > 0).toBe(copy.floors.length > 1);
            }
          }
          const missed = copy.parts.filter((part) =>
            part.pieces.every(({ mesh, start, count }) => {
              const a = mesh.geometry.getAttribute("position").array;
              // The largest face, so that a sliver does not decide.
              let best = 0;
              const spot = new Vector3();
              const normal = new Vector3();
              for (let i = start; i < start + count; i++) {
                const [p, q, r] = [0, 3, 6].map((j) =>
                  new Vector3().fromArray(a, i * 9 + j),
                ) as [Vector3, Vector3, Vector3];
                const n = q.clone().sub(p).cross(r.clone().sub(p));
                if (n.length() <= best) continue;
                best = n.length();
                normal.copy(n).normalize();
                spot.copy(p).add(q).add(r).divideScalar(3);
              }
              if (!best) return true;
              spot.add(mesh.position);
              ray.set(
                spot.clone().addScaledVector(normal, 1e-3),
                normal.clone().negate(),
              );
              return !ray
                .intersectObject(mesh, false)
                .filter((h) => h.distance < 2e-3)
                .some((h) => resolvePickedElement(h)?.id === part.id);
            }),
          );
          expect(missed.map((p) => p.id)).toEqual([]);
        }
        exploded.withoutPictures = copy.parts.length;
        disposeExploded(copy);
        disposeModel(measured);
      } else {
        const source = scene as Scene;
        const cost = async () => ({
          draws: Number(await surface.getAttribute("data-draws")),
          geometries: Number(await surface.getAttribute("data-geometries")),
        });
        await dialog.locator('[data-mode="up"]').click();
        // Start from the finished house, as a visitor does.
        await look.check();
        // Fiber frees the ground plane of the measured model when idle, and the
        // counts are written per frame. Draw another view first, so that they
        // no longer include it.
        await preset.selectOption("front");
        await settle("front");
        await stableFrame();
        await preset.selectOption("overview");
        await settle("overview");
        // What decides the picture: the camera with its window, the shift of the
        // parts, and every label with its place and words.
        const facts = async () => ({
          camera: JSON.parse((await surface.getAttribute("data-camera"))!),
          explode: await surface.getAttribute("data-explode"),
          labels: await dialog
            .locator(".bim-labels")
            .evaluateAll((all) => all.map((svg) => svg.innerHTML)),
        });
        const drawing = () =>
          surface.evaluate((node) =>
            (node as HTMLCanvasElement).toDataURL("image/png").slice(22),
          );
        // Keep both pictures and a map of the pixels that differ visibly, and
        // return their share.
        const changed = async (name: string, a: string, b: string) => {
          const { share, map } = await page.evaluate(
            async (pair) => {
              const [p, q] = await Promise.all(
                pair.map(async (data) => {
                  const image = new Image();
                  image.src = "data:image/png;base64," + data;
                  await image.decode();
                  const copy = document.createElement("canvas");
                  copy.width = image.width;
                  copy.height = image.height;
                  const ctx = copy.getContext("2d")!;
                  ctx.drawImage(image, 0, 0);
                  return ctx.getImageData(0, 0, copy.width, copy.height);
                }),
              );
              if (p!.width !== q!.width || p!.height !== q!.height)
                return { share: 1, map: "" };
              let count = 0;
              const seen = new ImageData(p!.width, p!.height);
              for (let i = 0; i < p!.data.length; i += 4) {
                const off = [0, 1, 2, 3].some(
                  (j) => Math.abs(p!.data[i + j]! - q!.data[i + j]!) > 8,
                );
                if (off) count++;
                seen.data.set(off ? [220, 0, 0, 255] : [255, 255, 255, 255], i);
              }
              const sheet = document.createElement("canvas");
              sheet.width = p!.width;
              sheet.height = p!.height;
              sheet.getContext("2d")!.putImageData(seen, 0, 0);
              return {
                share: (count * 4) / p!.data.length,
                map: sheet.toDataURL("image/png").slice(22),
              };
            },
            [a, b],
          );
          for (const [part, data] of [
            ["before", a],
            ["after", b],
            ["diff", map],
          ] as const)
            await writeFile(
              join(output, ["compare", name, hand, part].join("-") + ".png"),
              Buffer.from(data, "base64"),
            );
          return share;
        };
        const { png: assembled } = await stableFrame();
        const assembledFacts = await facts();
        exploded.before = await cost();
        const toggle = dialog.getByRole("button", { name: "แยกชิ้นงาน" });
        await toggle.click();
        const panel = dialog.getByRole("complementary", { name: "แยกชิ้นงาน" });
        const slider = panel.getByRole("slider", { name: "ระยะแยก" });
        const boxes = () =>
          dialog.locator(".bim-labels g rect").evaluateAll((rects) =>
            rects.map((r) => {
              const { left, right, top, bottom } = r.getBoundingClientRect();
              return { left, right, top, bottom };
            }),
          );
        const checkLabels = async () => {
          const rects = await boxes();
          expect(rects.length).toBeGreaterThan(4);
          for (const [i, a] of rects.entries())
            for (const b of rects.slice(i + 1))
              expect(
                a.right <= b.left ||
                  b.right <= a.left ||
                  a.bottom <= b.top ||
                  b.bottom <= a.top,
              ).toBe(true);
        };
        await capture("explode-floor", "overview");
        await checkLabels();
        exploded.floor = await cost();
        await slider.fill("0");
        await expect(surface).toHaveAttribute("data-explode", "floor:0");
        const { hash: together } = await stableFrame();
        await slider.fill("50");
        await capture("explode-50", "overview");
        await slider.fill("100");
        await stableFrame(shots["explode-floor"]);
        await panel.getByRole("button", { name: "ประกอบกลับ" }).click();
        await stableFrame(together);
        await slider.fill("100");
        await panel.locator('[data-explode-mode="element"]').click();
        await capture("explode-element", "overview");
        await checkLabels();
        // Click a real pixel of a moved part, then read the same part in the list.
        const measured = buildModel(source);
        const copy = buildExploded(source, measured);
        applyExplode(copy, {
          mode: "element",
          amount: 1,
          groups: new Set(partGroups.filter((g) => !systemGroups.includes(g))),
          floor: "",
          wall: "up",
          section: false,
          cut: 0,
          neutral: false,
        });
        copy.root.updateMatrixWorld(true);
        const shown = copy.meshes.filter((m) => m.visible);
        const pose = cameras["explode-element"] as Pose;
        const [w, h] = pose.viewport;
        const eye = lens(pose);
        const ray = new Raycaster();
        const target = copy.parts
          .filter((p) => p.group === "column" || p.group === "wall")
          .flatMap((p) =>
            p.pieces.map(({ mesh, start, count }) => {
              const a = mesh.geometry.getAttribute("position").array;
              const at = (start + Math.floor(count / 2)) * 9;
              const spot = [0, 1, 2].reduce(
                (sum, i) => sum.add(new Vector3().fromArray(a, at + i * 3)),
                new Vector3(),
              );
              spot.divideScalar(3).add(mesh.position).project(eye);
              return { id: p.id, spot };
            }),
          )
          .find(({ id, spot }) => {
            const x = ((1 + spot.x) * w) / 2;
            const y = ((1 - spot.y) * h) / 2;
            if (x < 8 || y < 90 || x > w - 8 || y > h - 8) return false;
            return [
              [0, 0],
              [-2, 0],
              [2, 0],
              [0, -2],
              [0, 2],
            ].every(([a, b]) => {
              ray.setFromCamera(
                new Vector2((2 * (x + a!)) / w - 1, 1 - (2 * (y + b!)) / h),
                eye,
              );
              const face = ray.intersectObjects(shown, false)[0];
              const { elementRanges } = (face?.object.userData ?? {
                elementRanges: [],
              }) as (typeof shown)[number]["userData"];
              return elementRanges.some(
                (r) =>
                  r.id === id &&
                  face!.faceIndex! >= r.start &&
                  face!.faceIndex! < r.start + r.count,
              );
            });
          });
        expect(target).toBeDefined();
        const codes = panel.getByRole("combobox", { name: "รหัสชิ้นงาน" });
        const chosen = dialog.locator(".bim-note");
        await surface.click({
          position: {
            x: ((1 + target!.spot.x) * w) / 2,
            y: ((1 - target!.spot.y) * h) / 2,
          },
        });
        await expect(chosen).toHaveAttribute("data-element", target!.id);
        await expect(codes).toHaveValue(target!.id);
        // And from the list to the model.
        const pad = source.foundations[0]!;
        await panel
          .getByRole("combobox", { name: "หมวดของชิ้นงาน" })
          .selectOption("base");
        await codes.selectOption(pad.id);
        await expect(chosen).toHaveAttribute("data-element", pad.id);
        await expect(chosen).toContainText("ฐานราก " + pad.code);
        await expect(chosen).toContainText("ลบ.ม.");
        await stableFrame();
        await codes.selectOption("");
        await stableFrame(shots["explode-element"]);
        exploded.picked = [target!.id, pad.id];
        exploded.parts = copy.parts.length;
        disposeExploded(copy);
        disposeModel(measured);
        if (source.storeys.length > 1) {
          const only = panel.getByRole("combobox", { name: "ชั้นที่แสดง" });
          await only.selectOption(source.storeys[0]!.id);
          await capture("explode-one-floor", "overview");
          await only.selectOption("");
          await stableFrame(shots["explode-element"]);
        }
        await panel.locator('[data-explode-mode="systems"]').click();
        await capture("explode-systems", "overview");
        exploded.systems = await cost();
        // Every segment of every route would be more than a thousand calls.
        expect((exploded.systems as { draws: number }).draws).toBeLessThan(200);
        await expect(panel.getByTestId("explode-quantities")).toContainText(
          /ผนังถอดจากแบบ [\d,.]+ ลบ\.ม\..*หลังคาถอดจากแบบ [\d,.]+ ตร\.ม\./,
        );
        const saving = page.waitForEvent("download");
        await panel.getByRole("button", { name: "บันทึกภาพ" }).click();
        const saved = await saving;
        expect(saved.suggestedFilename()).toContain(run);
        const picture = join(output, hand + "-explode-saved.png");
        await saved.saveAs(picture);
        shots["explode-saved"] = createHash("sha256")
          .update(await readFile(picture))
          .digest("hex");
        await panel.getByRole("button", { name: "ผนัง X-Ray" }).click();
        await capture("explode-xray", "overview");
        await panel.getByRole("button", { name: "ผนัง เต็ม" }).click();
        await panel.locator('[data-explode-mode="floor"]').click();
        const { png: wide } = await stableFrame(shots["explode-floor"]);
        const wideFacts = await facts();
        const wideDrawing = await drawing();
        // A phone: the tools fold away, and nothing is wider than the screen.
        await page.setViewportSize({ width: 390, height: 844 });
        await expect
          .poll(async () => (await settle("overview")).viewport[0])
          .toBeLessThan(390);
        const small = (await settle("overview")).viewport[1] as number;
        await dialog.getByRole("button", { name: "แผงเครื่องมือ" }).click();
        await expect(panel).toBeHidden();
        await expect
          .poll(async () => (await settle("overview")).viewport[1])
          .toBeGreaterThan(small);
        await capture("explode-390", "overview");
        await checkLabels();
        expect(
          await dialog.evaluate((node) => node.scrollWidth - node.clientWidth),
        ).toBeLessThanOrEqual(0);
        await dialog.getByRole("button", { name: "แผงเครื่องมือ" }).click();
        await expect(panel).toBeVisible();
        await page.setViewportSize({ width: 1536, height: 860 });
        // A new window size may smooth text and edges differently, so compare the
        // exact values behind the picture, and the picture itself within 0.5%.
        await expect.poll(facts).toEqual(wideFacts);
        const { png: again } = await stableFrame();
        expect(await facts()).toEqual(wideFacts);
        exploded.resized = {
          picture: await changed(
            "resized",
            wide.toString("base64"),
            again.toString("base64"),
          ),
          model: await changed("model", wideDrawing, await drawing()),
        };
        console.log(hand, "after resizing", JSON.stringify(exploded.resized));
        const resized = exploded.resized as { picture: number; model: number };
        // The model has no text. Only single edge pixels may differ there.
        expect.soft(resized.model).toBeLessThan(0.001);
        expect.soft(resized.picture).toBeLessThan(0.005);
        // Closing brings back the same house and leaves no copy behind.
        await toggle.click();
        await settle("overview");
        await expect.poll(facts).toEqual(assembledFacts);
        const { png: closed } = await stableFrame();
        exploded.closed = await changed(
          "closed",
          assembled.toString("base64"),
          closed.toString("base64"),
        );
        console.log(hand, "after closing", exploded.closed);
        expect.soft(exploded.closed).toBeLessThan(0.001);
        exploded.after = await cost();
        expect(exploded.after).toEqual(exploded.before);
      }
      expect(new Set(Object.values(shots)).size).toBe(
        Object.keys(shots).length,
      );
      // The documents page must accept the issued CAD package and list every plan in it.
      const listed = await page.evaluate(
        async ([project_id, design_run_id]) => {
          const source = "/src/components/DocumentPreviewModal.tsx";
          const { readDxfZipPreview } = await import(source);
          const file = await fetch("/api/v1/issued-cad.zip");
          const found = await readDxfZipPreview(await file.blob(), {
            export: null,
            sourceContext: { project_id, design_run_id },
          });
          return {
            disciplines: found.disciplines.length as number,
            integrity: found.archiveIntegrityStatus as string,
            systems: (
              found.systems as { fileName: string; items: string[] }[]
            ).map(({ fileName, items }) => ({ fileName, items })),
          };
        },
        [project, run],
      );
      expect(listed.disciplines).toBeGreaterThanOrEqual(4);
      expect(listed.integrity).toBe("complete_payload_hashes");
      expect(listed.systems.map((row) => row.fileName).sort()).toEqual(
        [
          "P-SITE.dxf",
          "M-COOLING.dxf",
          ...scene.storeys.map(
            (floor: { floor_number: number }) =>
              `E-NETWORK-F${floor.floor_number}.dxf`,
          ),
        ].sort(),
      );
      const drawn = listed.systems.flatMap((row) =>
        row.fileName.startsWith("E-NETWORK") ? row.items : [],
      );
      expect(drawn).toEqual(
        expect.arrayContaining(
          scene.layers.communication_points.map(
            (row: { id: string }) => row.id,
          ),
        ),
      );
      await expect(surface).toHaveCount(1);
      expect(errors).toEqual([]);
      await writeFile(
        join(output, hand + ".json"),
        JSON.stringify(
          {
            source,
            workflow,
            attempt,
            project,
            run,
            spec: scene.lineage.spec_id,
            hand,
            picks,
            structure,
            exploded,
            restored,
            cameras,
            response_sha256: createHash("sha256").update(file).digest("hex"),
            shots: { ...plans, ...shots },
          },
          null,
          2,
        ),
      );
    });
  }
}
