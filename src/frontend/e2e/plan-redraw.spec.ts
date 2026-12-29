import { expect, test, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { gunzipSync } from "node:zlib";
import { readAroundSheet } from "./planPixels";

type Room = { name: string; net_area_m2: number };
type Item = {
  id(): string;
  isVisible(): boolean;
  find(selector: string): Item[];
  text(): string;
  getParent(): Item;
  getClientRect(): Pick<DOMRect, "x" | "y" | "width" | "height">;
};

// The picture job draws through a software GPU, so this check does too.
test.use({
  video: "off",
  viewport: { width: 1536, height: 860 },
  launchOptions: {
    args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
  },
});

async function openSheet(page: Page, expire = false) {
  // A generated sample house.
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
  const events: string[] = [];
  let accepted = !expire;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    if (!path.startsWith("/api/v1/"))
      return url.hostname === "127.0.0.1" ? route.continue() : route.abort();
    const send = (json: unknown) => route.fulfill({ json });
    if (path.endsWith("/auth/login") && expire) {
      events.push("login");
      accepted = true;
      return send({
        access_token: "renewed",
        expires_in: 900,
        token_type: "bearer",
      });
    }
    if (path.endsWith("/auth/refresh") && !accepted && events.length) {
      events.push("refresh-401");
      return route.fulfill({
        status: 401,
        json: { detail: { code: "E401004", message: "Session expired" } },
      });
    }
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
    if (path.endsWith("/scene.json")) {
      if (expire) {
        expect(path + url.search).toBe(
          `/api/v1/projects/${project}/design-runs/${run}/bim/scene.json?view=plan`,
        );
        if (!accepted) {
          events.push("plan-401");
          return route.fulfill({
            status: 401,
            json: { detail: { code: "E401001", message: "Session expired" } },
          });
        }
        expect(route.request().headers().authorization).toBe("Bearer renewed");
        events.push("plan-200");
      }
      return send(plan);
    }
    if (path.endsWith("/layout-promotion")) return send(null);
    if (path.endsWith("/layout-drafts")) return send([]);
    return send({ items: [], total: 0, limit: 20, offset: 0 });
  });
  await page.goto(`/projects/${project}/canvas?run_id=${run}`);
  const rooms: Room[] = canvas.floors[0].rooms;
  return { project, run, events, rooms };
}

// Compare the rendered shapes in stage coordinates, independent of the layout
// algorithm. The lamp Rect includes its stroke but excludes circuit tags.
async function checkRoomLabels(page: Page, rooms: Room[], lampCount: number) {
  const result = await page.evaluate((rooms) => {
    const { Konva } = window as unknown as { Konva: { stages: Item[] } };
    const stage = Konva.stages.at(-1)!;
    const lamps = stage
      .find(".system-item")
      .filter((node) => node.isVisible() && node.id().startsWith("lights:"))
      .flatMap((node) => node.find("Rect"))
      .filter((rect) => rect.isVisible())
      .map((rect) => rect.getClientRect())
      .filter((box) => box.width > 0 && box.height > 0);
    const texts = stage.find("Text").filter((node) => node.isVisible());
    const find = (value: string) =>
      texts.find((node) => node.text().replace(/\s+/g, " ") === value);
    const buttons = document.querySelectorAll(".canvas-room-navigator button");
    const problems: string[] = [];
    rooms.forEach(({ name, net_area_m2 }, i) => {
      const area = `${net_area_m2.toFixed(2)} m² net`;
      const key = String(i + 1);
      const title = find(name);
      const marker = title ? undefined : find(key);
      const label = title ?? find(`${key} · ${name}`);
      // A tight room may use a numbered key and a legend or navigator label.
      // The two original collisions must retain full labels on the drawing.
      if (!title && !marker) problems.push(`missing room ${name}`);
      const number = label
        ?.getParent()
        .find("Text")
        .find((node) => node.isVisible() && node.text() === area);
      if (
        label
          ? !number
          : name === "Dining Room" ||
            name === "Parking" ||
            buttons[i]?.textContent !== `${key} · ${name} · ${area}`
      )
        problems.push(`missing label ${name} · ${area}`);
      for (const node of [marker, label, number]) {
        if (!node) continue;
        const box = node.getClientRect();
        if (box.width <= 0 || box.height <= 0)
          problems.push(`empty ${node.text()}`);
        if (
          lamps.some(
            (lamp) =>
              box.x < lamp.x + lamp.width &&
              box.x + box.width > lamp.x &&
              box.y < lamp.y + lamp.height &&
              box.y + box.height > lamp.y,
          )
        )
          problems.push(`lamp over ${node.text()}`);
      }
    });
    return { lamps: lamps.length, problems };
  }, rooms);
  expect(result).toEqual({ lamps: lampCount, problems: [] });
}

