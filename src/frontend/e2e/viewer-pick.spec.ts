import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { gunzipSync } from "node:zlib";

// DIAGNOSTIC for Q20: the front footing of MUJI left does not answer a click.
test.use({
  video: "off",
  viewport: { width: 1280, height: 800 },
  deviceScaleFactor: 1.125,
  launchOptions: {
    args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
  },
});

for (const house of ["muji-left", "hip-right"])
  for (const order of ["roof-first"])
    test(`${house} ${order} footing answers a click`, async ({ page }) => {
      test.setTimeout(180000);
      const { canvas, plan, scene } = JSON.parse(
        gunzipSync(
          await readFile(new URL(`./pick-${house}.json.gz`, import.meta.url)),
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
      const errors: string[] = [];
      page.on("pageerror", (e) => errors.push(e.message));
      await page.route("**/*", async (route) => {
        const url = new URL(route.request().url());
        const path = url.pathname;
        if (!path.startsWith("/api/v1/"))
          return url.hostname === "127.0.0.1"
            ? route.continue()
            : route.abort();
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
        if (path.endsWith("/scene.json"))
          return send(url.searchParams.get("view") === "plan" ? plan : scene);
        if (path.endsWith("/layout-promotion")) return send(null);
        if (path.endsWith("/layout-drafts")) return send([]);
        return send({ items: [], total: 0, limit: 20, offset: 0 });
      });
      await page.goto(`/projects/${project}/canvas?run_id=${run}`);

      await page.getByRole("button", { name: "ตรวจแบบ 3 มิติ" }).click();
      const dialog = page.getByRole("dialog");
      const stage = dialog.getByTestId("bim-stage");
      await expect(stage).toHaveAttribute("data-frame", "ready", {
        timeout: 60000,
      });
      await dialog
        .getByRole("combobox", { name: "มุมกล้อง" })
        .selectOption("frontRight");
      const toggles = {
        "roof-first": ["roof", "foundation"],
        "footing-first": ["foundation", "roof"],
        "look-first": ["look", "roof", "foundation"],
      }[order]!;
      for (const key of toggles)
        await dialog.locator(`[data-layer="${key}"]`).click();
      await page.waitForTimeout(2500);
      await page.evaluate(() => {
        const log: unknown[] = [];
        (window as unknown as { log: unknown[] }).log = log;
        for (const type of ["pointerdown", "pointerup", "click"])
          document.addEventListener(
            type,
            (e) => {
              const m = e as MouseEvent;
              const t = m.target as HTMLElement;
              log.push([type, m.offsetX, m.offsetY, t.tagName, t.className]);
            },
            true,
          );
      });
      const box = (await stage.boundingBox())!;
      const seen: unknown[] = [];
      const reset = async () => {
        await dialog.getByRole("button", { name: "กลับมุมเริ่มต้น" }).click();
        await dialog
          .getByRole("combobox", { name: "มุมกล้อง" })
          .selectOption("frontRight");
        await page.waitForTimeout(1200);
      };
      for (const scale of [1, 1.125])
        for (const y of [625, 640, 660]) {
          await reset();
          await page.mouse.click(box.x + 550 / scale, box.y + y / scale);
          await page.waitForTimeout(400);
          seen.push([
            scale,
            y,
            await dialog.locator(".bim-note").getAttribute("data-element"),
          ]);
        }
      const inside = await page.evaluate(async () => {
        const url = performance
          .getEntriesByType("resource")
          .map((r) => r.name)
          .find((n) => /react-three_fiber\.js/.test(n));
        const log = (window as unknown as { log: unknown[] }).log;
        const node =
          document.querySelector<HTMLCanvasElement>(".bim-stage canvas")!;
        if (!url) return { log, url };
        const fiber = await import(/* @vite-ignore */ url);
        const root = fiber._roots.get(node);
        const state = root.store.getState();
        const r = state.raycaster;
        const hits = state.internal.interaction.map((o: any) => {
          r.setFromCamera(state.pointer, state.camera);
          return {
            name: o.name,
            inScene: (() => {
              let p = o;
              while (p.parent) p = p.parent;
              return p === state.scene;
            })(),
            hits: r
              .intersectObject(o, true)
              .slice(0, 8)
              .map((h: any) => [
                h.distance,
                h.object.name,
                h.object.userData.layer,
                h.object.visible,
                h.faceIndex,
              ]),
          };
        });
        return {
          log,
          size: state.size,
          client: [
            node.clientWidth,
            node.clientHeight,
            node.width,
            node.height,
          ],
          pointer: state.pointer.toArray(),
          camera: state.camera.position.toArray(),
          enabled: state.events.enabled,
          hits,
        };
      });
      console.log(
        "PICK",
        house,
        order,
        JSON.stringify({ seen, box, inside, errors }),
      );
      await page.screenshot({ path: test.info().outputPath("pick.png") });
      expect(seen.slice(3).every((row) => (row as unknown[])[2])).toBe(true);
    });
