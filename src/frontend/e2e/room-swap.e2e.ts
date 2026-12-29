import { expect, test, type Page, type Request } from "@playwright/test";
import { randomBytes, randomUUID } from "node:crypto";
import { writeFile } from "node:fs/promises";

// The whole journey uses the ordinary pages, the real API and a real database. Nothing is stubbed.
const api = process.env.LIVE_API_URL!.replace(/\/$/, "");
const brief = "1 floor house 2 bedrooms 2 bathrooms land 88 sq.wah width 16 m depth 22 m facing south "
  + "north aligns with front budget 3 million 4 people parking 1 car "
  + "architecture electrical sanitary structural BOQ";

interface CanvasData {
  run_id: string;
  spec_version: number;
  floors: Array<{ rooms: Array<{ room_code: string; x: number; y: number; width: number; length: number }> }>;
}

async function openCanvas(page: Page, projectId: string, runId?: string): Promise<CanvasData> {
  const read = page.waitForResponse(r => r.url().includes(`/projects/${projectId}/canvas-data`)
    && r.request().method() === "GET");
  // A full load also renews the login, which lasts 15 minutes.
  await page.goto(`/projects/${projectId}/canvas${runId ? `?run_id=${runId}` : ""}`);
  const response = await read;
  expect(response.status()).toBe(200);
  await expect(page.getByTestId("room-swap-panel")).toBeVisible();
  return await response.json() as CanvasData;
}

function plan(data: CanvasData): Record<string, number[]> {
  return Object.fromEntries(data.floors.flatMap(floor => floor.rooms)
    .map(r => [r.room_code, [r.x, r.y, r.width, r.length].map(v => Math.round(v * 1000))]));
}

