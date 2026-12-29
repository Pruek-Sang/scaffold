import { fileURLToPath } from "node:url";
import { expect, test, type Locator, type Page, type Route } from "@playwright/test";

/**
 * A late answer of V3 must not show on V2, nor on V3 opened again. Each case first
 * proves that the same failure does show when the revision stays the same.
 */
const projectId = "late-project";
const edition = "ab".repeat(32);
const kit = fileURLToPath(new URL("./support/lateAnswers.js", import.meta.url));

type Late = {
  arm(kind: string, options?: Record<string, unknown>): void;
  release(): number;
  waiting(): string[];
  log(): { kind: string; event: string }[];
};
declare global {
  interface Window {
    lateAnswers: Late;
  }
}

const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });

function scope(run: string) {
  return {
    project_id: projectId,
    spec_id: `spec-${run}`,
    run_id: run,
    edition,
    ev: "no",
    solar: "ready",
    scopes: [
      { code: "YARD", label: "ลานเพิ่มเติม", unit: "ตร.ม.", hint: "ลานใหม่" },
    ],
  };
}

const yard = {
  code: "YARD",
  decision: "ADD",
  refs: "imported-from-v3",
  detail: "",
  quantity: "2",
  rate: "10",
  source: "",
  checked: false,
  pv_stage: null,
};

/** Every request that reached the network, so a test can prove none was sent. */
async function mockSite(page: Page): Promise<string[]> {
  const sent: string[] = [];
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.replace("/api/v1", "");
    sent.push(`${request.method()} ${path}${url.search}`);
    const project = {
      id: projectId,
      code: "LATE-1",
      name: "Late House",
      owner_id: "user",
      status: "draft",
      created_at: "2026-12-29T00:00:00Z",
      updated_at: "2026-12-29T00:00:00Z",
    };
    if (path === "/auth/refresh")
      return json(route, {
        access_token: "late",
        expires_in: 900,
        token_type: "bearer",
      });
    if (path === "/me")
      return json(route, {
        id: "user",
        email: "late@scaffold.local",
        display_name: "Late",
        is_active: true,
        is_superuser: false,
        roles: ["Engineer"],
      });
    if (path === "/projects")
      return json(route, { items: [project], limit: 20, offset: 0, total: 1 });
    if (path === `/projects/${projectId}`) return json(route, project);
    if (path === `/projects/${projectId}/schedule`)
      return json(route, {
        project_id: projectId,
        project_name: project.name,
        design_run_id: "run-v3",
        rows: [],
      });
    if (path === `/projects/${projectId}/run-history`)
      return json(route, {
        project_id: projectId,
        has_more: false,
        runs: [3, 2].map((version) => ({
          id: `run-v${version}`,
          project_id: projectId,
          spec_id: `spec-run-v${version}`,
          version,
          status: "completed",
          created_at: `2026-12-29T0${version}:00:00Z`,
          draft_status: null,
          is_current: version === 3,
        })),
      });
    const run = /^\/design-runs\/(run-v[23])(\/.*)?$/.exec(path);
    if (run?.[1]) {
      const [, id, rest = ""] = run;
      if (rest === "")
        return json(route, { id, project_id: projectId, status: "completed" });
      if (rest === "/exports") return json(route, []);
      if (rest === "/boq")
        return json(route, {
          review: {
            run: id,
            status: "PRELIMINARY",
            edition,
            prices: [],
            pending: [],
            scope: [],
            priced_count: 0,
            subtotal_thb: 0,
            included_thb: 0,
            vat_thb: 0,
            priced_total_thb: 0,
            pending_count: 0,
            scope_open_count: 0,
            optional_scope: scope(id),
          },
        });
      if (rest === "/boq/optional" && !url.search) {
        const draft = request.postDataJSON() as { rows: object[] };
        return json(route, {
          ...draft,
          status: "PROVISIONAL",
          payable: false,
          rows: draft.rows.map((row) => ({
            ...row,
            amount_thb: null,
            reason: "",
          })),
          base_total_thb: 0,
          additional_before_vat_thb: 0,
          additional_vat_thb: 0,
          combined_total_thb: 0,
        });
      }
    }
    return json(route, { detail: "Not part of this test" }, 404);
  });
  return sent;
}

const documentsOf = (page: Page, run: string) =>
  page.locator(`[data-design-run-id="${run}"]`).first();

async function openRevision(page: Page, version: 2 | 3): Promise<void> {
  await page.getByRole("button", { name: "ประวัติและเทียบรุ่น" }).click();
  await page
    .getByRole("link", { name: `เปิดเอกสาร V${version} · run-v${version}` })
    .click();
  await expect(documentsOf(page, `run-v${version}`)).toBeVisible();
}

async function openScope(page: Page): Promise<void> {
  await page.getByRole("button", { name: "ดูราคาและงานที่ยังไม่รวม" }).click();
  await page.getByText(/งานเพิ่มและงานนอกบ้าน/).click();
}

