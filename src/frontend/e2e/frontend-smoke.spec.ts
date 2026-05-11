import { expect, test } from "@playwright/test";
import type { Page, Route } from "@playwright/test";

const projectId = "e2e-project";
const projectName = "E2E House";

type ApiCall = `${string} /api/v1/${string}`;

async function fulfillJson(route: Route, payload: unknown, status = 200): Promise<void> {
  await route.fulfill({
    body: JSON.stringify(payload),
    contentType: "application/json",
    status,
  });
}

async function mockScaffoldApi(page: Page): Promise<ApiCall[]> {
  const calls: ApiCall[] = [];

  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const call = `${request.method()} ${url.pathname}${url.search}` as ApiCall;
    calls.push(call);

    if (request.method() === "POST" && url.pathname === "/api/v1/auth/refresh") {
      await fulfillJson(route, {
        access_token: "e2e-access-token",
        expires_in: 900,
        token_type: "bearer",
      });
      return;
    }

    if (request.method() === "GET" && url.pathname === "/api/v1/me") {
      await fulfillJson(route, {
        display_name: "E2E Engineer",
        email: "e2e.engineer@scaffold.local",
        id: "user-e2e",
        is_active: true,
        is_superuser: false,
        roles: ["Engineer"],
      });
      return;
    }

    if (request.method() === "GET" && url.pathname === "/api/v1/projects") {
      await fulfillJson(route, {
        items: [
          {
            code: "E2E-001",
            created_at: "2026-05-11T00:00:00Z",
            id: projectId,
            name: projectName,
            owner_id: "user-e2e",
            status: "draft",
            updated_at: "2026-05-11T00:00:00Z",
          },
        ],
        limit: 20,
        offset: 0,
        total: 1,
      });
      return;
    }

    if (request.method() === "GET" && url.pathname === "/api/v1/ai/quota") {
      await fulfillJson(route, {
        blocked_count: 0,
        quota_date: "2026-05-11",
        quota_limit: 200,
        remaining_count: 198,
        reset_at: "2026-05-12T00:00:00Z",
        role_name: "Engineer",
        used_count: 2,
      });
      return;
    }

    if (request.method() === "GET" && url.pathname === "/api/v1/catalog") {
      await fulfillJson(route, {
        items: [
          {
            code: "MAT-CEMENT-001",
            created_at: "2026-05-11T00:00:00Z",
            data: { compressive_strength: "280 ksc" },
            description: "วัสดุปูนสำหรับงานโครงสร้าง",
            discipline: "architecture",
            id: "catalog-cement",
            is_active: true,
            kind: "material",
            manufacturer: "SCAFFOLD",
            model: "standard",
            name: "ปูนโครงสร้าง",
            unit: "bag",
            updated_at: "2026-05-11T00:00:00Z",
          },
        ],
        limit: 100,
        offset: 0,
        total: 1,
      });
      return;
    }

    if (
      request.method() === "GET"
      && url.pathname === `/api/v1/projects/${projectId}/schedule`
    ) {
      await fulfillJson(route, {
        design_run_id: "run-e2e",
        project_id: projectId,
        project_name: projectName,
        rows: [
          {
            discipline: "architecture",
            export_action: "/api/v1/design-runs/run-e2e/exports",
            export_codes: ["FLR-PLAN-PDF", "BOQ-ARCH"],
            floor: "ชั้น 1",
            floor_number: 1,
            room: "Living",
            room_id: "room-living",
            status: "ready",
          },
          {
            discipline: "electrical",
            export_action: "/api/v1/design-runs/run-e2e/exports",
            export_codes: ["LOAD-SCHEDULE"],
            floor: "ชั้น 2",
            floor_number: 2,
            room: "Bedroom",
            room_id: "room-bedroom",
            status: "ready",
          },
        ],
      });
      return;
    }

    if (
      request.method() === "GET"
      && url.pathname === `/api/v1/projects/${projectId}/engineer/review`
    ) {
      await fulfillJson(route, {
        design_run_id: "run-e2e",
        discipline_status: [
          {
            can_sign: true,
            comment: null,
            discipline: "architecture",
            license_number: null,
            missing_export_codes: [],
            pending_issues: [],
            signed_at: null,
            signoff_id: null,
            status: "ready",
          },
          {
            can_sign: false,
            comment: "signed",
            discipline: "electrical",
            license_number: "ENG-1234",
            missing_export_codes: [],
            pending_issues: [],
            signed_at: "2026-05-11T00:00:00Z",
            signoff_id: "signoff-electrical",
            status: "signed",
          },
        ],
        engineer_only_props: [
          {
            key: "floor_to_floor_m",
            status: "engineer_only",
            value: 3,
          },
        ],
        project_id: projectId,
        project_name: projectName,
        signoff_history: [],
        spec_id: "spec-e2e",
        spec_version: 1,
      });
      return;
    }

    if (
      request.method() === "GET"
      && url.pathname === `/api/v1/projects/${projectId}/packages/engineer.zip`
    ) {
      await route.fulfill({
        body: "zip-bytes",
        contentType: "application/zip",
        headers: {
          "content-disposition": "attachment; filename=e2e_engineer_pack.zip",
        },
        status: 200,
      });
      return;
    }

    await fulfillJson(route, { items: [], limit: 20, offset: 0, total: 0 });
  });

  return calls;
}