// Capture the actual browser render of the same run used by the swap checks.
async function checkDocumentPreview(page: Page, projectId: string, runId: string): Promise<void> {
  await page.goto(`/projects/${projectId}/documents?run_id=${runId}`, { waitUntil: "networkidle" });
  // Four line elevations, then the same four with materials.
  const sides = ["FRONT", "REAR", "LEFT", "RIGHT"].map(side => new RegExp(`${side} ELEVATION`));
  const sets: Record<string, RegExp[]> = { A2: [...sides, ...sides], A6: [/SECTION A-A/, /SECTION B-B/] };
  for (const code of ["FLR-PLAN-PDF", "OWNER-SUMMARY", "A2", "A6"]) {
    // A code such as A2 also occurs inside other titles, so match the code line itself.
    const card = page.getByTestId("document-card")
      .filter({ has: page.locator(".document-code").getByText(code, { exact: true }) });
    await expect(card).toHaveCount(1);
    const previewButton = card.getByRole("button", { name: "Preview", exact: true });
    if (!(await previewButton.isVisible())) {
      const generated = page.waitForResponse(r => r.request().method() === "POST"
        && new URL(r.url()).pathname === `/api/v1/design-runs/${runId}/exports/${code}`, { timeout: 280_000 });
      await card.getByRole("button", { name: "Generate", exact: true }).click();
      // The answer names a stored job. The Preview button below waits for its file.
      expect((await generated).status()).toBe(202);
    }
    await previewButton.click();
    const dialog = page.getByRole("dialog");
    const canvas = dialog.getByTestId("pdf-preview-canvas");
    await expect(canvas).toHaveAttribute("data-rendered", "true");
    const paper = dialog.locator(".pdf-preview-canvas-wrap");
    const toolbar = dialog.locator(".pdf-preview-toolbar");
    const frame = async (name: string) => {
      const [bar, view] = await Promise.all([toolbar.boundingBox(), paper.boundingBox()]);
      expect(bar!.y + bar!.height).toBeLessThanOrEqual(view!.y);
      expect(view!.height).toBeGreaterThan(100);
      await page.screenshot({ path: test.info().outputPath(`left-${code}-${name}.png`) });
    };
    const facts = dialog.getByTestId("pdf-sheet-facts");
    await expect(facts.locator("[data-run-match]")).toHaveAttribute("data-run-match", "match");
    await expect(dialog.locator(".document-preview-run")).toContainText(runId.slice(0, 8).toUpperCase());
    await frame("start");
    if (sets[code]) {
      const names = sets[code]!;
      await expect(dialog.getByLabel("เลือกแผ่น").locator("option")).toHaveText(names);
      await expect(facts).toContainText(/มาตราส่วน 1:\d+/);
      await dialog.getByRole("button", { name: "ดูทุกแผ่น" }).click();
      const tiles = dialog.getByTestId("pdf-sheet-tile");
      await expect(tiles).toHaveCount(names.length);
      await expect(tiles.locator('canvas[data-rendered="true"]')).toHaveCount(names.length);
      await page.screenshot({ path: test.info().outputPath(`left-${code}-all.png`) });
      await tiles.last().click();
      await expect(canvas).toHaveAttribute("aria-label", new RegExp(`PDF page ${names.length} of`));
      await expect(canvas).toHaveAttribute("data-rendered", "true");
      await expect(facts).toContainText(names.at(-1)!);
      const fitted = (await canvas.boundingBox())!.width;
      await dialog.getByRole("button", { name: "ขยายแบบ" }).click();
      await expect.poll(async () => (await canvas.boundingBox())!.width).toBeGreaterThan(fitted * 1.4);
      await expect(canvas).toHaveAttribute("data-rendered", "true");
      await frame("zoomed");
    } else if (code === "OWNER-SUMMARY") {
      await paper.evaluate(el => { el.scrollTop = el.scrollHeight; });
      await expect.poll(() => paper.evaluate(el => el.scrollTop)).toBeGreaterThan(0);
      await frame("scrolled");
      await dialog.getByRole("button", { name: "Next PDF page" }).click();
      await expect(canvas).toHaveAttribute("aria-label", /PDF page 2 of/);
      await expect(canvas).toHaveAttribute("data-rendered", "true");
      await expect.poll(() => paper.evaluate(el => el.scrollTop)).toBe(0);
      await frame("next");
      await page.setViewportSize({ width: 390, height: 780 });
      await expect(dialog).toBeInViewport({ ratio: 0.95 });
      await frame("mobile");
      await page.setViewportSize({ width: 1440, height: 1000 });
    } else {
      // The full sheet extends beyond the scroll viewport on short displays.
      const sheet = await canvas.evaluate(el => (el as HTMLCanvasElement).toDataURL("image/png"));
      await writeFile(test.info().outputPath("left-plan-detail.png"), Buffer.from(sheet.split(",")[1]!, "base64"));
    }
    await dialog.getByRole("button", { name: "Close", exact: true }).click();
    await expect(dialog).toBeHidden();
  }
}

async function preview(page: Page): Promise<void> {
  const panel = page.getByTestId("room-swap-panel");
  await panel.getByLabel("ห้องแรก").selectOption("LIV-01");
  await panel.getByLabel("ห้องที่สอง").selectOption("DIN-01");
  await panel.getByRole("button", { name: "ดูตัวอย่าง" }).click();
}

async function swap(page: Page, projectId: string, from: CanvasData): Promise<CanvasData> {
  const panel = page.getByTestId("room-swap-panel");
  await preview(page);
  await expect(panel.getByText("สลับได้")).toBeVisible();
  for (const warning of await panel.getByRole("list", { name: "ข้อควรตรวจ" }).locator("li").allTextContents()) {
    expect(warning).toMatch(/[\u0e00-\u0e7f]/);
    expect(warning, "an English sentence reached the reader").not.toMatch(/[A-Za-z]{3,} [A-Za-z]{2,} [A-Za-z]{2,}/);
  }
  const answer = page.waitForResponse(r => r.url().endsWith("/layout-commit") && r.request().method() === "POST",
    { timeout: 600_000 });
  await panel.getByRole("button", { name: "บันทึกและคำนวณทั้งหลัง" }).click();
  const response = await answer;
  expect(response.status(), await response.text()).toBe(201);
  // The page itself follows the draft and opens the new design once every gate passes.
  const blocked = panel.getByRole("alert").filter({ hasText: /แบบหลักยังเป็นรุ่นเดิม|ร่างนี้จึงไม่ถูกใช้/ });
  const outcome = await Promise.race([
    page.waitForURL(url => (url.searchParams.get("run_id") ?? from.run_id) !== from.run_id,
      { timeout: 600_000 }).then(() => "opened"),
    blocked.waitFor({ state: "visible", timeout: 600_000 }).then(() => "held"),
  ]);
  if (outcome === "held") {
    await page.screenshot({ path: test.info().outputPath(`held-${projectId}-V${from.spec_version}.png`), fullPage: true });
    throw new Error(await blocked.innerText());
  }
  const next = await openCanvas(page, projectId);
  expect(next.run_id).toBe(((await response.json()) as { design_run_id: string }).design_run_id);
  expect(next.spec_version).toBe(from.spec_version + 1);
  return next;
}