const chooseFile = (page: Page) =>
  page.locator('input[type="file"][accept*="json"]').setInputFiles({
    name: "v3.json",
    mimeType: "application/json",
    buffer: Buffer.from(
      JSON.stringify({
        project_id: projectId,
        spec_id: "spec-run-v3",
        run_id: "run-v3",
        edition,
        rows: [yard],
      }),
    ),
  });

type Case = {
  kind: string;
  options?: Record<string, unknown>;
  prepare?: (page: Page) => Promise<void>;
  press: (page: Page) => Promise<void>;
  /** What the page shows when this answer arrives on its own revision. */
  shown: (page: Page) => Locator;
  request?: RegExp;
};

const button = (name: string) => (page: Page) =>
  page.getByRole("button", { name }).click();

const notice = (role: "alert" | "status", text: string) => (page: Page) =>
  page.getByRole(role).filter({ hasText: text });
const packageError = (page: Page) => page.getByTestId("package-download-error");
const lapinError = (page: Page) => page.getByTestId("lapin-download-error");

const cases: Record<string, Case> = {
  "owner ZIP, cancelled by the page": {
    kind: "zip",
    press: button("owner zip"),
    shown: packageError,
    request: /packages/,
  },
  "owner ZIP, failure arrives anyway": {
    kind: "zip",
    options: { deaf: true },
    press: button("owner zip"),
    shown: packageError,
    request: /packages/,
  },
  "Lapin, cancelled by the page": {
    kind: "lapin",
    press: button("Export 3D for Lapin"),
    shown: lapinError,
    request: /lapin-package/,
  },
  "Lapin, failure arrives anyway": {
    kind: "lapin",
    options: { deaf: true },
    press: button("Export 3D for Lapin"),
    shown: lapinError,
    request: /lapin-package/,
  },
  "BOQ failure": {
    kind: "boq",
    prepare: openScope,
    press: button("เทียบยอดกับ BOQ"),
    shown: notice("alert", "เทียบยอดไม่ได้"),
    request: /boq\/optional$/,
  },
  "Excel failure": {
    kind: "excel",
    prepare: async (page) => {
      await openScope(page);
      await page.getByRole("button", { name: "เทียบยอดกับ BOQ" }).click();
      await expect(
        page.getByRole("button", { name: "ดาวน์โหลด Excel" }),
      ).toBeEnabled();
    },
    press: button("ดาวน์โหลด Excel"),
    shown: notice("alert", "ดาวน์โหลดไม่สำเร็จ"),
    request: /workbook=true/,
  },
  "JSON read failure": {
    kind: "json",
    prepare: openScope,
    press: chooseFile,
    shown: notice("alert", "เปิดไม่ได้ กรุณาเลือกไฟล์งานเพิ่ม"),
  },
  "JSON read success": {
    kind: "json",
    options: { ok: true },
    prepare: openScope,
    press: chooseFile,
    shown: notice("status", "เปิดข้อมูลแล้ว"),
  },
};

for (const [name, item] of Object.entries(cases)) {
  test(`late answer stays with its revision: ${name}`, async ({ page }) => {
    const downloads: string[] = [];
    page.on("download", (file) => downloads.push(file.suggestedFilename()));
    const sent = await mockSite(page);
    await page.addInitScript({ path: kit });
    const message = item.shown(page);
    const arm = () =>
      page.evaluate(
        ([kind, options]) => window.lateAnswers.arm(kind, options),
        [item.kind, item.options ?? {}] as const,
      );
    const release = () => page.evaluate(() => window.lateAnswers.release());
    const waiting = () => page.evaluate(() => window.lateAnswers.waiting());

    await page.goto(`/projects/${projectId}/documents?theme=day`);
    await expect(documentsOf(page, "run-v3")).toBeVisible();
    await item.prepare?.(page);
    await expect(message).toHaveCount(0);

    // Control: on the same revision the late answer is shown.
    await arm();
    await item.press(page);
    await expect.poll(waiting).toEqual([item.kind]);
    await expect(message).toHaveCount(0);
    expect(await release()).toBe(1);
    await expect(message).toHaveCount(1);

    // The same answer, released after the page moved to V2.
    await arm();
    await item.press(page);
    await expect.poll(waiting).toEqual([item.kind]);
    await openRevision(page, 2);
    const cancelled =
      (item.kind === "zip" || item.kind === "lapin") && !item.options?.deaf;
    await expect.poll(waiting).toEqual(cancelled ? [] : [item.kind]);
    expect(await release()).toBe(cancelled ? 0 : 1);
    await page.waitForTimeout(500);
    await expect(message).toHaveCount(0);
    await expect(documentsOf(page, "run-v2")).toBeVisible();

    // Nor does it wait for V3 to be opened again.
    await openRevision(page, 3);
    if (item.prepare) {
      await openScope(page);
      await expect(
        page.getByRole("combobox", { name: "ลานเพิ่มเติม" }),
      ).toHaveValue("PENDING");
    }
    await page.waitForTimeout(500);
    await expect(message).toHaveCount(0);

    expect(downloads).toEqual([]);
    if (item.request)
      expect(sent.filter((call) => item.request!.test(call))).toEqual([]);
  });
}