test("restores water and lights on the same 2D plan after a refused refresh", async ({
  page,
}) => {
  const { project, run, events, rooms } = await openSheet(page, true);
  expect(rooms).toHaveLength(8);
  expect(rooms.map((room) => room.name)).toEqual(
    expect.arrayContaining(["Dining Room", "Parking"]),
  );
  const menu = page.getByRole("region", { name: "ชั้นงานบนผัง" });
  const supply = menu.locator('[data-layer="supply"]');
  const lights = menu.locator('[data-layer="lights"]');
  const drawn = () =>
    page.evaluate(() => {
      const { Konva } = window as unknown as { Konva: { stages: Item[] } };
      const items = Konva.stages.at(-1)?.find(".system-item") ?? [];
      return {
        water: items.some(
          (node) =>
            node.isVisible() &&
            node.id().startsWith("supply:") &&
            node.find(".system-path").length > 0,
        ),
        lights: items.some(
          (node) => node.isVisible() && node.id().startsWith("lights:"),
        ),
      };
    });
  const capture = (name: string) =>
    page.screenshot({ path: test.info().outputPath(name), fullPage: true });
  await supply.check();
  const alert = menu.getByRole("alert");
  await expect(alert).toContainText("ยืนยันการเข้าสู่ระบบไม่ได้");
  await lights.check();
  await expect.poll(drawn).toEqual({ water: false, lights: false });
  expect(events).toEqual(["plan-401", "refresh-401"]);
  await capture("q10-before-login.png");
  await alert.getByRole("button", { name: /เข้าสู่ระบบใหม่/ }).click();
  await page.getByLabel("Email", { exact: true }).fill("reader@example.test");
  await page
    .getByLabel("Password", { exact: true })
    .fill("synthetic-test-only");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(
    (url) =>
      url.pathname === `/projects/${project}/canvas` &&
      url.searchParams.get("run_id") === run,
  );
  await expect(supply).toBeChecked();
  await expect(lights).toBeChecked();
  await expect.poll(drawn).toEqual({ water: true, lights: true });
  await expect(alert).toHaveCount(0);
  await capture("q10-after-login.png");
  await checkRoomLabels(page, rooms, 19);
  await supply.uncheck();
  await expect.poll(drawn).toEqual({ water: false, lights: true });
  await lights.uncheck();
  await expect.poll(drawn).toEqual({ water: false, lights: false });
  await capture("q10-lights-off.png");
  await checkRoomLabels(page, rooms, 0);
  expect(events).toEqual(["plan-401", "refresh-401", "login", "plan-200"]);
});

/** Runs with the real Konva renderer. See the react-konva alias in vite.config.ts. */
test("leaves nothing of the earlier sheet when a system changes the sheet size", async ({
  page,
}) => {
  await openSheet(page);
  const stage = page.locator(".konvajs-content");
  await expect(stage.locator("canvas")).toHaveCount(1);
  const menu = page.getByRole("region", { name: "ชั้นงานบนผัง" });
  const layer = (id: string) => menu.locator(`[data-layer="${id}"]`);
  const seen: Record<string, number> = {};
  const look = async (name: string) => {
    await page.waitForTimeout(400);
    await page.evaluate(() => window.scrollTo(0, 0));
    // The room list can gain a horizontal scrollbar when the floor changes.
    const rooms = page.locator(".canvas-room-navigator");
    await expect(rooms).toBeVisible();
    const navBottom = await rooms.evaluate((el) => el.getBoundingClientRect().bottom);
    const planTop = await stage.evaluate((el) => el.getBoundingClientRect().top);
    expect(planTop - navBottom, name).toBeGreaterThanOrEqual(4);
    const png = await stage.screenshot({
      path: test.info().outputPath(`${name}.png`),
    });
    const { stray } = await page.evaluate(
      readAroundSheet,
      png.toString("base64"),
    );
    seen[name] = stray;
  };
  await look("start");
  await layer("supply").check();
  await look("supply");
  await layer("site").check();
  await look("site");
  await layer("site").uncheck();
  await look("site-off");
  const blueprint = page.getByRole("button", { name: "พิมพ์เขียวซ้อนผัง" });
  await blueprint.click();
  await look("blueprint");
  await layer("site").check();
  await look("blueprint-site");
  await blueprint.click();
  await look("blueprint-off");
  await page.getByRole("tab").nth(1).click();
  await look("floor-2");
  await menu.getByRole("button", { name: "ค่าเริ่มต้น" }).click();
  await look("floor-2-default");
  expect(seen).toEqual(
    Object.fromEntries(Object.keys(seen).map((name) => [name, 0])),
  );
});

test("pans the whole sheet after zoom and restores the fitted view", async ({
  page,
}) => {
  await openSheet(page);
  const pane = page.getByTestId("canvas-viewport-fill");
  const fit = page.getByRole("button", { name: "Fit drawing" });
  const position = () =>
    pane.evaluate((node) => ({
      x: Number(node.dataset.stageX),
      y: Number(node.dataset.stageY),
      scale: Number(node.dataset.stageScale),
    }));
  for (const [width, height] of [[1440, 900], [390, 844]] as const) {
    await page.setViewportSize({ width, height });
    await pane.scrollIntoViewIfNeeded();
    await fit.press("Enter");
    await expect(pane).toHaveAttribute("data-complete-room-count", "8");
    const initial = await position();
    await page.getByRole("button", { name: "Zoom in", exact: true }).press("Enter");
    await expect.poll(async () => (await position()).scale).toBeGreaterThan(initial.scale);
    await pane.scrollIntoViewIfNeeded();
    const before = await position();
    const box = (await pane.boundingBox())!;
    const x = Math.round(box.x + box.width * 0.6);
    const y = Math.round(box.y + box.height * 0.5);
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x - 45, y - 32, { steps: 8 });
    await page.mouse.up();
    await expect.poll(position, { timeout: 5000 }).toEqual({
      x: expect.closeTo(before.x - 45, 0),
      y: expect.closeTo(before.y - 32, 0),
      scale: before.scale,
    });
    await fit.press("Enter");
    await expect.poll(position).toEqual(initial);
  }
});
