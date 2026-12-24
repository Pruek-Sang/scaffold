"use strict";

// The browser uses the deployed application's own authentication, Canvas and Viewer.
// The supplied responses are reference data only. Never intercept browser traffic.
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { mkdir, readFile, writeFile } = require("node:fs/promises");
const { join } = require("node:path");
const { isDeepStrictEqual } = require("node:util");
const { chromium, expect: baseExpect } = require("@playwright/test");
const { Box3, PerspectiveCamera, Vector3 } = require("three");
const expect = baseExpect.configure({ timeout: 30000 });
const { env } = process;
const WEB = "https://scaffold-web-portal-rc5mtgajza-as.a.run.app";
const API = "https://scaffold-gateway-rc5mtgajza-as.a.run.app";
const OUT = process.argv[3];
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
const sha = data => createHash("sha256").update(data).digest("hex");
const painted = () => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));

async function login(page) {
  await page.goto(WEB + "/login", { waitUntil: "domcontentloaded" });
  const email = page.locator('input[type="email"]');
  await expect(email).toBeVisible({ timeout: 60000 });
  assert.equal(new URL(page.url()).origin, WEB);
  await email.fill("e2e-live@scaffold-ci.example.com");
  await page.locator('input[type="password"]').fill(env.SMOKE_SEED_PASSWORD);
  const [response] = await Promise.all([
    page.waitForResponse(r => r.url() === API + "/api/v1/auth/login" && r.request().method() === "POST"),
    page.locator('button[type="submit"]').click(),
  ]);
  assert.equal(response.status(), 200);
  await expect(page.getByText("E2E Live Test").first()).toBeVisible();
}

async function observe(page, path, action) {
  const [response] = await Promise.all([
    page.waitForResponse(r => r.url() === API + path && r.request().method() === "GET" && r.status() === 200,
      { timeout: 90000 }),
    action(),
  ]);
  assert.equal(new URL(page.url()).origin, WEB);
  return response.json();
}

async function capturePlans(page, row, evidence) {
  const { project, run, spec, case: name } = row;
  const query = "?run_id=" + run;
  const canvas = await observe(page, "/api/v1/projects/" + project + "/canvas-data" + query,
    () => page.goto(WEB + "/projects/" + project + "/canvas" + query, { waitUntil: "domcontentloaded" }));
  evidence.stage = "plan-lineage";
  assert.equal(canvas.project_id, project);
  assert.equal(canvas.run_id, run);
  assert.equal(canvas.spec_version, row.canvas.spec_version);
  assert.equal(canvas.floors.length, name.startsWith("hip") ? 2 : 1);
  assert.equal(canvas.floors.length, row.canvas.floors.length);
  await expect(page.getByTestId("room-swap-panel")).toBeVisible();
  const plan = page.getByTestId("canvas-viewport-fill");
  for (const [index, floor] of canvas.floors.entries()) {
    evidence.stage = "plan-floor-" + (index + 1);
    const reference = row.canvas.floors[index];
    assert.equal(floor.floor_id, reference.floor_id);
    assert(floor.rooms.length && floor.wall_segments.length && floor.openings.length);
    for (const [kind, id] of [["rooms", "room_id"], ["wall_segments", "wall_segment_id"], ["openings", "opening_id"]]) {
      const sorted = items => [...items].sort((a, b) => a[id].localeCompare(b[id]));
      assert(isDeepStrictEqual(sorted(floor[kind]), sorted(reference[kind])));
    }
    for (const room of floor.rooms) {
      assert.equal(room.source_spec_id, spec);
      assert.equal(room.design_run_id, run);
      assert(room.room_code && [room.x, room.y, room.width, room.length].every(Number.isFinite));
    }
    const tab = page.getByTestId("canvas-floor-tab-" + index);
    if (index) await tab.click();
    await expect(tab).toHaveAttribute("aria-selected", "true");
    for (const [key, value] of Object.entries({
      "floor-id": floor.floor_id,
      "architectural-detail": "rendered",
      "wall-count": floor.wall_segments.length,
      "opening-count": floor.openings.length,
      "complete-room-count": floor.rooms.length,
      "invalid-opening-count": 0,
      "layout-variant": floor.layout_variant,
    })) await expect(plan).toHaveAttribute("data-" + key, String(value));
    await expect(plan.locator(".konvajs-content canvas").first()).toBeVisible();
    await page.evaluate(painted);
    const shot = index ? "plan-2d-floor-" + (index + 1) : "plan-2d";
    const png = await page.screenshot({ path: join(OUT, name + "-" + shot + ".png") });
    evidence.shots[shot] = sha(png);
    evidence.floors.push({ rooms: floor.rooms.length, walls: floor.wall_segments.length,
      openings: floor.openings.length, room_sha256: sha(JSON.stringify(floor.rooms)) });
  }
  return canvas;
}