// Read the saved versions as a person does: the history list, Canvas, Documents and back, without a reload.
async function walkVersions(page: Page, projectId: string, hand: string, trail: CanvasData[], main: CanvasData,
  issued: string[]): Promise<void> {
  const root = `/projects/${projectId}`;
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
    expect((await openCanvas(page, projectId)).run_id).toBe(main.run_id);
    const writes: string[] = [];
    const asked: string[] = [];
    const files = new Map<string, string>();
    const opened = new Set<string>();
    const watch = (r: Request) => {
      const url = new URL(r.url());
      if (!["GET", "OPTIONS"].includes(r.method()) && !url.pathname.endsWith("/auth/refresh"))
        writes.push(`${r.method()} ${url.pathname}`);
      const run = /\/design-runs\/([0-9a-f-]{36})(?:\/|$)/.exec(url.pathname)?.[1] ?? url.searchParams.get("run_id");
      if (run && url.pathname.startsWith("/api/v1/")) asked.push(run);
    };
    page.on("request", watch);
    for (const version of trail) {
      const id = version.run_id;
      const old = id !== main.run_id;
      await page.getByRole("button", { name: "ประวัติและเทียบรุ่น" }).click();
      const history = page.getByRole("dialog", { name: "ประวัติรุ่นแบบ" });
      const link = history.getByRole("link", {
        name: `เปิดผัง V${version.spec_version} · ${id.slice(0, 8)}`, exact: true });
      await expect(link).toBeVisible();
      asked.length = 0;
      // The page may answer a second visit from its own cache, so only the first one must reach the API.
      const read = opened.has(id) ? null : page.waitForResponse(r => r.request().method() === "GET"
        && new URL(r.url()).pathname.endsWith(`${root}/canvas-data`)
        && new URL(r.url()).searchParams.get("run_id") === id);
      await link.click();
      if (read) {
        const response = await read;
        expect(response.status()).toBe(200);
        const data = await response.json() as CanvasData;
        expect([data.run_id, data.spec_version]).toEqual([id, version.spec_version]);
        expect(plan(data)).toEqual(plan(version));
        opened.add(id);
      }
      await expect(history).toBeHidden();
      const canvasOpen = async () => {
        await expect(page).toHaveURL(url => url.pathname === `${root}/canvas` && url.search === `?run_id=${id}`);
        await expect(page.getByTestId("canvas-workbench")
          .getByText(`Spec v${version.spec_version}`, { exact: true })).toBeVisible();
        const panel = page.getByTestId("room-swap-panel");
        if (old) await expect(panel.getByRole("note")).toContainText("แบบที่เปิดอยู่ไม่ใช่แบบหลัก จึงดูได้อย่างเดียว");
        await expect(panel.getByRole("combobox")).toHaveCount(old ? 0 : 2);
      };
      // The menu keeps the open version in both directions. Narrow screens show it without a button.
      const go = async (name: "canvas" | "documents") => {
        if (width > 820) await page.getByRole("button", { name: "Open project navigation" }).click();
        await page.locator(`a.nav-item[href="${root}/${name}?run_id=${id}"]`).click();
      };
      await canvasOpen();

      await go("documents");
      await expect(page.locator(`[data-design-run-id="${id}"]`)).toContainText(`· V${version.spec_version}`);
      await expect(page.locator(".documents-summary .revision-state"))
        .toContainText(old ? "ดูรุ่นย้อนหลัง · อ่านอย่างเดียว" : "PRELIMINARY / NOT FOR CONSTRUCTION");
      for (const name of ["Generate all", "owner zip", "engineer zip", "contractor zip"]) {
        const button = page.getByRole("button", { name, exact: true });
        await (old ? expect(button).toBeDisabled() : expect(button).toBeEnabled());
      }
      if (old) {
        await expect(page.getByRole("button", { name: "Generate", exact: true })).toHaveCount(0);
        await expect(page.locator('[data-testid^="generate-category-"]')).toHaveCount(0);
      }
      if (issued.includes(id)) {
        const card = page.getByTestId("document-card")
          .filter({ has: page.locator(".document-code").getByText("OWNER-SUMMARY", { exact: true }) });
        const file = (await card.locator("[data-export-id]").getAttribute("data-export-id"))!;
        const download = page.waitForResponse(r => r.request().method() === "GET"
          && new URL(r.url()).pathname === `/api/v1/exports/${file}/download`);
        await card.getByRole("button", { name: "Preview", exact: true }).click();
        expect((await download).status()).toBe(200);
        const dialog = page.getByRole("dialog");
        await expect(dialog).toHaveAttribute("data-preview-export-id", file);
        // The page reads this run number out of the PDF itself.
        await expect(dialog.getByTestId("pdf-sheet-facts").locator("[data-run-match]"))
          .toHaveAttribute("data-run-match", "match");
        await dialog.getByRole("button", { name: "Close", exact: true }).click();
        await expect(dialog).toBeHidden();
        expect(files.get(id) ?? file).toBe(file);
        files.set(id, file);
      }
      await page.screenshot({ path: test.info().outputPath(`${hand}-history-${width}-V${version.spec_version}.png`) });
      await go("canvas");
      await canvasOpen();
      expect(asked.filter(run => run !== id), `V${version.spec_version} asked for another run`).toEqual([]);
    }
    page.off("request", watch);
    expect(writes).toEqual([]);
    expect(new Set(files.values()).size).toBe(issued.length);
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
}

