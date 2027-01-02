import type { CanvasDataDTO, FrameStudy, StudyFloor } from "../src/services/scaffoldApi";
import { readFile } from "node:fs/promises";
import { strToU8, zipSync } from "fflate";
import { expect, test } from "@playwright/test";
import { samplePlan } from "../src/components/Canvas2D/planLayers.fixture";
import type { Locator, Page, Route } from "@playwright/test";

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

function projectZip(audience: "owner" | "engineer", designRunId = "run-e2e"): Buffer {
  const name = `${audience}/01.pdf`;
  const content = strToU8("%PDF-1.7");
  const manifest = {
    project_id: projectId,
    design_run_id: designRunId,
    audience,
    document_count: 1,
    documents: [{ filename: name, design_run_id: designRunId, bytes: content.length }],
  };
  return Buffer.from(zipSync({ "manifest.json": strToU8(JSON.stringify(manifest)), [name]: content }));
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
      request.method() === "POST"
      && url.pathname === `/api/v1/brief/projects/${projectId}/turns`
    ) {
      await fulfillJson(route, {
        assistant_message_id: "assistant-e2e",
        citations: [
          {
            chunk_id: "chunk-e2e",
            chunk_key: "brief-native-series",
            discipline: "architecture",
            metadata: {},
            score: 0.91,
            source_key: "bim-native-series",
            source_path: "src/docs/BIM native Series/SCAFFOLD_AI_SERVICE_SPEC.md",
            source_type: "doc",
            title: "AI service spec",
          },
        ],
        confidence: {
          "program.bathroom_count": 0.88,
          "program.bedroom_count": 0.92,
          "program.floor_count": 0.94,
          "site.front_orientation": 0.86,
          "site.land_area_sqw": 0.9,
        },
        conversation_id: "conv-e2e",
        follow_up_questions: ["Plot width", "Plot depth"],
        mapping: {
          budget_million_thb: 2.5,
          program: {
            bathroom_count: 2,
            bedroom_count: 3,
            floor_count: 2,
            occupant_count: 4,
            parking_count: 1,
          },
          site: {
            front_orientation: "north",
            land_area_sqw: 50,
          },
        },
        mapping_run_id: "mapping-e2e",
        mode: "brief",
        project_id: projectId,
        response_text: "Brief mapped into BIM parameters.",
        spec_generated: true,
        spec_id: "spec-e2e",
        unresolved: ["plot_width", "plot_depth"],
        user_message_id: "user-e2e",
      });
      return;
    }

    if (
      request.method() === "GET"
      && url.pathname === `/api/v1/projects/${projectId}/specs/spec-e2e/layout-promotion`
    ) {
      await fulfillJson(route, null);
      return;
    }

    if (request.method() === "GET" && url.pathname.endsWith("/specs/layout-drafts")) {
      await fulfillJson(route, []);
      return;
    }

    if (
      request.method() === "GET"
      && url.pathname === `/api/v1/projects/${projectId}/canvas-data`
    ) {
      const roomSource = {
        source_spec_id: "spec-e2e",
        design_run_id: "run-e2e",
        source_status: "preliminary",
        geometry_lineage_status: "run_scoped",
        dimension_source: "persisted_room",
      } as const;
      const floorSource = {
        wall_segments: [],
        openings: [],
        origin_x: 0,
        origin_y: 0,
        layout_variant: "area_rows",
        layout_source_status: "preliminary",
        geometry_lineage_status: "run_scoped" as const,
        circulation_status: "needs_data" as const,
        circulation_connected_room_count: 0,
        circulation_component_count: 0,
      };
      await fulfillJson(route, {
        floors: [
          {
            ...floorSource,
            circulation_room_count: 2,
            floor_id: "floor-1",
            floor_name: "Floor 1",
            floor_number: 1,
            rooms: [
              {
                ...roomSource,
                area_m2: 26,
                length: 5.2,
                name: "Living",
                room_id: "room-living",
                room_type: "living",
                width: 5,
                x: 1,
                y: 1,
              },
              {
                ...roomSource,
                area_m2: 10,
                length: 4,
                name: "Kitchen",
                room_id: "room-kitchen",
                room_type: "kitchen",
                width: 2.5,
                x: 6.4,
                y: 1,
              },
            ],
            total_length: 8,
            total_width: 10,
          },
          {
            ...floorSource,
            circulation_room_count: 1,
            floor_id: "floor-2",
            floor_name: "Floor 2",
            floor_number: 2,
            rooms: [
              {
                ...roomSource,
                area_m2: 16,
                length: 4,
                name: "Bedroom",
                room_id: "room-bedroom",
                room_type: "bedroom",
                width: 4,
                x: 1,
                y: 1,
              },
            ],
            total_length: 8,
            total_width: 10,
          },
        ],
        project_id: projectId,
        project_name: projectName,
        run_id: url.searchParams.get("run_id") ?? "run-e2e",
        spec_version: 1,
      } satisfies CanvasDataDTO);
      return;
    }

    if (url.pathname === "/api/v1/design-runs/history-01") {
      await fulfillJson(route, {id:"history-01", project_id:projectId});
      return;
    }
    if (url.pathname === "/api/v1/design-runs/history-01/exports") {
      await fulfillJson(route, []);
      return;
    }
    if (url.pathname === "/api/v1/design-runs/history-01/boq") {
      await fulfillJson(route, { detail:"Estimate pending" }, 409);
      return;
    }
    if (
      request.method() === "GET"
      && url.pathname === "/api/v1/design-runs/run-e2e/exports"
    ) {
      await fulfillJson(route, [
        {
          document_code: "OWNER-SUMMARY",
          document_name: "Owner Summary",
          exported_at: "2026-05-18T00:00:00Z",
          file_format: "pdf",
          file_size_bytes: 128,
          id: "export-owner-summary",
        },
        {
          document_code: "LOAD-SCHEDULE",
          document_name: "Load Schedule",
          exported_at: "2026-05-18T00:00:00Z",
          file_format: "xlsx",
          file_size_bytes: 256,
          id: "export-load-schedule",
        },
      ]);
      return;
    }

    if (
      request.method() === "GET"
      && url.pathname === "/api/v1/exports/export-owner-summary/download"
    ) {
      await route.fulfill({
        body: "%PDF-e2e",
        contentType: "application/pdf",
        headers: {
          "content-disposition": "attachment; filename=owner-summary.pdf",
        },
        status: 200,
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
        body: projectZip("engineer"),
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

type StudySource = {
  spans: [code: string, type: string, left: number, front: number, right: number, back: number][];
  cuts: [host: string, wall: 1 | 2 | 3 | 4, start: number, width: number, subtype: string, other: string | null][];
};
type Quad = [number, number, number, number];

// The preview API works out this stair. floor_studies.json only holds its front line.
const shedStair = {
  reservation: [0.075, 5.725, 4.305, 8.225] as Quad,
  opening: [[4.305, 5.725], [4.305, 7.025], [3.305, 7.025], [3.305, 8.225],
    [0.075, 8.225], [0.075, 5.725], [4.305, 5.725]] as [number, number][],
  treads: Array.from({ length: 16 }, (_, i): Quad => {
    const x = i < 8 ? 3.045 - 0.26 * i : 1.225 + 0.26 * (i - 8);
    return i < 8 ? [x, 5.825, x + 0.26, 6.925] : [x, 7.025, x + 0.26, 8.125];
  }),
  // The way in at the foot of the first flight and the way out of the second.
  floors: [{ stairs: 9.588, void: 0, passage: 5.825 }, { stairs: 1.040625, void: 8.547375, passage: 7.125 }],
};

/** The same rooms, walls and openings that the preview API measures from this source. */
function studyFloor(source: StudySource, width: number, depth: number, hand: "left" | "right", stairFloor?: 1 | 2): StudyFloor {
  const wall = 0.15;
  const place = ([x, y]: [number, number]): [number, number] => [hand === "left" ? x : width - x, y];
  const quad = ([x0, y0, x1, y1]: Quad) =>
    ([[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]] as [number, number][]).map(place);
  const rooms = source.spans.map(([code, type, left, front, right, back]) => ({
    code,
    type,
    category: type === "parking" ? "carport" : ["terrace", "balcony"].includes(type) ? "terrace" : "interior",
    clear_polygon_m: quad([left / 1000 + wall, front / 1000 + wall, right / 1000, back / 1000]),
    net_m2: ((right - left - 150) * (back - front - 150)) / 1e6,
  })).sort((a, b) => (a.code < b.code ? -1 : 1));
  const openings: StudyFloor["openings"] = source.cuts.map(([host, side, start, span, subtype]) => {
    const [, , left, front, right, back] = source.spans.find(([code]) => code === host)!;
    const at = (along: number): [number, number] => {
      const [x, y] = ([[left + along, front], [right, front + along], [right - along, back], [left, back - along]] as const)[side - 1]!;
      return place([x / 1000 + wall / 2, y / 1000 + wall / 2]);
    };
    return { axis_m: [at(start), at(start + span)], subtype };
  });
  const stair = stairFloor && shedStair.floors[stairFloor - 1]!;
  if (stair) openings.push({ axis_m: [place([4.305, stair.passage]), place([4.305, stair.passage + 1])], subtype: "stair_passage" });
  const total = (category: string) =>
    rooms.reduce((sum, room) => sum + (room.category === category ? room.net_m2 : 0), 0);
  const thresholds = openings.reduce((sum, { axis_m: [a, b], subtype }) =>
    sum + (subtype.endsWith("window") ? 0 : Math.hypot(a[0] - b[0], a[1] - b[1]) * wall), 0);
  const known = {
    interior: total("interior"), carport: total("carport"), terrace: total("terrace"), courtyard: 0,
    stairs: stair ? stair.stairs : 0, void: stair ? stair.void : 0, thresholds,
  };
  return {
    outline_m: quad([0, 0, width, depth]),
    rooms,
    openings,
    gross_m2: width * depth,
    areas_m2: { ...known, walls: width * depth - Object.values(known).reduce((sum, area) => sum + area, 0) },
    ...(stair && { stair: {
      level_mm: 3150, riser_count: 18, rise_mm: 175, going_mm: 260, access_width_mm: 1000, headroom: "needs_data",
      reservation_polygon_m: quad(shedStair.reservation),
      slab_opening_polygon_m: stairFloor === 2 ? shedStair.opening.map(place) : [],
      treads_m: shedStair.treads.map(tread => quad(tread).slice(0, 4)),
    } }),
  };
}

/** The frame study of the preview API for one of the two houses, without a known plot. */
async function catalogStudy(id: "SC-1F-HIP" | "SC-2F-SHED"): Promise<FrameStudy> {
  const file = new URL("../../backend/app/assets/archetypes/floor_studies.json", import.meta.url);
  const source = JSON.parse(await readFile(file, "utf8")).find((row: { archetype_id: string }) => row.archetype_id === id);
  const [width, depth] = [source.width_mm / 1000, source.depth_mm / 1000];
  const side = (hand: "left" | "right") => {
    const ground = studyFloor(source, width, depth, hand, source.upper && 1);
    const upper = source.upper && studyFloor(source.upper, width, depth, hand, 2);
    return { ...ground, ...(upper && { upper }),
      interior_total_m2: ground.areas_m2.interior + (upper?.areas_m2.interior ?? 0) };
  };
  return {
    archetype_id: id, catalog_version: source.catalog_version, status: "PRELIMINARY_HOLD",
    profile: source.profile ?? "single", parking_count: source.parking_count, primary_hand: "left",
    width_m: width, depth_m: depth, wall_mm: 150, lot: "NEEDS_REVIEW",
    required_width_m: id === "SC-1F-HIP" ? 15.5 : 13.5, required_depth_m: id === "SC-1F-HIP" ? 17 : 18,
    sides: { left: side("left"), right: side("right") },
  };
}

/** Measure the printed names of a frame study in screen pixels, with the font on the page. */
async function readStudyPlan(plan: Locator, names: string[]) {
  return plan.evaluate((element, names) => {
    type Box = { left: number; top: number; right: number; bottom: number };
    const svg = element as unknown as SVGSVGElement;
    const problems: string[] = [];
    const onScreen = (node: SVGGraphicsElement, box: Box): Box => {
      const matrix = node.getScreenCTM()!;
      const corners = [[box.left, box.top], [box.right, box.top], [box.right, box.bottom], [box.left, box.bottom]]
        .map(([x, y]) => new DOMPoint(x, y).matrixTransform(matrix));
      const xs = corners.map(({ x }) => x), ys = corners.map(({ y }) => y);
      return { left: Math.min(...xs), top: Math.min(...ys), right: Math.max(...xs), bottom: Math.max(...ys) };
    };
    const shape = (node: SVGGraphicsElement, grow = 0) => {
      const { x, y, width, height } = node.getBBox();
      return onScreen(node, { left: x - grow, top: y - grow, right: x + width + grow, bottom: y + height + grow });
    };
    const meet = (a: Box, b: Box) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
    const context = document.createElement("canvas").getContext("2d")!;
    // The drawn letters: their real width, and their height without the empty line space.
    const ink = (text: SVGTextElement) => {
      const style = getComputedStyle(text);
      context.font = `${style.fontWeight} 100px ${style.fontFamily}`;
      const letters = context.measureText(text.textContent!);
      const scale = parseFloat(style.fontSize) / 100;
      const { x, y, width } = text.getBBox();
      const baseline = y + letters.fontBoundingBoxAscent * scale;
      return onScreen(text, { left: x, right: x + width,
        top: baseline - letters.actualBoundingBoxAscent * scale, bottom: baseline + letters.actualBoundingBoxDescent * scale });
    };

    const groups = [...svg.querySelectorAll<SVGGElement>(":scope > g")];
    const rooms = groups.filter(group => group.querySelector(":scope > title"));
    const stairs = groups.filter(group => !rooms.includes(group))
      .flatMap(group => [...group.querySelectorAll("polygon")]).map(polygon => shape(polygon));
    const cuts = [...svg.querySelectorAll<SVGLineElement>(":scope > line")]
      .map(line => shape(line, parseFloat(getComputedStyle(line).strokeWidth) / 2));
    const figure = svg.closest("figure")!;
    const frame = svg.getBoundingClientRect();
    const key = [...figure.querySelectorAll("li")];
    const list = [...svg.closest(".study-grid")!.querySelectorAll(".study-rooms button")];
    if (rooms.length !== names.length) problems.push(`${rooms.length} rooms are drawn`);
    let named = 0;
    rooms.forEach((room, index) => {
      const name = names[index]!, number = String(index + 1), row = `${number} · ${name}`;
      const texts = [...room.querySelectorAll("text")];
      const lines = texts.map(text => text.textContent!);
      const inPlan = (lines.length === 1 && lines[0] === row)
        || (lines.length > 1 && lines[0] === `#${number}` && lines.slice(1).join("") === name);
      if (inPlan) named += 1;
      if (!inPlan && !(lines.length === 1 && lines[0] === number)) problems.push(`${row}: no number in the plan`);
      if (key.filter(item => item.textContent === row).length !== (inPlan ? 0 : 1))
        problems.push(`${row}: the full name is not shown once in the plan or its key`);
      if (list[index]?.firstElementChild?.textContent !== row) problems.push(`${row}: not in the room list`);
      const walls = shape(room.querySelector("polygon")!);
      const boxes = texts.map(ink);
      boxes.forEach((box, i) => {
        const at = `${row}, "${lines[i]}" ${JSON.stringify(box)}`;
        const style = getComputedStyle(texts[i]!);
        const size = parseFloat(style.fontSize) * svg.getScreenCTM()!.a;
        if (size < 13.9 || size > 16.1 || Number(style.fontWeight) < 700) problems.push(`${at}: ${size}px, weight ${style.fontWeight}`);
        if (box.left < walls.left || box.right > walls.right || box.top < walls.top || box.bottom > walls.bottom)
          problems.push(`${at}: crosses the wall ${JSON.stringify(walls)}`);
        if (stairs.some(stair => meet(box, stair))) problems.push(`${at}: on the stair`);
        if (cuts.some(cut => meet(box, cut))) problems.push(`${at}: on a door or window`);
        if (boxes.some((other, j) => j > i && meet(box, other))) problems.push(`${at}: on its next line`);
      });
    });
    key.forEach((item, index) => {
      const box = item.getBoundingClientRect(), around = figure.getBoundingClientRect();
      if (parseFloat(getComputedStyle(item).fontSize) < 16 || box.height === 0
        || box.left < around.left - 1 || box.right > around.right + 1 || box.top < frame.bottom
        || (index === 0 && box.top > frame.bottom + 40)) problems.push(`key "${item.textContent}": ${JSON.stringify(box)}`);
    });
    return { problems, named, keyed: key.length, stairs: stairs.length, width: frame.width };
  }, names);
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

/** A name is large enough to read and no part of it is cut off in its own box. */
async function expectFullName(
  locator: Locator,
  label: string,
  smallestFont: number,
): Promise<void> {
  const box = await locator.evaluate((element) => ({
    scrollWidth: element.scrollWidth,
    clientWidth: element.clientWidth,
    scrollHeight: element.scrollHeight,
    clientHeight: element.clientHeight,
    lineHeight: getComputedStyle(element).lineHeight,
    fontSize: parseFloat(getComputedStyle(element).fontSize),
  }));
  const measured = `${label}: ${JSON.stringify(box)}`;
  expect(box.scrollWidth, measured).toBeLessThanOrEqual(box.clientWidth + 1);
  expect(box.scrollHeight, measured).toBeLessThanOrEqual(box.clientHeight + 1);
  expect(box.fontSize, measured).toBeGreaterThanOrEqual(smallestFont);
}

/** The whole element is on the screen and nothing lies over it. */
async function expectUncovered(locator: Locator): Promise<void> {
  await expect
    .poll(() =>
      locator.evaluate((element) => {
        const box = element.getBoundingClientRect();
        const points = [
          [box.left + 4, box.top + 4],
          [box.right - 4, box.top + 4],
          [box.left + box.width / 2, box.top + box.height / 2],
          [box.left + 4, box.bottom - 4],
          [box.right - 4, box.bottom - 4],
        ] as const;
        return (
          box.left >= 0 &&
          box.top >= 0 &&
          box.right <= window.innerWidth &&
          box.bottom <= window.innerHeight &&
          points.every(([x, y]) => element.contains(document.elementFromPoint(x, y)))
        );
      }),
    )
    .toBe(true);
}

test.describe("SCAFFOLD frontend smoke", () => {
  test("configured Brief previews locally, cancels and submits one reviewed card with the original text", async ({ page }, info) => {
    const calls = await mockScaffoldApi(page);
    const runs: string[] = [];
    page.on("request", req => {
      if (req.method() === "POST" && /\/(?:design-)?runs(?:\?|$)/.test(req.url())) runs.push(req.url());
    });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.route("**/configuration-preview", async route => {
      const { fields } = route.request().postDataJSON();
      const edited = fields["program.parking_count"];
      await fulfillJson(route, {
        rows: [{ group: "รูปแบบและการใช้งาน", path: "program.parking_count", label: "ที่จอดรถ",
          unit: "คัน", required: true, options: [], saved: null, text: null, value: edited ?? null, conflict: false }],
        review: { required: 1, confirmed: [], draft: edited == null ? [] : ["ที่จอดรถ"], missing: edited == null ? ["ที่จอดรถ"] : [],
          questions: [], effects: ["รูปแบบและการใช้งาน"], preliminary: false,
          pilot: { archetype_id: "SC-1F-MUJI", catalog_version: "1.0.1",
            frame_study: "fixed-frame-1217-v1", footprint_width_m: 10.5, footprint_depth_m: 10.5 } },
        area: null, conflicts: [], unresolved: [],
      });
    });
    await page.goto(`/projects/${projectId}/brief`);
    const prompt = page.getByTestId("brief-input");
    await prompt.fill("ขอพื้นที่สำหรับคุณแม่");
    const open = page.getByRole("button", { name: "ปรับแบบด้วยการ์ด" });
    await open.click();
    const dialog = page.getByRole("dialog", { name: "ตั้งค่าบ้าน" });
    await dialog.getByLabel("ที่จอดรถ · คัน").fill("1");
    await dialog.getByRole("button", { name: "ยกเลิก" }).click();
    await expect(prompt).toHaveValue("ขอพื้นที่สำหรับคุณแม่");
    expect(calls.filter(call => call.endsWith("/turns"))).toHaveLength(0);
    await open.click();
    await expect(dialog).toContainText("ยังขาด ที่จอดรถ");
    await dialog.getByLabel("ที่จอดรถ · คัน").fill("0");
    await dialog.getByRole("button", { name: "ทวนผลกระทบ" }).click();
    await expect(dialog).toContainText("ร่าง 1 · ขาด 0");
    await expect(dialog).toContainText("หลังคา การจัดห้อง และที่จอดรถ");
    const pilot = dialog.getByRole("group", { name: /SC-1F-MUJI/ });
    const radios = pilot.getByRole("radio");
    await expect(radios).toHaveCount(3);
    for (const width of [375, 1440]) {
      await page.setViewportSize({ width, height: width === 375 ? 812 : 900 });
      await pilot.scrollIntoViewIfNeeded();
      for (const radio of await radios.all()) {
        const aligned = await radio.evaluate(input => {
          const dot = input.getBoundingClientRect();
          const text = input.nextElementSibling!.getBoundingClientRect();
          const group = input.closest("fieldset")!;
          return dot.width > 0 && dot.right < text.left &&
            Math.abs(dot.top + dot.height / 2 - text.top - text.height / 2) < 2 &&
            group.scrollWidth <= group.clientWidth + 1;
        });
        expect(aligned, `Pilot choice must fit beside its label at ${width}px`).toBe(true);
      }
      await pilot.getByText("ใช้ผังทดลอง จอดซ้าย", { exact: true }).click();
      await expect(pilot.getByRole("radio", { name: /จอดซ้าย/ })).toBeChecked();
      await pilot.getByRole("radio", { name: /จอดซ้าย/ }).press("ArrowDown");
      await expect(pilot.getByRole("radio", { name: /จอดขวา/ })).toBeChecked();
      await page.screenshot({ path: info.outputPath(`pilot-${width}.png`) });
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await dialog.getByRole("button", { name: "กลับไปแก้" }).click();
    await expect(dialog.getByLabel("ที่จอดรถ · คัน")).toHaveValue("0");
    await dialog.getByRole("button", { name: "ทวนผลกระทบ" }).click();
    expect(calls.filter(call => call.endsWith("/turns"))).toHaveLength(0);
    await expect(dialog).toContainText("0 คัน");
    await expect(pilot.getByRole("radio", { name: /อ้างอิงเท่านั้น/ })).toBeChecked();
    await expect(dialog).toContainText("ยังไม่อนุมัติการก่อสร้าง");
    expect(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy();
    await page.screenshot({ path: info.outputPath("review.png") });
    const request = page.waitForRequest(req => req.url().endsWith("/turns"));
    await dialog.getByRole("button", { name: "ยืนยันส่งร่าง" }).click();
    expect((await request).postDataJSON()).toEqual({
      conversation_id: null, preliminary: true,
      input: { type: "text", content: "ขอพื้นที่สำหรับคุณแม่" },
      configuration: { fields: { "program.parking_count": 0 }, resolved: [] },
    });
    await expect(dialog).toHaveCount(0);
    expect(calls.filter(call => call.endsWith("/turns"))).toHaveLength(1);
    expect(runs).toEqual([]);
  });

  test("desktop navigation closes on Escape, outside click and selection without blocking Brief", async ({ page }) => {
    await mockScaffoldApi(page);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/projects/" + projectId + "/brief");
    const menu = page.locator(".navigation-toggle");
    const sidebar = page.getByRole("complementary", { name: "Project pages" });
    const cards = page.getByRole("button", { name: "ปรับแบบด้วยการ์ด" });
    await page.mouse.move(2, 210);
    await expect(sidebar).toBeHidden();
    await menu.click();
    await expect(sidebar).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(menu).toBeFocused();
    await expect(sidebar).toBeHidden();
    await menu.click();
    await page.locator(".global-search input").click();
    await expect(sidebar).toBeHidden();
    await menu.click();
    await sidebar.getByRole("link", { name: "Brief Mode" }).click();
    await expect(sidebar).toBeHidden();
    await cards.click();
    await expect(page.getByRole("dialog").getByLabel("ข้อความอิสระ")).toBeVisible();
  });

  for (const width of [768, 390]) {
    test("inline menu leaves Brief usable at " + width, async ({ page }) => {
      await mockScaffoldApi(page);
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript(() => {
        const stops = new Set<number>();
        Object.assign(window, { stops });
        const note = () => {
          stops.add(Math.round(window.scrollY));
          requestAnimationFrame(note);
        };
        note();
      });
      await page.goto("/projects/" + projectId + "/brief");
      await expect(page.locator(".navigation-toggle")).toBeHidden();
      await expect(page.getByRole("complementary", { name: "Project pages" })).toBeVisible();
      await page.getByRole("button", { name: "ปรับแบบด้วยการ์ด" }).click();
      await expect(page.getByRole("dialog").getByLabel("ข้อความอิสระ")).toBeVisible();
      // The page opens at its place. While it glided there, a press could miss the button.
      const stops = await page.evaluate(() => (window as unknown as { stops: Set<number> }).stops.size);
      expect(stops).toBeLessThan(6);
    });
  }

  test("logout then revisit does not refresh a deleted cookie", async ({ page }) => {
    const calls = await mockScaffoldApi(page);
    await page.route("**/api/v1/auth/logout", route => fulfillJson(route, { message: "ok" }));
    await page.goto("/projects/" + projectId + "/brief");
    await page.getByRole("button", { name: "ออกจากระบบ" }).click();
    await expect(page).toHaveURL(/\/login$/);
    await page.goto("/projects/" + projectId + "/brief");
    await expect(page).toHaveURL(/\/login$/);
    expect(calls.filter(call => call.endsWith("/auth/refresh"))).toHaveLength(1);
  });

  test("a real refresh quota error stays distinct from an expired session", async ({ page }) => {
    await mockScaffoldApi(page);
    await page.route("**/api/v1/auth/refresh", route => fulfillJson(route, { detail: "rate limited" }, 429));
    await page.goto("/projects/" + projectId + "/brief");
    await expect(page.getByRole("alert")).toContainText("ตรวจสอบเซสชันบ่อยเกินไป");
    await expect(page).toHaveURL(/\/brief$/);
  });

  test("gallery Back restores the exact workspace URL after a theme switch", async ({ page }) => {
    const calls = await mockScaffoldApi(page);
    await page.goto("/catalog?theme=day&q=cement#materials");
    const origin = page.url();
    const menu = page.getByRole("button", { name: "Open project navigation" });
    await menu.focus();
    await menu.press("Enter");
    await page.getByRole("link", { name: "คลังแบบบ้าน" }).click();
    await page.getByRole("button", { name: "Night CAD" }).click();
    await expect(page.locator(".house-gallery")).toHaveAttribute("data-theme", "night");
    await page.getByText("ย้อนกลับ", { exact: true }).click();
    await expect(page).toHaveURL(origin);
    await expect(page.locator(".app-shell")).toHaveAttribute("data-theme", "day");
    expect(calls.filter(call => call.startsWith("POST") && !call.endsWith("/auth/refresh"))).toEqual([]);
  });

  test("only submitting the existing form creates a project, even if reference storage fails", async ({ page }) => {
    const calls = await mockScaffoldApi(page);
    const submitted: unknown[] = [];
    await page.route("**/api/v1/projects", async route => {
      if (route.request().method() !== "POST") return route.fallback();
      const body = route.request().postDataJSON();
      submitted.push(body);
      await fulfillJson(route, { ...body, id: projectId, status: "draft" }, 201);
    });
    await page.goto("/houses");
    await page.getByRole("button", { name: /เลือกภาพนี้/ }).first().click();
    await page.getByTestId("picker-create-button").click();
    await page.getByTestId("project-name-input").fill("My garden");
    await page.getByTestId("project-code-input").fill("GARDEN-1");
    expect(submitted).toHaveLength(0);
    await page.evaluate(() => {
      Object.defineProperty(window, "sessionStorage", { get() { throw new Error("blocked"); } });
    });
    await page.getByTestId("create-project-submit").click();
    await expect(page.getByRole("alert")).toContainText("บันทึกภาพในแท็บนี้ไม่ได้");
    await page.getByRole("link", { name: "ไป Brief โดยไม่แนบภาพ" }).click();
    await expect(page.getByTestId("brief-input")).toBeVisible();
    expect(submitted).toEqual([{ name: "My garden", code: "GARDEN-1", owner_id: "user-e2e", status: "draft" }]);
    expect(calls.filter(call => call.startsWith("POST") && !call.endsWith("/auth/refresh"))).toEqual([]);
  });

  test("gallery opens every choice without creating a project and saves only a scoped reference", async ({ page }) => {
    const calls = await mockScaffoldApi(page);
    await page.goto("/houses");
    const cards = page.locator("[data-house]");
    await expect(cards).toHaveCount(13);
    const dialog = page.getByRole("dialog");
    for (const card of await cards.all()) {
      await card.scrollIntoViewIfNeeded();
      const id = await card.getAttribute("data-house");
      await card.getByRole("button", { name: /เลือกภาพนี้/ }).click();
      await expect(dialog).toContainText(id!);
      await expect(dialog.getByTestId(`project-picker-item-${projectId}`)).toBeVisible();
      await dialog.getByRole("button", { name: "กลับไปเลือกภาพ" }).click();
    }
    expect(await page.evaluate(() => Object.keys(sessionStorage).filter(k => k.startsWith("scaffold.house.")))).toEqual([]);
    await cards.first().getByRole("button", { name: /เลือกภาพนี้/ }).click();
    await dialog.getByText(projectName, { exact: true }).click();
    await expect(page).toHaveURL(/\/projects\/e2e-project\/brief$/);
    const draft = page.getByRole("group", { name: "ภาพแนวคิดในร่าง" });
    await expect(draft).toContainText("SC-1F-MUJI");
    await expect(draft).toContainText("CONCEPT_REFERENCE_ONLY");
    const key = 'scaffold.house.v1.["user-e2e","e2e-project"]';
    expect(await page.evaluate(k => JSON.parse(sessionStorage.getItem(k)!), key)).toEqual({
      archetype_id: "SC-1F-MUJI", catalog_version: "1.0.1", visual_reference_status: "CONCEPT_REFERENCE_ONLY",
    });
    await page.reload();
    await expect(draft).toContainText("SC-1F-MUJI");
    await page.route("**/configuration-preview", async route => {
      expect(route.request().postDataJSON().reference.archetype_id).toBe("SC-1F-MUJI");
      await fulfillJson(route, {
        rows: [], conflicts: [], unresolved: [], area: null,
        review: { required: 0, confirmed: [], draft: [], missing: [], questions: [],
          effects: [], preliminary: false, interior: {
            archetype_id: "SC-1F-MUJI", basis: "CATALOG_INTERIOR_BEFORE_WALLS",
            catalog_target_m2: 105, carport_m2: 16.5, assumed_open_terrace_m2: 0,
            interior_ceiling_m2: 93.75, minimum_shortfall_m2: 11.25, requires_plan_measurement: true,
          } },
      });
    });
    await page.getByRole("button", { name: "ปรับแบบด้วยการ์ด" }).click();
    const area = page.getByRole("group", { name: "ตรวจพื้นที่แบบอ้างอิง" });
    await expect(area).toContainText("ไม่เกิน 93.75");
    await expect(area).toContainText("ขาดอย่างน้อย 11.25");
    await expect(area).not.toContainText("ระเบียง");
    await page.getByRole("button", { name: "ยกเลิก" }).click();
    await page.getByTestId("brief-input").fill("เก็บข้อความเดิม");
    await draft.getByLabel("เปลี่ยนภาพแนวคิด").selectOption("SC-2F-HIP");
    await expect(draft).toContainText("SC-2F-HIP");
    await draft.getByRole("button", { name: "ล้างภาพ" }).click();
    await expect(draft).toHaveCount(0);
    await expect(page.getByTestId("brief-input")).toHaveValue("เก็บข้อความเดิม");
    expect(await page.evaluate(k => sessionStorage.getItem(k), key)).toBeNull();
    expect(calls.filter(call => !call.startsWith("GET") && !call.endsWith("/auth/refresh"))).toEqual([]);
  });

  for (const [width, height, columns] of [[1440, 900, 3], [768, 1024, 2], [390, 844, 1]] as const) {
    test(`gallery at ${width}px keeps both themes scoped and legible`, async ({ page }, info) => {
      await mockScaffoldApi(page);
      await page.setViewportSize({ width, height });
      await page.goto("/houses");
      const gallery = page.locator(".house-gallery");
      await expect(gallery).toHaveAttribute("data-theme", "day");
      await expect(gallery.locator("[data-house]")).toHaveCount(13);
      await expect(gallery.locator(".house-expand").first()).toBeVisible();
      await expect(page.locator(".house-grid")).toHaveCSS("display", "grid");
      expect(await page.locator(".house-grid").evaluate(grid =>
        getComputedStyle(grid).gridTemplateColumns.split(" ").length)).toBe(columns);
      for (const theme of ["day", "night"]) {
        if (theme === "night") await page.getByRole("button", { name: "Night CAD" }).click();
        await expect(gallery).toHaveAttribute("data-theme", theme);
        await page.screenshot({ path: info.outputPath(`houses-${width}-${theme}.png`) });
        await page.getByRole("button", { name: "ตัวกรอง" }).click();
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
        const contrast = await gallery.evaluate(root => {
          const luminance = (color: string) => (color.match(/\d+/g) ?? []).slice(0, 3).reduce((total, n, i) => {
            const v = Number(n) / 255;
            return total + [0.2126, 0.7152, 0.0722][i]! * (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
          }, 0);
          return ["h1", "article h2", "article p", ".house-warning", "article small"].map(selector => {
            const el = root.querySelector(selector)!;
            const fg = luminance(getComputedStyle(el).color);
            const bg = luminance(getComputedStyle(el.closest("article") ?? root).backgroundColor);
            return (Math.max(fg,bg) + 0.05) / (Math.min(fg,bg) + 0.05);
          });
        });
        expect(Math.min(...contrast)).toBeGreaterThanOrEqual(4.5);
        await page.keyboard.press("Tab");
        await expect(page.getByLabel("จำนวนชั้น")).toBeFocused();
        await expect(page.getByLabel("จำนวนชั้น")).toHaveCSS("outline-style", "solid");
        await page.getByRole("button", { name: "ตัวกรอง" }).click();
      }
      await page.reload();
      await expect(gallery).toHaveAttribute("data-theme", "night");
      await page.goto("/houses?theme=day");
      await expect(gallery).toHaveAttribute("data-theme", "day");
      await page.goto("/brief");
      await expect(page.locator(".app-shell")).toHaveAttribute("data-theme", "night");
      await page.goto("/catalog?theme=day");
      await expect(page.locator(".app-shell")).toHaveAttribute("data-theme", "day");
    });
  }

  test("gallery filters the manifest, supports keys, zoom, swipe and no matches", async ({ page }) => {
    const calls = await mockScaffoldApi(page);
    await page.goto("/houses");
    const cards = page.locator("[data-house]");
    await expect(cards).toHaveCount(13);
    await expect(page.getByText("SC-2F-COMPACT")).toHaveCount(0);
    await cards.last().scrollIntoViewIfNeeded();
    await expect(cards.last().locator("img")).toHaveJSProperty("complete", true);
    const open = cards.first().getByRole("button", { name: /ดูภาพ/ });
    await open.click();
    const preview = page.getByRole("dialog");
    await expect(preview).toContainText("SC-1F-MUJI");
    await page.keyboard.press("ArrowRight");
    await expect(preview).toContainText("SC-1F-NORDIC");
    await preview.getByRole("button", { name: "ขยายภาพ" }).click();
    expect(await preview.locator(".house-zoom").evaluate(el => el.scrollWidth > el.clientWidth)).toBe(true);
    await preview.getByRole("button", { name: "ย่อภาพ" }).click();
    await preview.locator("img").evaluate(el => {
      for (const [name, x] of [["touchstart", 40], ["touchend", 240]] as const) {
        const touch = new Touch({ identifier: 1, target: el, clientX: x, clientY: 50 });
        el.dispatchEvent(new TouchEvent(name, { bubbles: true, touches: [touch], changedTouches: [touch] }));
      }
    });
    await expect(preview).toContainText("SC-1F-MUJI");
    await page.keyboard.press("Escape");
    await expect(open).toBeFocused();
    await page.getByRole("button", { name: "ตัวกรอง" }).click();
    await page.getByLabel("จำนวนชั้น").selectOption("1");
    await expect(cards).toHaveCount(6);
    await page.getByLabel("ห้องนอน").selectOption("2");
    await expect(cards).toHaveCount(1);
    await page.getByLabel("ที่จอดรถ").selectOption("2");
    await expect(page.getByText(/ไม่พบแบบบ้าน/)).toBeVisible();
    await page.getByText("ล้างตัวกรอง").click();
    await page.getByRole("combobox", { name: "สไตล์" }).selectOption("ร่วมสมัยปั้นหยา");
    await page.getByRole("combobox", { name: "หลังคา" }).selectOption("ปั้นหยา");
    await page.getByLabel("เป้าหมายไม่เกิน").selectOption("128");
    await page.getByLabel("ที่ดินไม่เกิน").selectOption("59.5");
    await expect(cards).toHaveCount(1);
    await expect(cards).toHaveAttribute("data-house", "SC-1F-HIP");
    await expect(page.getByLabel("งบประมาณ")).toBeDisabled();
    expect(calls.filter(call => call.startsWith("POST") && !call.endsWith("/auth/refresh"))).toEqual([]);
  });

  test("gallery contains slow and broken photos and rejects stale catalog data", async ({ page }) => {
    await mockScaffoldApi(page);
    let release!: () => void;
    const hold = new Promise<void>(resolve => { release = resolve; });
    await page.route("**/SC-1F-MUJI.jpg", async route => { await hold; await route.abort(); });
    await page.goto("/houses", { waitUntil: "domcontentloaded" });
    const first = page.locator("[data-house]").first();
    await expect(first.getByText("กำลังโหลดภาพ…")).toBeVisible();
    await expect(first.getByRole("button", { name: /เลือกภาพนี้/ })).toBeDisabled();
    release();
    await expect(first.getByText("ภาพไม่พร้อมใช้งาน")).toBeVisible();
    await expect(first.getByRole("button", { name: /เลือกภาพนี้/ })).toBeDisabled();
    await expect(page.locator("[data-house]")).toHaveCount(13);
    await page.route("**/archetypes/v2/manifest.json", route => fulfillJson(route, { catalog_version: "0" }));
    await page.reload();
    await expect(page.getByRole("alert")).toContainText("เปิดคลังไม่ได้");
    await expect(page.getByRole("link", { name: "ข้ามไป Brief" })).toBeVisible();
  });

  test("gallery supports 9-view SC-2F-KAZE detail selection (view 09) through Brief draft and preview", async ({ page }, info) => {
    const calls = await mockScaffoldApi(page);
    await page.goto("/houses");
    const kazeCard = page.locator('[data-house="SC-2F-KAZE"]');
    await kazeCard.scrollIntoViewIfNeeded();
    await expect(kazeCard).toBeVisible();
    await kazeCard.getByRole("button", { name: /ดูภาพ/ }).click();
    const preview = page.getByRole("dialog");
    const viewButtons = preview.locator("[data-view-id]");
    await expect(viewButtons).toHaveCount(9);
    const order = await viewButtons.evaluateAll(nodes => nodes.map(el => el.getAttribute("data-view-id")));
    expect(order).toEqual(["01", "02", "03", "06", "05", "04", "07", "08", "09"]);
    await preview.locator('[data-view-id="09"]').click();
    await expect(preview).toContainText("มุม 09");
    await preview.getByRole("button", { name: /เลือกภาพนี้สำหรับ Brief/ }).click();
    const chooseDialog = page.getByRole("dialog");
    await expect(chooseDialog).toContainText("SC-2F-KAZE");
    await expect(chooseDialog).toContainText("มุมที่เลือก: 09");
    await chooseDialog.getByText(projectName, { exact: true }).click();
    await expect(page).toHaveURL(/\/projects\/e2e-project\/brief$/);
    const draft = page.getByRole("group", { name: "ภาพแนวคิดในร่าง" });
    await expect(draft).toContainText("SC-2F-KAZE");
    await expect(draft).toContainText("v2.0.0");
    await expect(draft).toContainText("มุม 09");
    const key = 'scaffold.house.v1.["user-e2e","e2e-project"]';
    expect(await page.evaluate(k => JSON.parse(sessionStorage.getItem(k)!), key)).toEqual({
      archetype_id: "SC-2F-KAZE",
      catalog_version: "2.0.0",
      visual_reference_status: "CONCEPT_REFERENCE_ONLY",
      selected_view_id: "09",
    });
    let seenPreviewRef: unknown = null;
    await page.route("**/configuration-preview", async route => {
      seenPreviewRef = route.request().postDataJSON().reference;
      await fulfillJson(route, {
        rows: [], conflicts: [], unresolved: [], area: null,
        review: {
          required: 0, confirmed: [], draft: [], missing: [], questions: [], effects: [], preliminary: false,
          reference: {
            archetype_id: "SC-2F-KAZE",
            catalog_version: "2.0.0",
            selected_view_id: "09",
            status: "CONCEPT_REFERENCE_ONLY",
            pilot_layout_supported: false,
            view_count: 9,
          },
        },
      });
    });
    await page.getByRole("button", { name: "ปรับแบบด้วยการ์ด" }).click();
    await expect.poll(() => seenPreviewRef).toEqual({
      archetype_id: "SC-2F-KAZE",
      catalog_version: "2.0.0",
      selected_view_id: "09",
    });
    await page.getByRole("button", { name: "ยกเลิก" }).click();
    await draft.getByLabel("เปลี่ยนมุมภาพอ้างอิง").selectOption("01");
    await expect(draft).toContainText("มุม 01");
    await draft.getByLabel("เปลี่ยนภาพแนวคิด").selectOption("SC-1F-MUJI");
    await expect(draft).toContainText("SC-1F-MUJI");
    expect(await page.evaluate(k => JSON.parse(sessionStorage.getItem(k)!), key)).toEqual({
      archetype_id: "SC-1F-MUJI",
      catalog_version: "1.0.1",
      visual_reference_status: "CONCEPT_REFERENCE_ONLY",
    });

    // The measured frame studies open from the same draft. The API sends rooms sorted by code.
    const studies = {
      "SC-1F-HIP": [["ห้องน้ำ 1", "ห้องน้ำ 2", "ห้องนอน 1", "ห้องนอน 2", "ห้องนอน 3", "รับประทานอาหาร",
        "ทางเดิน", "ครัว", "รับแขก", "โรงรถ", "เฉลียง 1", "ซักล้าง"]],
      "SC-2F-SHED": [
        ["ห้องน้ำ 1", "รับประทานอาหาร", "ทางเดิน", "ครัว", "รับแขก", "โรงรถ", "เฉลียง 1", "ซักล้าง"],
        ["ระเบียง 1", "ระเบียง 2", "ห้องน้ำ 2", "ห้องน้ำ 3", "ห้องนอน 1", "ห้องนอน 2", "ห้องนอน 3", "ทางเดิน"],
      ],
    };
    const desktop = page.viewportSize()!;
    for (const id of ["SC-1F-HIP", "SC-2F-SHED"] as const) {
      const study = await catalogStudy(id);
      await page.route("**/configuration-preview", async route => {
        expect(route.request().postDataJSON().reference).toEqual({ archetype_id: id, catalog_version: "1.0.1" });
        await fulfillJson(route, {
          rows: [], conflicts: [], unresolved: [], area: null,
          review: {
            required: 0, confirmed: [], draft: [], missing: [], questions: [], effects: [], preliminary: false,
            reference: { archetype_id: id, catalog_version: "1.0.1", status: "CONCEPT_REFERENCE_ONLY", pilot_layout_supported: false },
            frame_study: study,
          },
        });
      });
      await draft.getByLabel("เปลี่ยนภาพแนวคิด").selectOption(id);
      await expect(draft).toContainText(id);
      await page.getByRole("button", { name: "ปรับแบบด้วยการ์ด" }).click();
      const dialog = page.getByRole("dialog", { name: "ตั้งค่าบ้าน" });
      const plan = dialog.getByRole("img", { name: /^ผังร่าง/ });
      await expect(plan).toBeVisible();
      await expect(dialog).toContainText("HOLD");
      const inPlan: Record<string, number> = {};
      for (const [width, height] of [[390, 844], [1440, 900]] as const) {
        await page.setViewportSize({ width, height });
        for (const hand of ["จอดซ้าย", "จอดขวา"]) {
          await dialog.getByRole("button", { name: hand }).click();
          for (const [index, names] of studies[id].entries()) {
            if (studies[id].length > 1) await dialog.getByRole("button", { name: `ชั้น ${index + 1}`, exact: true }).click();
            await page.evaluate(async () => { await document.fonts.ready; });
            const label = `${id} ${hand} floor ${index + 1} at ${width}px`;
            await expect.poll(async () => (await readStudyPlan(plan, names)).problems, { message: label, timeout: 10_000 }).toEqual([]);
            const shown = await readStudyPlan(plan, names);
            expect(shown.named, label).toBeGreaterThan(0);
            expect(shown.stairs > 0, label).toBe(id === "SC-2F-SHED");
            if (id === "SC-2F-SHED") await expect(dialog).toContainText("ยังวัดระยะเหนือศีรษะไม่ได้");
            const before = inPlan[hand + index];
            if (before === undefined) {
              inPlan[hand + index] = shown.named;
              // On a phone the narrow HIP bathrooms use their number and the key.
              if (id === "SC-1F-HIP") expect(shown.keyed, label).toBeGreaterThan(0);
            } else expect(shown.named, label).toBeGreaterThanOrEqual(before);
            const snapshot = `study-${id}-${hand === "จอดซ้าย" ? "left" : "right"}-${index + 1}-${width}.png`;
            // Include the numbered key below the plan even when a room only fits its number.
            await dialog.locator(".brief-study figure").screenshot({
              path: process.env.CI ? `../../_cb_live_report/${snapshot}` : info.outputPath(snapshot),
            });
          }
        }
        expect(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth + 1), `${id} at ${width}px`).toBe(true);
      }
      await page.setViewportSize(desktop);
      await dialog.getByRole("button", { name: "ยกเลิก" }).click();
    }
    await draft.getByRole("button", { name: "ล้างภาพ" }).click();
    await expect(draft).toHaveCount(0);
    expect(calls.filter(call => !call.startsWith("GET") && !call.endsWith("/auth/refresh"))).toEqual([]);
  });

  test("houses is optional, protected and read-only before project choice", async ({ page }) => {
    const calls = await mockScaffoldApi(page);
    await page.goto("/brief");
    await page.getByRole("link", { name: "เลือกภาพจากคลังแบบบ้าน" }).click();
    await expect(page).toHaveURL(/\/houses$/);
    await expect(page.getByRole("heading", { name: "คลังแบบบ้าน" })).toBeVisible();
    await page.getByRole("button", { name: "ย้อนกลับ" }).click();
    await expect(page).toHaveURL(/\/brief$/);
    await page.goto("/houses");
    await page.getByRole("button", { name: "ย้อนกลับ" }).click();
    await expect(page).toHaveURL(new URL("/", page.url()).href);
    await page.goto("/houses");
    await page.getByRole("link", { name: "ข้ามไป Brief" }).click();
    await expect(page.getByTestId("project-picker")).toBeVisible();
    expect(calls.filter(call => call.startsWith("POST") && !call.endsWith("/auth/refresh"))).toEqual([]);
    await page.route("**/api/v1/auth/refresh", route => fulfillJson(route, {}, 401));
    await page.goto("/houses");
    await expect(page).toHaveURL(/\/login$/);
  });

  test("loads protected core routes with mocked API and no 1024px horizontal overflow", async ({
    page,
  }) => {
    await mockScaffoldApi(page);
    await page.setViewportSize({ height: 768, width: 1024 });

    const routes = [
      { path: "/", visibleText: projectName },
      { path: "/catalog?theme=day", visibleText: "ปูนโครงสร้าง" },
      {
        path: `/projects/${projectId}/brief?theme=day`,
        visibleText: "Natural language to BIM draft",
      },
      {
        path: `/projects/${projectId}/canvas?theme=day`,
        visibleText: "Spec v1",
      },
      {
        path: `/projects/${projectId}/documents?theme=day`,
        visibleText: "Owner Summary",
      },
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
    expect(calls.some((call) => call.includes("/api/v1/api/v1"))).toBe(false);
  });

  test("renders Phase 11B brief, canvas, and document contracts from API responses", async ({
    page,
  }) => {
    const calls = await mockScaffoldApi(page);

    await page.goto(`/projects/${projectId}/brief?theme=day`);
    await page
      .getByTestId("brief-input")
      .fill(
        "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. หันหน้าทิศเหนือ งบ 2.5 ล้าน",
      );
    await page.getByTestId("brief-send-button").click();
    await expect(
      page.getByText("Brief mapped into BIM parameters."),
    ).toBeVisible();
    await expect(page.getByText("50 sq.wah")).toBeVisible();
    await expect(page.getByText("2.5M THB").first()).toBeVisible();
    await expect(page.getByText("AI service spec")).toBeVisible();

    await page.goto(`/projects/${projectId}/canvas?theme=day`);
    await expect(page.getByTestId("canvas-workbench")).toBeVisible();
    await expect(page.getByText("Living").first()).toBeVisible();

    await page.goto(`/projects/${projectId}/documents?theme=day`);
    await expect(page.getByTestId("documents-browser")).toBeVisible();
    await expect(page.getByText("Owner Summary")).toBeVisible();
    // Opening the modal precedes the asynchronous preview download.
    const preview = page.waitForResponse(
      "**/api/v1/exports/export-owner-summary/download",
    );
    await page.getByRole("button", { name: "Preview" }).first().click();
    expect((await preview).status()).toBe(200);
    await expect(page.getByRole("dialog")).toBeVisible();

    expect(calls).toContain(`POST /api/v1/brief/projects/${projectId}/turns`);
    expect(calls).toContain(`GET /api/v1/projects/${projectId}/canvas-data`);
    expect(calls).toContain("GET /api/v1/design-runs/run-e2e/exports");
    expect(calls).toContain(
      "GET /api/v1/exports/export-owner-summary/download",
    );
    expect(calls.some((call) => call.includes("/api/v1/api/v1"))).toBe(false);

    // Long names on a phone, a phone on its side and a desktop.
    const longProject = "บ้าน-".padEnd(255, "LongProjectName");
    const longFile = `${"long-file-name-".repeat(12)}V12.ifc`;
    const lastLine = "END-ISO-10303-21;";
    const mixedTitle =
      "แบบขยายเสาเอ็นและทับหลัง ชั้นที่ 2 ผู้รับน้ำหนัก Stiffener Column & Lintel Details";
    await page.route(`**/api/v1/projects/${projectId}/schedule`, (route) =>
      fulfillJson(route, {
        design_run_id: "run-e2e",
        project_id: projectId,
        project_name: longProject,
        rows: [],
      }),
    );
    await page.route("**/api/v1/design-runs/run-e2e/exports", (route) =>
      fulfillJson(route, [
        {
          document_code: "BIM-MODEL",
          document_name: "BIM Model (IFC4)",
          exported_at: "2026-05-18T00:00:00Z",
          file_format: "ifc",
          file_size_bytes: 4096,
          id: "export-bim-model",
        },
      ]),
    );
    await page.route("**/api/v1/exports/export-bim-model/download", (route) =>
      route.fulfill({
        body: [
          ...Array.from({ length: 100 }, (_, index) => `#${index + 1}=IFCLABEL('line');`),
          lastLine,
        ].join("\n"),
        contentType: "text/plain",
        headers: { "content-disposition": `attachment; filename=${longFile}` },
      }),
    );
    for (const [width, height] of [[390, 844], [844, 390], [1440, 900]] as const) {
      await page.setViewportSize({ width, height });
      await page.goto(`/projects/${projectId}/documents?theme=day`);

      const summary = page.locator(".documents-summary");
      const name = summary.getByRole("heading", { name: longProject });
      await name.scrollIntoViewIfNeeded();
      await expectUncovered(name);
      const size = `${width}x${height}`;
      await expectFullName(name, `project name at ${size}`, 20);

      // The longest title of the catalog, then a longer one in Thai and English.
      const longCard = page
        .getByTestId("document-card")
        .filter({ has: page.getByText("A-24", { exact: true }) });
      const cardTitle = longCard.getByRole("heading");
      await expect(cardTitle).toHaveText("Stiffener Column & Lintel Details");
      for (const title of [null, mixedTitle]) {
        // Only the text changes here. The page itself has no Thai titles yet.
        await cardTitle.evaluate((element, text) => {
          if (text) element.textContent = text;
          element.scrollIntoView({ block: "center" });
        }, title);
        await expectUncovered(cardTitle);
        await expectFullName(cardTitle, `card title at ${size}`, 18);
        const code = longCard.locator(".document-code");
        await code.evaluate((element) => element.scrollIntoView({ block: "center" }));
        await expect(code).toHaveText("A-24");
        await expectUncovered(code);
        const action = longCard.getByRole("button");
        await action.evaluate((element) => element.scrollIntoView({ block: "center" }));
        await expectUncovered(action);
      }

      const open = page
        .getByTestId("document-card")
        .filter({ has: page.getByText("BIM-MODEL", { exact: true }) })
        .getByRole("button", { name: "Preview" });
      await open.scrollIntoViewIfNeeded();
      // The summary may follow the reader, but must leave room for the cards.
      expect(
        await summary.evaluate((element) => element.getBoundingClientRect().bottom),
      ).toBeLessThan(height / 2);
      await open.click();

      const dialog = page.getByRole("dialog");
      const text = dialog.locator(".text-export-preview");
      const body = dialog.locator(".document-preview-body");
      const close = dialog.getByRole("button", { name: "Close" });
      const save = dialog.getByRole("button", { name: `Download ${longFile}` });
      await expect(text).toContainText(lastLine);
      const previewTitle = dialog.locator("#document-preview-title");
      await expect(previewTitle).toHaveText("BIM Model (IFC4)");
      await expectUncovered(previewTitle);
      await expectFullName(previewTitle, `preview title at ${size}`, 20);
      // The checks below must also hold with a longer title in the header.
      await previewTitle.evaluate((element, title) => {
        element.textContent = title;
      }, mixedTitle);
      await expectUncovered(previewTitle);
      await expectFullName(previewTitle, `long preview title at ${size}`, 20);
      const run = dialog.locator(".document-preview-run");
      await expect(run).toContainText("RUN-E2E");
      await expectUncovered(run);
      await expectUncovered(close);
      await expectUncovered(save);

      // Scroll as a reader does. The last line must end up in clear view.
      await body.hover();
      await page.mouse.wheel(0, 20_000);
      await expect
        .poll(() =>
          text.evaluate((element, length) => {
            const content = element.firstChild as Text;
            const range = document.createRange();
            range.setStart(content, content.length - length);
            range.setEnd(content, content.length);
            const line = range.getBoundingClientRect();
            const footer = element.closest("section")!.querySelector("footer")!;
            return (
              line.bottom <= footer.getBoundingClientRect().top &&
              [line.top + 2, line.bottom - 2].every((y) =>
                element.contains(document.elementFromPoint(line.left + 4, y)),
              )
            );
          }, lastLine.length),
        )
        .toBe(true);
      expect(await body.evaluate((element) => element.clientHeight)).toBeGreaterThan(80);
      await expectUncovered(close);
      await expectUncovered(save);

      const saved = page.waitForEvent("download");
      await save.click();
      expect((await saved).suggestedFilename()).toBe(longFile);
      await close.click();
      await expect(dialog).toHaveCount(0);
    }
  });

  for (const missing of [0, 2]) {
    test(`Q28 shows the budget heading for ${missing} unmatched rates`, async ({ page }, info) => {
      await mockScaffoldApi(page);
      const unmatched = missing ? ["door.1", "door.2"] : [];
      await page.route(/\/api\/v1\/design-runs\/run-e2e\/boq\?include_review=true$/, (route) =>
        fulfillJson(route, {
          review: {
            run: "run-e2e", status: "PRELIMINARY", edition: "ab".repeat(32),
            prices: [], pending: [], scope: [], priced_count: 0, pending_count: 0,
            scope_open_count: 0, subtotal_thb: 0, included_thb: 0, vat_thb: 0, priced_total_thb: 0,
            boq_budget: {
              run: "run-e2e", payable: false, status: missing ? "INCOMPLETE" : "PROVISIONAL",
              unmatched, subtotal_thb: 415, project_total_thb: 0, vat_thb: 29.05, budget_total_thb: 444.05,
              items: [{
                ref: "ceiling.1", code: "ARCH-CEIL-GYP9", name: "ฝ้า 9 มม.", quantity: 1, unit: "m2",
                unit_price_thb: 415, total_price_thb: 415, source: "Q28", version: "Q28",
                basis: "พื้นที่ฝ้าสุทธิ", vat_basis: "VAT_EXCLUDED",
              }],
            },
          },
        }),
      );
      await page.goto(`/projects/${projectId}/documents?theme=day`);
      await page.getByRole("button", { name: "ดูราคาและงานที่ยังไม่รวม" }).click();
      const budget = page.getByRole("region", { name: "งบประมาณเบื้องต้น", exact: true });
      const expected = missing
        ? "ยอดเฉพาะส่วนที่มีอัตรารวมภาษี · INCOMPLETE"
        : "งบประมาณเบื้องต้นรวมภาษี · PROVISIONAL";
      await expect(budget.getByText(expected, { exact: true })).toBeVisible();
      if (missing) {
        await expect(budget.getByRole("alert")).toHaveText("ยังขาดราคา 2 รายการ · แสดงยอดบางส่วน");
        await expect(budget.getByText(/PROVISIONAL/)).toHaveCount(0);
      } else {
        await expect(budget.getByRole("alert")).toHaveCount(0);
      }
      const name = `q28-budget-missing-${missing}.png`;
      await budget.screenshot({ path: process.env.CI ? `../../_cb_live_report/${name}` : info.outputPath(name) });
    });
  }

  test("keeps an older model pinned between canvas and documents despite a newer schedule", async ({ page }) => {
    const calls = await mockScaffoldApi(page);
    const root = `/projects/${projectId}`;
    await page.goto(root + "/canvas?run_id=history-01");
    await expect(page.getByTestId("canvas-workbench")).toBeVisible();
    const documents = page.locator('a.nav-item[href*="/documents"]');
    await expect(documents).toHaveAttribute("href", root + "/documents?run_id=history-01");
    await page.getByRole("button", { name: "Open project navigation" }).press("Enter");
    await expect(documents).toBeVisible();
    await documents.focus();
    await documents.press("Enter");
    await expect(page.locator('[data-design-run-id="history-01"]')).toBeVisible();
    await expect(page.locator('a.nav-item[href*="/canvas"]')).toHaveAttribute("href", root + "/canvas?run_id=history-01");
    await expect.poll(() => calls.includes("GET /api/v1/design-runs/history-01/exports")).toBe(true);
    await page.getByRole("button", { name: "ดูราคาและงานที่ยังไม่รวม" }).click();
    await expect.poll(() => calls.some(call => call.includes("/design-runs/history-01/boq"))).toBe(true);
    expect(calls.some(call => call.includes("/design-runs/run-e2e/"))).toBe(false);
    await page.goto(root + "/documents?run_id=history-01&run_id=run-e2e");
    await expect(page.getByText("ระบุรุ่นแบบเพียงหนึ่งรุ่นต่อหน้า")).toBeVisible();
  });

  test("draws the systems of the open run from one layer menu", async ({ page }) => {
    await mockScaffoldApi(page);
    const plan = JSON.parse(
      JSON.stringify({
        ...samplePlan(),
        project_id: projectId,
        lineage: { design_run_id: "history-01", spec_id: "spec-e2e" },
      }).replaceAll('"f1"', '"floor-1"').replaceAll('"f2"', '"floor-2"'),
    ) as unknown;
    const asked: string[] = [];
    let ready = false;
    await page.route("**/bim/scene.json*", async (route) => {
      const url = new URL(route.request().url());
      asked.push(url.pathname + url.search);
      await (ready
        ? fulfillJson(route, plan)
        : fulfillJson(route, { detail: "Design run is not complete" }, 409));
    });
    const drawn = () => page.locator("[data-konva-id]").evaluateAll((nodes) =>
      nodes.map((node) => node.getAttribute("data-konva-id")!)
        .filter((id) => /^(lights|switches):/.test(id)).sort());

    await page.goto(`/projects/${projectId}/canvas?run_id=history-01&theme=day`);
    const menu = page.getByRole("region", { name: "ชั้นงานบนผัง" });
    const lights = menu.getByRole("checkbox", { name: "ดวงโคม", exact: true });
    const switches = menu.getByRole("checkbox", { name: "สวิตช์", exact: true });
    await expect(menu).toBeVisible();
    expect(asked).toEqual([]);

    // The keyboard works, and a failed load is told apart from an empty layer.
    await lights.focus();
    await lights.press("Space");
    await expect(menu.getByRole("alert")).toContainText("รุ่นนี้ยังคำนวณไม่เสร็จ");
    await expect(lights).toBeChecked();
    await expect(lights).toHaveAccessibleDescription("โหลดไม่ได้");
    expect(await drawn()).toEqual([]);
    ready = true;
    await menu.getByRole("button", { name: "ลองอีกครั้ง" }).press("Enter");
    await expect.poll(drawn).toEqual(["lights:l1"]);
    await expect(menu.getByRole("alert")).toHaveCount(0);

    // Several systems stay on together, and one goes off without the others.
    await switches.check();
    await expect.poll(drawn).toEqual(["lights:l1", "switches:s1"]);
    await lights.uncheck();
    await expect.poll(drawn).toEqual(["switches:s1"]);

    // Searching only filters the menu.
    await menu.getByRole("searchbox").fill("ฐานราก");
    await expect(switches).toHaveCount(0);
    expect(await drawn()).toEqual(["switches:s1"]);
    await menu.getByRole("searchbox").fill("");

    // The other floor shows its own items, never those of the first.
    await page.getByRole("tab", { name: /Floor 2/ }).click();
    await expect.poll(drawn).toEqual([]);
    await expect(switches).toHaveAccessibleDescription("ไม่มีบนชั้นนี้");

    await page.setViewportSize({ width: 375, height: 812 });
    await lights.scrollIntoViewIfNeeded();
    await lights.check();
    await expect(lights).toBeChecked();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
    // Only the run in the address was read.
    expect(new Set(asked)).toEqual(new Set([
      `/api/v1/projects/${projectId}/design-runs/history-01/bim/scene.json?view=plan`,
    ]));
  });

  test("reports incomplete canvas geometry without treating it as an empty floor", async ({ page }) => {
    await mockScaffoldApi(page);
    await page.route("**/canvas-data", (route) => fulfillJson(route, {
      project_id: projectId, project_name: projectName, spec_version: 1, run_id: "run-e2e",
      floors: [{ floor_id: "floor-1", rooms: [], openings: [] }],
    }));
    await page.goto(`/projects/${projectId}/canvas?theme=day`);
    await expect(page.getByTestId("canvas-incomplete-geometry")).toContainText("ผนัง");
    await expect(page.getByTestId("canvas-workbench")).toHaveCount(0);
    await page.unroute("**/canvas-data");
    await page.getByRole("button", { name: "โหลดแปลนอีกครั้ง" }).click();
    await expect(page.getByTestId("canvas-workbench")).toBeVisible();
    await expect(page.getByText("Living").first()).toBeVisible();
  });

  test("downloads only the selected project and run and explains locked ZIPs", async ({ page }) => {
    await mockScaffoldApi(page);
    const accepted = projectZip("owner");
    const requested: string[] = [];
    const downloads: string[] = [];
    page.on("download", (item) => downloads.push(item.suggestedFilename()));
    await page.route(/\/packages\/\w+\.zip\?run_id=/, async (route) => {
      const file = new URL(route.request().url()).pathname.split("/").pop()!;
      requested.push(file);
      if (file === "contractor.zip") {
        return fulfillJson(route, { detail: { code: "contractor_pack_locked" } }, 409);
      }
      if (file === "engineer.zip") {
        return fulfillJson(route, { detail: { code: "package_forbidden" } }, 403);
      }
      await route.fulfill({
        contentType: "application/zip",
        body: requested.filter((name) => name === "owner.zip").length === 1
          ? projectZip("owner", "wrong-run") : accepted,
      });
    });
    await page.goto(`/projects/${projectId}/documents?theme=day`);
    await expect(page.getByText(/สร้างเอกสารครบ 32 รายการ/)).toBeVisible();
    const error = page.getByTestId("package-download-error");
    for (const [audience, message] of [["contractor", "ลงนาม"], ["owner", "ไม่ตรงกับ"]]) {
      await page.getByRole("button", { name: audience + " zip" }).click();
      await expect(error).toContainText(message!);
    }
    const ready = page.waitForEvent("download");
    await page.getByRole("button", { name: "owner zip" }).click();
    const file = await ready;
    expect(file.suggestedFilename()).toBe("owner-package.zip");
    expect(await readFile(await file.path())).toEqual(accepted);
    await expect(error).toHaveCount(0);
    await page.goto(`/projects/${projectId}/engineer/review?theme=day`);
    await page.getByTestId("engineer-review-pack-button").click();
    await expect(page.getByTestId("engineer-download-error")).toContainText("ไม่มีสิทธิ์");
    expect(requested).toEqual(["contractor.zip", "owner.zip", "owner.zip", "engineer.zip"]);
    expect(downloads).toEqual(["owner-package.zip"]);
  });

  for (const [width, height] of [[1440, 900], [1024, 768], [768, 1024], [390, 844]] as const) {
    test(`sign-in fields stay clear of the open houses at ${width}px`, async ({ page }, info) => {
      const problems: string[] = [];
      page.on("console", message => { if (message.type() === "error") problems.push(message.text()); });
      page.on("pageerror", error => problems.push(error.message));
      await mockScaffoldApi(page);
      // Reduced motion shows a chosen house at once, and must not start by itself.
      await page.emulateMedia({ reducedMotion: "reduce" });
      await page.setViewportSize({ width, height });
      const start = new Date("2026-12-27T00:00:00Z");
      await page.clock.install({ time: start });
      await page.goto("/login");
      const show = page.getByTestId("house-showcase");
      await expect(show.locator(".house-building")).toHaveCount(3);
      await expect(show).toHaveAttribute("data-playing", "false");
      await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
      await expect(page.locator(".login-card")).not.toContainText(/[ก-๛]/);
      await expect(page.getByText(/AGY TEST/i)).toHaveCount(0);
      await expect(page).not.toHaveTitle(/AGY TEST/i);
      await expect(show.getByRole("slider")).toHaveCount(0);
      await page.getByRole("button", { name: "Use two-factor code (TOTP)" }).click();
      await expect(page.getByLabel("6-digit verification code")).toBeFocused();
      // Let React resolve the lazy drawing and focus the form before
      // controlling the animation frames.
      await page.clock.pauseAt(new Date(start.getTime() + 120000));
      for (const house of ["บ้านจั่วดินเผา", "บ้านสวนลอยฟ้า", "บ้านจั่วคู่"]) {
        await show.getByRole("button", { name: house, exact: true }).click();
        await expect(show.locator(".login-art-name")).toHaveText(house);
        // Run the real animation through the assembled, opening and fully
        // open frames. Choosing a house resets its clock in reduced motion.
        await show.getByRole("button", { name: "Play animation" }).click();
        let previous = 0;
        for (const elapsed of [0, 2900, 4390]) {
          if (elapsed > previous) await page.clock.runFor(elapsed - previous);
          previous = elapsed;
          const covered = await page.evaluate(() => {
            const fields = [...document.querySelectorAll<HTMLElement>(".login-card > *")]
              .filter(field => field.offsetWidth).map(field => field.getBoundingClientRect());
            return [...document.querySelectorAll<SVGGElement>(".house-part")].filter(part => {
              const box = part.getBoundingClientRect();
              return box.width > 0 && Number(part.style.opacity) > 0.02 && fields.some(field =>
                box.left < field.right && box.right > field.left && box.top < field.bottom && box.bottom > field.top);
            }).map(part => part.dataset.part);
          });
          expect(covered, `${house} at ${elapsed} ms`).toEqual([]);
        }
        await show.getByRole("button", { name: "Pause animation" }).click();
        await show.getByRole("button", { name: house, exact: true }).click();
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      await page.clock.resume();
      const name = `login-${width}.png`;
      await page.screenshot({ fullPage: true, path: process.env.CI ? `../../_cb_live_report/${name}` : info.outputPath(name) });
      await page.getByRole("link", { name: "Create account" }).click();
      await expect(page.getByRole("heading", { name: "Create account" })).toBeVisible();
      await expect(page.getByLabel("Display name")).toBeVisible();
      await expect(page.locator(".login-card")).not.toContainText(/[ก-๛]/);
      await expect(show.getByRole("slider")).toHaveCount(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      if (process.env.CI) await page.screenshot({ fullPage: true, path: `../../_cb_live_report/register-${width}.png` });
      expect(problems).toEqual([]);
    });
  }

  test("signs in with a code while the sample houses are moving", async ({ page }) => {
    await mockScaffoldApi(page);
    const sent: unknown[] = [];
    await page.route("**/api/v1/auth/login", async route => {
      const body = route.request().postDataJSON() as { totp_code?: string };
      sent.push(body);
      if (body.totp_code) {
        await fulfillJson(route, { access_token: "e2e-access-token", expires_in: 900, token_type: "bearer" });
        return;
      }
      await fulfillJson(route, { detail: { code: "E401005", message: "Verification code required" } }, 401);
    });
    await page.goto("/login");
    const show = page.getByTestId("house-showcase");
    await expect(show).toHaveAttribute("data-playing", "true");
    await expect(show.getByRole("slider")).toHaveCount(0);
    await page.getByLabel("Email").pressSequentially("e2e.engineer@scaffold.local");
    await page.getByLabel("Password").pressSequentially("synthetic-pass");
    await expect(show).toHaveAttribute("data-playing", "true");

    await show.getByRole("button", { name: "Pause animation" }).click();
    await expect(show).toHaveAttribute("data-playing", "false");
    await show.getByRole("button", { name: "บ้านจั่วคู่", exact: true }).click();
    await expect(show).toHaveAttribute("data-playing", "true");
    await expect(show).toHaveAttribute("data-playing", "false");
    await expect(show.locator(".login-art-name")).toHaveText("บ้านจั่วคู่");

    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("alert")).toBeVisible();
    await expect(page.getByLabel("Email")).toHaveValue("e2e.engineer@scaffold.local");
    await page.getByLabel("6-digit verification code").fill("123456");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).not.toHaveURL(/login/);
    await expect(show).toHaveCount(0);
    expect(sent).toEqual([
      { email: "e2e.engineer@scaffold.local", password: "synthetic-pass" },
      { email: "e2e.engineer@scaffold.local", password: "synthetic-pass", totp_code: "123456" },
    ]);
  });

  test("filters the catalog in the page without asking the server again", async ({ page }) => {
    const calls = await mockScaffoldApi(page);
    await page.goto("/catalog?theme=day");

    const search = page.locator(".catalog-toolbar input[type='search']");
    const item = page.getByText("ปูนโครงสร้าง");
    await expect(item).toBeVisible();
    const before = calls.length;
    await search.fill("กระเบื้อง");
    await expect(item).toHaveCount(0);
    await search.fill("ปูน");
    await expect(item).toBeVisible();
    expect(calls.slice(before).filter((call) => call.includes("/catalog"))).toEqual([]);
  });
});