async function pickWindows(surface, dialog, pose, canvas, scene, picks) {
  const [w, h] = pose.viewport;
  const projection = new PerspectiveCamera(pose.fov, w / h, 0.03, 2000);
  projection.position.fromArray(pose.position);
  projection.up.set(0, 0, 1);
  projection.lookAt(new Vector3().fromArray(pose.target));
  projection.updateMatrixWorld();
  const fixed = canvas.floors[0].openings.filter(op => op.opening_subtype === "fixed");
  assert.equal(fixed.length, 3);
  assert.equal(new Set(fixed.map(op => op.opening_id)).size, 3);
  for (const opening of fixed) {
    const pane = scene.element_ranges.glass.find(range => range.id === opening.opening_id);
    assert.equal(pane.category, "window");
    const point = new Box3().setFromArray(scene.surfaces.glass.slice(
      9 * pane.start, 9 * (pane.start + pane.count))).getCenter(new Vector3()).project(projection);
    await surface.click({ position: { x: (1 + point.x) * w / 2, y: (1 - point.y) * h / 2 } });
    await expect(dialog.locator(".bim-note")).toHaveAttribute("data-element", opening.opening_id);
    picks.push({ id: opening.opening_id, wall: opening.wall_segment_id });
  }
}

async function captureViewer(page, row, canvas, evidence) {
  const { project, run, spec, case: name } = row;
  const { cameras, shots, picks } = evidence;
  evidence.stage = "open-viewer";
  const scene = await observe(page, "/api/v1/projects/" + project + "/design-runs/" + run + "/bim/scene.json",
    () => page.getByRole("button", { name: "ตรวจแบบ 3 มิติ", exact: true }).click());
  evidence.stage = "scene-lineage";
  assert.equal(scene.project_id, project);
  assert.equal(scene.lineage.design_run_id, run);
  assert.equal(scene.lineage.spec_id, spec);
  assert.equal(scene.parking_side, name.split("-")[1]);
  for (const key of ["archetype_id", "surfaces", "element_ranges", "layers"]) {
    assert(isDeepStrictEqual(scene[key], row.scene[key]));
  }
  const dialog = page.getByRole("dialog", { name: "ตรวจแบบ 3 มิติ" });
  const surface = dialog.getByTestId("bim-stage").locator("canvas");
  await expect(surface).toHaveCount(1);
  await expect(surface).toBeVisible();
  await expect(dialog).toContainText(run.slice(0, 8).toUpperCase());
  const original = await surface.elementHandle();
  async function settle(view) {
    await expect(surface).toHaveCount(1);
    assert(await surface.evaluate((node, first) => node === first, original));
    await expect(surface).toHaveAttribute("data-camera", new RegExp('"view":"' + view + '"'));
    await page.evaluate(painted);
    return JSON.parse(await surface.getAttribute("data-camera"));
  }
  let previous = "";
  async function stableFrame(expected) {
    let last = "", png;
    await expect.poll(async () => {
      png = await surface.screenshot({ timeout: 10000 });
      const hash = sha(png);
      const stable = hash === last && hash !== previous;
      last = hash;
      return stable && (!expected || hash === expected);
    }, { timeout: 30000, intervals: [100, 200, 400] }).toBe(true);
    previous = last;
    return png;
  }
  async function capture(shot, view = shot) {
    evidence.stage = shot;
    cameras[shot] = await settle(view);
    const png = await stableFrame();
    assert(png.length > 12000);
    await writeFile(join(OUT, name + "-" + shot + ".png"), png);
    shots[shot] = sha(png);
  }
  await capture("cover");
  assert.equal(cameras.cover.position[0] < cameras.cover.target[0], name.endsWith("-left"));
  const neutral = dialog.locator('[data-layer="neutral"]');
  await expect(neutral).not.toBeChecked();
  await neutral.check();
  await capture("neutral", "cover");
  assert.deepEqual(cameras.neutral, cameras.cover);
  evidence.stage = "restore-cover";
  await neutral.uncheck();
  assert.deepEqual(await settle("cover"), cameras.cover);
  evidence.restored = sha(await stableFrame(shots.cover));
  assert.deepEqual(await settle("cover"), cameras.cover);
  const preset = dialog.getByRole("combobox", { name: "มุมกล้อง" });
  for (const view of ["front", "left", "rear", "right", "low", "frontLeft", "frontRight",
    "rearLeft", "rearRight", "top", "overview"]) {
    evidence.stage = "select-" + view;
    await preset.selectOption(view);
    await capture(view);
  }

  // Only the coordination model supplies measured glass for these raycasts.
  const look = dialog.locator('[data-layer="look"]');
  await expect(look).toBeChecked();
  await look.uncheck();
  await capture("coordination", "overview");
  assert.deepEqual(cameras.coordination, cameras.overview);
  if (name.startsWith("muji")) {
    evidence.stage = "window-picks";
    const view = scene.parking_side;
    await preset.selectOption(view);
    assert.deepEqual(await settle(view), cameras[view]);
    await stableFrame();
    await pickWindows(surface, dialog, cameras[view], canvas, scene, picks);
    await dialog.getByRole("button", { name: "กลับมุมเริ่มต้น" }).click();
    await preset.selectOption("overview");
    await settle("overview");
    await stableFrame();
  }
  await dialog.locator('[data-layer="roof"]').uncheck();
  await capture("roof-off", "overview");
  assert.deepEqual(cameras["roof-off"], cameras.overview);
  await dialog.locator('[data-mode="cutaway"]').click();
  await capture("cutaway", "overview");
  assert.deepEqual(cameras.cutaway, cameras.overview);
  const count = name.startsWith("muji") ? 17 : 18;
  assert.equal(Object.keys(shots).length, count);
  assert.equal(new Set(Object.values(shots)).size, count);
}