for (const [hand, choice] of [["left", "ใช้ผังทดลอง จอดซ้าย"], ["right", "กลับผังซ้ายขวา จอดขวา"]] as const) {
  test(`MUJI ${hand}: brief, swap, old version and swap back on the web`, async ({ page, request }, info) => {
    const shot = (name: string) => page.screenshot({ path: info.outputPath(`${hand}-${name}.png`), fullPage: true });
    const email = `swap-${randomUUID()}@scaffold-ci.example.com`;
    const password = `${randomBytes(24).toString("base64url")}!a9`;
    expect((await request.post(`${api}/api/v1/auth/register`, {
      data: { email, password, display_name: "Room swap journey" },
    })).status()).toBe(201);

    await page.goto("/login");
    await page.locator('input[type="email"]').fill(email);
    await page.locator('input[type="password"]').fill(password);
    await page.locator('button[type="submit"]').click();
    await page.getByTestId("dashboard-create-project-button").click();
    await page.getByTestId("project-name-input").fill(`Room swap ${hand}`);
    await page.getByTestId("project-code-input").fill(`RS-${randomUUID()}`);
    await page.getByTestId("create-project-submit").click();
    await page.waitForURL(/\/projects\/[0-9a-f-]+\/brief$/);
    const projectId = new URL(page.url()).pathname.split("/")[2]!;

    await page.reload();
    await expect(page.getByTestId("brief-input")).toBeVisible();
    await expect(page).toHaveURL(new RegExp("/projects/" + projectId + "/brief$"));
    await page.getByRole("button", { name: "Open project navigation" }).click();
    await page.getByRole("link", { name: "คลังแบบบ้าน", exact: true }).click();
    await page.waitForURL("**/houses");
    await page.locator('[data-house="SC-1F-MUJI"]').getByRole("button", { name: /เลือกภาพนี้สำหรับ Brief/ }).click();
    await page.getByTestId(`project-picker-item-${projectId}`).getByRole("button").first().click();
    await page.waitForURL(`**/projects/${projectId}/brief`);
    await page.getByRole("button", { name: "ปรับแบบด้วยการ์ด" }).click();
    const cards = page.getByRole("dialog");
    await cards.getByLabel("ข้อความอิสระ").fill(brief);
    await cards.getByRole("button", { name: "ทวนผลกระทบ" }).click();
    await cards.getByLabel(choice).check();
    if (hand === "left") await shot("brief-review");
    const turn = page.waitForResponse(r => r.url().endsWith(`/brief/projects/${projectId}/turns`)
      && r.request().method() === "POST", { timeout: 120_000 });
    await cards.getByRole("button", { name: "ยืนยันส่งร่าง" }).click();
    const written = await turn;
    expect(written.status(), await written.text()).toBe(201);
    expect(((await written.json()) as { spec_generated: boolean }).spec_generated).toBe(true);

    const calculated = page.waitForResponse(r => r.url().endsWith(`/projects/${projectId}/design-runs`)
      && r.request().method() === "POST", { timeout: 600_000 });
    if (hand === "left") {
      await expect(page.getByTestId("brief-run-design-model-button")).toBeEnabled();
      await shot("brief-values");
    }
    await page.getByTestId("brief-run-design-model-button").click();
    const run = await calculated;
    expect(run.status(), await run.text()).toBe(201);

    const first = await openCanvas(page, projectId);
    expect(first.run_id).toBe(((await run.json()) as { id: string }).id);
    await shot("V1");
    if (hand === "left") {
      await checkDocumentPreview(page, projectId, first.run_id);
      expect((await openCanvas(page, projectId)).run_id).toBe(first.run_id);
    }
    const second = await swap(page, projectId, first);
    const [before, after] = [plan(first), plan(second)];
    expect([after["LIV-01"], after["DIN-01"]]).toEqual([before["DIN-01"], before["LIV-01"]]);
    for (const code of Object.keys(before).filter(c => c !== "LIV-01" && c !== "DIN-01"))
      expect(after[code], code).toEqual(before[code]);
    await shot("V2");

    // The old version stays readable, and it cannot start another change.
    expect(plan(await openCanvas(page, projectId, first.run_id))).toEqual(before);
    const old = page.getByTestId("room-swap-panel");
    await expect(old.getByRole("note")).toContainText("ดูได้อย่างเดียว");
    await expect(old.getByRole("combobox")).toHaveCount(0);
    await expect(old.getByRole("button")).toHaveCount(0);
    await shot("V1-again");

    const third = await swap(page, projectId, await openCanvas(page, projectId));
    expect(plan(third)).toEqual(before);
    await shot("V3");
    // Each swap issues its own files. V1 has files only where this journey generated them.
    await walkVersions(page, projectId, hand, [first, second, third, first], third,
      [...(hand === "left" ? [first.run_id] : []), second.run_id, third.run_id]);
    if (hand === "left") {
      const logout = page.waitForResponse(r => r.url().endsWith("/auth/logout") && r.request().method() === "POST");
      await page.getByRole("button", { name: "ออกจากระบบ", exact: true }).click();
      expect((await logout).ok()).toBe(true);
      await expect(page).toHaveURL(/\/login$/);
      const refreshes: string[] = [];
      page.on("request", r => {
        if (r.url().endsWith("/auth/refresh") && r.method() === "POST") refreshes.push(r.method());
      });
      await page.goto("/projects/" + projectId + "/brief", { waitUntil: "networkidle" });
      await expect(page).toHaveURL(/\/login$/);
      await expect(page.getByTestId("brief-input")).toHaveCount(0);
      expect(refreshes).toHaveLength(0);
    }
    await writeFile(info.outputPath(`${hand}-journey.json`), JSON.stringify({
      source: process.env.GITHUB_SHA, workflow: process.env.GITHUB_RUN_ID, attempt: process.env.GITHUB_RUN_ATTEMPT,
      hand, project: projectId, runs: [first, second, third].map(v => [v.spec_version, v.run_id]),
    }, null, 2));
  });
}