async function expectNoHorizontalScroll(page: Page): Promise<void> {
  const hasHorizontalOverflow = await page.evaluate(() => {
    const documentWidth = document.documentElement.scrollWidth;
    const viewportWidth = document.documentElement.clientWidth;
    const bodyWidth = document.body.scrollWidth;
    return documentWidth > viewportWidth + 1 || bodyWidth > viewportWidth + 1;
  });

  expect(hasHorizontalOverflow).toBe(false);
}

test.describe("SCAFFOLD frontend smoke", () => {
  test("loads protected core routes with mocked API and no 1024px horizontal overflow", async ({
    page,
  }) => {
    await mockScaffoldApi(page);
    await page.setViewportSize({ height: 768, width: 1024 });

    const routes = [
      { path: "/", visibleText: projectName },
      { path: "/catalog?theme=day", visibleText: "ปูนโครงสร้าง" },
      { path: "/brief?theme=day", visibleText: "LOD 200 snapshot" },
      { path: `/projects/${projectId}/schedule?theme=day`, visibleText: "Live schedule" },
      {
        path: `/projects/${projectId}/engineer/review?theme=day`,
        visibleText: "Engineer Pack",
      },
    ];

    for (const routeCase of routes) {
      await page.goto(routeCase.path);
      await expect(page.getByLabel("SCAFFOLD")).toBeVisible();
      await expect(page.getByText(routeCase.visibleText).first()).toBeVisible();
      await expectNoHorizontalScroll(page);
    }
  });

  test("keeps frontend API paths aligned with backend route contracts", async ({ page }) => {
    const calls = await mockScaffoldApi(page);

    await page.goto(`/projects/${projectId}/schedule?theme=day`);
    await expect(page.getByRole("heading", { name: projectName })).toBeVisible();

    await page.goto(`/projects/${projectId}/engineer/review?theme=day`);
    await expect(page.getByRole("button", { name: "Engineer Pack" })).toBeVisible();

    expect(calls).toContain(`GET /api/v1/projects/${projectId}/schedule`);
    expect(calls).toContain(`GET /api/v1/projects/${projectId}/engineer/review`);
    expect(calls.some((call) => call.includes("/auth/me"))).toBe(false);
  });

  test("filters catalog client-side fast enough for the current smoke budget", async ({ page }) => {
    await mockScaffoldApi(page);
    await page.goto("/catalog?theme=day");

    await page.locator(".catalog-toolbar input[type='search']").fill("ปูน");
    await expect(page.getByText("ปูนโครงสร้าง")).toBeVisible({ timeout: 500 });
  });
});