async function main() {
  assert.equal(env.GITHUB_ACTIONS, "true");
  assert.equal(env.RUNNER_ENVIRONMENT, "github-hosted");
  assert.equal(env.GITHUB_EVENT_NAME, "workflow_dispatch");
  assert.equal(env.GITHUB_JOB, "production");
  assert.equal(env.GITHUB_REPOSITORY, "Pruek-Sang/scaffold");
  assert.equal(env.GITHUB_REF, "refs/heads/main");
  assert.equal(env.GITHUB_WORKFLOW_REF, env.GITHUB_REPOSITORY + "/.github/workflows/parity.yml@refs/heads/main");
  assert.equal(env.LIVE_FRONTEND_URL, WEB);
  assert(env.SMOKE_SEED_PASSWORD);
  const rows = JSON.parse(await readFile(process.argv[2], "utf8"));
  // Keep earlier evidence when the API refuses promotion. The caller owns 3/3 completeness.
  assert(Array.isArray(rows) && rows.length > 0 && rows.length <= 3);
  assert.equal(new Set(rows.map(r => r.project)).size, 1);
  for (const key of ["case", "spec", "run"]) assert.equal(new Set(rows.map(r => r[key])).size, rows.length);
  for (const r of rows) {
    assert(/^(muji|hip)(swap|back)?-(left|right)$/.test(r.case));
    assert([r.project, r.spec, r.run].every(id => typeof id === "string" && uuid.test(id)));
    assert.equal(r.canvas.project_id, r.project);
    assert.equal(r.canvas.run_id, r.run);
    assert.equal(r.scene.project_id, r.project);
    assert.equal(r.scene.lineage.design_run_id, r.run);
    assert.equal(r.scene.lineage.spec_id, r.spec);
  }
  await mkdir(OUT, { recursive: true });
  const browser = await chromium.launch({
    args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
    env: { HOME: env.HOME, PATH: env.PATH, LANG: "en_US.UTF-8" },
  });
  try {
    const context = await browser.newContext({ viewport: { width: 1536, height: 860 } });
    context.setDefaultTimeout(45000);
    context.setDefaultNavigationTimeout(90000);
    const auth = await context.newPage();
    const codes = [];
    function observeCodes(page) {
      page.on("response", response => {
        if (!response.url().startsWith(API + "/api/v1/")) return;
        const route = new URL(response.url()).pathname.split("/").pop();
        if (["login", "refresh", "canvas-data", "scene.json"].includes(route)) {
          codes.push([route, response.status()]);
        }
      });
    }
    observeCodes(auth);
    let loggedIn = false;
    try {
      await login(auth);
      loggedIn = true;
    } catch {
      // Keep Playwright exceptions, login pages and session data out of evidence.
    } finally {
      await auth.close();
    }
    for (const row of rows) {
      const { project, run, spec, case: hand } = row;
      const evidence = {
        source: env.GITHUB_SHA, workflow: env.GITHUB_RUN_ID, attempt: env.GITHUB_RUN_ATTEMPT,
        project, run, spec, hand, picks: [], cameras: {}, shots: {}, floors: [],
        status: "FAIL", stage: "login", errors: 0, codes,
      };
      const page = await context.newPage();
      observeCodes(page);
      page.on("pageerror", () => { evidence.errors++; });
      page.on("console", message => {
        if (/Shader Error|VALIDATE_STATUS false|WebGL context lost/i.test(message.text())) evidence.errors++;
      });
      try {
        assert(loggedIn);
        evidence.stage = "open-canvas";
        const canvas = await capturePlans(page, row, evidence);
        await captureViewer(page, row, canvas, evidence);
        evidence.stage = "browser-errors";
        assert.equal(evidence.errors, 0);
        evidence.stage = "complete";
        evidence.status = "PASS";
      } catch {
        process.exitCode = 1;
      } finally {
        // Per-case output preserves already captured views on later failures.
        await writeFile(join(OUT, hand + ".json"), JSON.stringify(evidence, null, 2) + "\n");
        console.log(hand, evidence.status, evidence.stage, Object.keys(evidence.shots).length);
        await page.close();
      }
    }
  } finally {
    await browser.close();
  }
}

main().catch(() => {
  console.error("Production browser parity did not complete");
  process.exitCode = 1;
});
