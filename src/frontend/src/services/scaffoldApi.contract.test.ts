import { strToU8, zipSync } from "fflate";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  archiveProject,
  configureAuthTokenProvider,
  createDesignRun,
  createProject,
  downloadExportFile,
  downloadLapin3dPackage,
  downloadProjectPackage,
  fetchCatalogEntries,
  fetchDesignRunExports,
  fetchPreliminaryPrices,
  fetchEngineerReview,
  fetchCanvasData,
  fetchProjectSchedule,
  fetchRunSource,
  submitBriefTurn,
  generateDesignRunExport,
  packageDownloadError,
  revokeSignOff,
  signOffDisciplines,
} from "./scaffoldApi";

type FetchMock = ReturnType<typeof vi.fn>;

function jsonResponse(payload: unknown): Response {
  return new Response(JSON.stringify(payload), {
    headers: { "Content-Type": "application/json" },
    status: 200,
  });
}

function zipResponse(change: Record<string, unknown> = {}): Response {
  const preview = change.audience === "preview";
  const entry = {
    filename: preview ? "preview/PRELIMINARY_01.pdf" : "engineer/01.pdf",
    design_run_id: "run-1",
    bytes: 3,
  };
  const manifest = {
    project_id: "project-1",
    design_run_id: "run-1",
    audience: "engineer",
    document_count: 1,
    documents: [entry],
    ...change,
  };
  const bytes = zipSync({
    "manifest.json": strToU8(JSON.stringify(manifest)),
    [entry.filename]: strToU8("pdf"),
    ...(preview
      ? {
          "cover.pdf": strToU8("pdf"),
          "README-PRELIMINARY.txt": strToU8("PRELIMINARY"),
        }
      : {}),
  });
  return new Response(bytes.slice().buffer, {
    headers: { "Content-Type": "application/zip" },
    status: 200,
  });
}

function binaryResponse(): Response {
  return new Response("%PDF-test", {
    headers: {
      "Content-Disposition": 'attachment; filename="OWNER-SUMMARY.pdf"',
      "Content-Type": "application/pdf",
    },
    status: 200,
  });
}

function mockFetch(response: Response, ...later: Response[]): FetchMock {
  const fetchMock = vi.fn().mockResolvedValue(response);
  for (const next of later.length ? [response, ...later] : [])
    fetchMock.mockResolvedValueOnce(next);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function firstRequest(fetchMock: FetchMock): {
  init: RequestInit;
  url: string;
} {
  const call = fetchMock.mock.calls[0];
  if (!call) {
    throw new Error("Expected fetch to be called");
  }

  return {
    init: (call[1] as RequestInit | undefined) ?? {},
    url: String(call[0]),
  };
}

function headersOf(init: RequestInit): Headers {
  return init.headers instanceof Headers
    ? init.headers
    : new Headers(init.headers);
}

describe("scaffoldApi authentication and request framing", () => {
  beforeEach(() => {
    configureAuthTokenProvider(() => "frontend-contract-token");
  });

  afterEach(() => {
    configureAuthTokenProvider(() => null);
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("creates a project with owner_id, code, name and default status", async () => {
    const fetchMock = mockFetch(
      jsonResponse({
        code: "PRJ-001",
        created_at: "2026-05-01T00:00:00Z",
        id: "new-project-1",
        name: "My Project",
        owner_id: "owner-1",
        status: "draft",
        updated_at: "2026-05-01T00:00:00Z",
      }),
    );

    const project = await createProject({
      owner_id: "owner-1",
      code: "PRJ-001",
      name: "My Project",
    });

    const { init, url } = firstRequest(fetchMock);
    const headers = headersOf(init);

    expect(url).toBe("/api/v1/projects");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    expect(headers.get("Authorization")).toBe("Bearer frontend-contract-token");
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(JSON.parse(String(init.body))).toEqual({
      owner_id: "owner-1",
      code: "PRJ-001",
      name: "My Project",
      status: "draft",
    });
    expect(project.id).toBe("new-project-1");
    expect(project.name).toBe("My Project");
    expect(project.status).toBe("draft");
  });

  it("creates a project with explicit status override", async () => {
    const fetchMock = mockFetch(
      jsonResponse({
        code: "PRJ-002",
        created_at: "2026-05-01T00:00:00Z",
        id: "new-project-2",
        name: "Another",
        owner_id: "owner-1",
        status: "active",
        updated_at: "2026-05-01T00:00:00Z",
      }),
    );

    await createProject({
      owner_id: "owner-1",
      code: "PRJ-002",
      name: "Another",
      status: "active",
    });

    const { init } = firstRequest(fetchMock);
    expect(JSON.parse(String(init.body))).toEqual({
      owner_id: "owner-1",
      code: "PRJ-002",
      name: "Another",
      status: "active",
    });
  });

  it("archives a project with owner-scoped DELETE and no request body", async () => {
    const fetchMock = mockFetch(new Response(null, { status: 204 }));

    await archiveProject("project-1");

    const { init, url } = firstRequest(fetchMock);
    const headers = headersOf(init);

    expect(url).toBe("/api/v1/projects/project-1");
    expect(init.method).toBe("DELETE");
    expect(init.body).toBeUndefined();
    expect(init.credentials).toBe("include");
    expect(headers.get("Authorization")).toBe("Bearer frontend-contract-token");
  });
});

describe("scaffoldApi Wave 2/3 endpoint contracts", () => {
  beforeEach(() => {
    configureAuthTokenProvider(() => "frontend-contract-token");
  });

  afterEach(() => {
    configureAuthTokenProvider(() => null);
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("calls the project schedule endpoint with auth and GET", async () => {
    const fetchMock = mockFetch(
      jsonResponse({
        design_run_id: null,
        project_id: "project-1",
        project_name: "บ้านทดสอบ",
        rows: [],
      }),
    );

    await fetchProjectSchedule("project-1");

    const { init, url } = firstRequest(fetchMock);
    const headers = headersOf(init);

    expect(url).toBe("/api/v1/projects/project-1/schedule");
    expect(init.method).toBe("GET");
    expect(init.credentials).toBe("include");
    expect(headers.get("Accept")).toBe("application/json");
    expect(headers.get("Authorization")).toBe("Bearer frontend-contract-token");
  });

  it("calls the engineer review endpoint without using the old auth/me path", async () => {
    const fetchMock = mockFetch(
      jsonResponse({
        design_run_id: null,
        discipline_status: [],
        engineer_only_props: [],
        project_id: "project-1",
        project_name: "บ้านทดสอบ",
        signoff_history: [],
        spec_id: "spec-1",
        spec_version: 1,
      }),
    );

    await fetchEngineerReview("project-1");

    const { init, url } = firstRequest(fetchMock);

    expect(url).toBe("/api/v1/projects/project-1/engineer/review");
    expect(url).not.toContain("/auth/me");
    expect(init.method).toBe("GET");
  });

  it("posts discipline sign-off payload to the canonical engineer endpoint", async () => {
    const fetchMock = mockFetch(jsonResponse({ signed: [] }));
    const payload = {
      comment: "อนุมัติสำหรับทดสอบ",
      design_run_id: "4ebbcf90-7197-4848-848f-8e961d804ddb",
      disciplines: ["architecture", "electrical"],
      license_number: "ENG-1234",
    };

    await signOffDisciplines("project-1", payload);

    const { init, url } = firstRequest(fetchMock);
    const headers = headersOf(init);

    expect(url).toBe("/api/v1/projects/project-1/engineer/signoff");
    expect(init.method).toBe("POST");
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(JSON.parse(String(init.body))).toEqual(payload);
  });

  it("posts revoke comments to the canonical revoke endpoint", async () => {
    const fetchMock = mockFetch(jsonResponse({ revoked: { id: "signoff-1" } }));

    await revokeSignOff("project-1", "signoff-1", "แก้ไขหลัง review");

    const { init, url } = firstRequest(fetchMock);

    expect(url).toBe(
      "/api/v1/projects/project-1/engineer/revoke-signoff/signoff-1",
    );
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({
      comment: "แก้ไขหลัง review",
    });
  });

  it("asks the reader to wait when the server is busy", async () => {
    mockFetch(
      new Response(
        JSON.stringify({
          detail: { code: "server_busy", message: "internal detail" },
        }),
        { status: 503, headers: { "Retry-After": "10" } },
      ),
    );
    const result = downloadProjectPackage("project-1", "owner", "run-1");
    await expect(result).rejects.toMatchObject({
      status: 503,
      retryAfterSeconds: 10,
    });
    const message = await result.catch(packageDownloadError);
    expect(message).toContain("รอสักครู่");
    expect(message).not.toContain("internal detail");
  });

  it("keeps the field a Brief turn was refused for", async () => {
    mockFetch(
      new Response(
        JSON.stringify({
          detail: {
            code: "NEEDS_CLARIFICATION",
            message: "internal detail",
            field_path: "site.layout",
            values: { lot_width_m: 16, lot_depth_m: 22 },
          },
        }),
        { status: 422 },
      ),
    );
    await expect(
      submitBriefTurn("project-1", {
        conversation_id: null,
        input: { type: "text", content: "house" },
      }),
    ).rejects.toMatchObject({
      status: 422,
      code: "NEEDS_CLARIFICATION",
      fieldPath: "site.layout",
    });
  });

  it.each([
    [409, "preliminary_basis", "คำนวณรอบใหม่"],
    [403, "preliminary_basis", "ไม่มีสิทธิ์"],
    [409, undefined, "ลงนามครบทุกสาขา"],
    [409, "unknown", "ลงนามครบทุกสาขา"],
  ] as const)(
    "explains contractor response %i for %s",
    async (status, reason, expected) => {
      mockFetch(
        new Response(
          JSON.stringify({
            detail: {
              code: "contractor_pack_locked",
              message: "internal detail",
              lock_reason: reason,
            },
          }),
          { status },
        ),
      );
      const result = downloadProjectPackage("project-1", "contractor", "run-1");
      await expect(result).rejects.toMatchObject({
        status,
        code: "contractor_pack_locked",
      });
      const message = await result.catch(packageDownloadError);
      expect(message).toContain(expected);
      expect(message).not.toContain("internal detail");
      if (status !== 409 || reason !== "preliminary_basis") {
        expect(message).not.toContain("คำนวณรอบใหม่");
      }
    },
  );

  it.each([
    ["text/html", "<html>error</html>"],
    ["application/zip", ""],
    ["application/zip", "not a package".repeat(8)],
    ["application/zip", "PK\x03\x04" + "x".repeat(80)],
  ])(
    "rejects invalid package responses even on HTTP 200 (%s)",
    async (type, body) => {
      mockFetch(new Response(body, { headers: { "Content-Type": type } }));
      await expect(
        downloadProjectPackage("project-1", "owner", "run-1"),
      ).rejects.toMatchObject({
        code: "invalid_package_zip",
      });
    },
  );

  it.each([
    [{ project_id: "other" }, "package_scope_mismatch"],
    [{ design_run_id: "other" }, "package_scope_mismatch"],
    [{ audience: "owner" }, "package_scope_mismatch"],
    [
      {
        documents: [
          { filename: "engineer/01.pdf", design_run_id: "other", bytes: 3 },
        ],
      },
      "package_scope_mismatch",
    ],
    [{ document_count: 0, documents: [] }, "invalid_package_zip"],
    [{ document_count: 2 }, "invalid_package_zip"],
    [
      {
        documents: [
          { filename: "engineer/absent.pdf", design_run_id: "run-1", bytes: 3 },
        ],
      },
      "invalid_package_zip",
    ],
    [
      {
        documents: [
          { filename: "engineer/01.pdf", design_run_id: "run-1", bytes: 4 },
        ],
      },
      "invalid_package_zip",
    ],
  ] as const)(
    "rejects a different or incomplete package %j",
    async (override, code) => {
      mockFetch(zipResponse(override));
      await expect(
        downloadProjectPackage("project-1", "engineer", "run-1"),
      ).rejects.toMatchObject({ code });
    },
  );

  it.each(["run-1", "other"])("checks the active Lapin run %s", async (run) => {
    const bytes = zipSync({
      "LAPIN-INTENT.json": strToU8(
        JSON.stringify({ lineage: { design_run_id: run } }),
      ),
      "BIM-MODEL.ifc": strToU8("IFC"),
      "README-LAPIN.md": strToU8("Lapin"),
    });
    mockFetch(
      new Response(bytes.slice().buffer, {
        headers: { "Content-Type": "application/zip" },
      }),
    );
    const outcome = downloadLapin3dPackage("run-1");
    if (run === "run-1") expect((await outcome).size).toBe(bytes.length);
    else
      await expect(outcome).rejects.toMatchObject({
        code: "package_scope_mismatch",
      });
  });

  it("accepts only explicitly preliminary preview ZIPs", async () => {
    const draft = {
      audience: "preview",
      status: "PRELIMINARY",
      construction_release: false,
    };
    mockFetch(zipResponse({ ...draft, construction_release: true }));
    await expect(
      downloadProjectPackage("project-1", "preview", "run-1"),
    ).rejects.toMatchObject({
      code: "invalid_package_zip",
    });
    mockFetch(zipResponse(draft));
    const blob = await downloadProjectPackage("project-1", "preview", "run-1");
    expect(blob.size).toBeGreaterThan(0);
  });

  it("downloads package zip from the audience endpoint with zip accept header", async () => {
    const fetchMock = mockFetch(zipResponse());

    const blob = await downloadProjectPackage("project-1", "engineer", "run-1");

    const { init, url } = firstRequest(fetchMock);
    const headers = headersOf(init);

    expect(url).toBe(
      "/api/v1/projects/project-1/packages/engineer.zip?run_id=run-1",
    );
    expect(init.method).toBe("GET");
    expect(init.credentials).toBe("include");
    expect(headers.get("Accept")).toBe("application/zip");
    expect(headers.get("Authorization")).toBe("Bearer frontend-contract-token");
    expect(blob.size).toBeGreaterThan(0);
  });

  it("keeps one authorized GET, the exact signal and encoded batch scope", async () => {
    const fetchMock = mockFetch(jsonResponse([]));
    const { signal } = new AbortController();
    await fetchDesignRunExports("r1", signal, "a/b &c");
    const { init, url } = firstRequest(fetchMock);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(init.signal).toBe(signal);
    expect(init.method).toBe("GET");
    expect(init.body).toBeUndefined();
    expect(headersOf(init).get("Authorization")).toBe(
      "Bearer frontend-contract-token",
    );
    expect(url).toBe("/api/v1/design-runs/r1/exports?batch_id=a%2Fb%20%26c");
  });

  it("lists design-run exports without duplicating the API prefix", async () => {
    const fetchMock = mockFetch(jsonResponse([]));

    await fetchDesignRunExports("run-1");

    const { init, url } = firstRequest(fetchMock);

    expect(url).toBe("/api/v1/design-runs/run-1/exports");
    expect(url).not.toContain("/api/v1/api/v1");
    expect(init.method).toBe("GET");
  });

  it("transports a retry intent once without changing legacy creation", async () => {
    const spy = mockFetch(jsonResponse({ id: "saved" }));
    await createDesignRun("proj", "spec", "south", "intent");
    const { url, init } = firstRequest(spy);
    expect(url).toBe("/api/v1/projects/proj/design-runs");
    expect(JSON.parse(String(init.body))).toEqual({
      spec_id: "spec",
      region_code: "south",
      request_id: "intent",
    });
    expect(spy).toHaveBeenCalledOnce();
  });

  it("creates a design run through the project-scoped design-run endpoint", async () => {
    const fetchMock = mockFetch(
      jsonResponse({
        created_at: "2026-06-01T00:00:00Z",
        finished_at: "2026-06-01T00:00:30Z",
        id: "run-1",
        input_snapshot: {},
        project_id: "project-1",
        result_summary: { rooms: 6 },
        started_at: "2026-06-01T00:00:00Z",
        status: "completed",
      }),
    );

    const run = await createDesignRun("project-1", "spec-1");

    const { init, url } = firstRequest(fetchMock);

    expect(url).toBe("/api/v1/projects/project-1/design-runs");
    expect(url).not.toContain("/api/v1/api/v1");
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({ spec_id: "spec-1" });
    expect(run.id).toBe("run-1");
    expect(run.status).toBe("completed");
  });

  it("keeps regional reference prices separate from the main catalog", async () => {
    const data = {
      region_code: "south",
      status: "PRELIMINARY",
      vat_basis: "VAT_EXCLUDED",
      items: [],
    };
    const fetchMock = mockFetch(jsonResponse(data));
    await expect(fetchPreliminaryPrices("south")).resolves.toEqual(data);
    expect(firstRequest(fetchMock).url).toBe(
      "/api/v1/catalog/preliminary-prices?region_code=south",
    );
  });

  it.each([
    { region_code: "north" },
    { status: "APPROVED" },
    { vat_basis: "VAT_INCLUDED" },
  ])("rejects a conflicting regional book %j", async (conflict) => {
    mockFetch(
      jsonResponse({
        region_code: "south",
        status: "PRELIMINARY",
        vat_basis: "VAT_EXCLUDED",
        items: [],
        ...conflict,
      }),
    );
    await expect(fetchPreliminaryPrices("south")).rejects.toThrow(
      "Invalid regional price reference",
    );
  });

  it("looks up the full material code with its leading zero intact", async () => {
    const fetchMock = mockFetch(
      jsonResponse({ items: [], total: 0, offset: 0, limit: 100 }),
    );
    await fetchCatalogEntries(undefined, "0101010107200000");
    expect(firstRequest(fetchMock).url).toBe(
      "/api/v1/catalog?limit=100&sort_by=name&order=asc&is_active=true&code=0101010107200000",
    );
  });

  it("sends region only so the saved Brief controls panel selection", async () => {
    const fetchMock = mockFetch(
      jsonResponse({ id: "run-1", status: "pending" }),
    );
    await createDesignRun("project-1", "spec-1", "north");
    const { init } = firstRequest(fetchMock);
    expect(JSON.parse(String(init.body))).toEqual({
      spec_id: "spec-1",
      region_code: "north",
    });
  });

  const basisOf = (region_code: unknown) => ({ region: { region_code } });
  it.each([
    // The value of auto_panel does not matter, only that the server saved it.
    ["north", { auto_panel: false, preliminary_basis: basisOf("north") }],
    ["south", { auto_panel: true, preliminary_basis: basisOf("south") }],
    [
      "central_bkk",
      { auto_panel: false, preliminary_basis: basisOf("central_bkk") },
    ],
    // The Spec can name another region than the one the run used.
    [
      "south",
      {
        auto_panel: true,
        preliminary_basis: basisOf("south"),
        program: { region_code: { value: "north" } },
      },
    ],
    ["none", {}],
    ["none", { program: { region_code: { value: "north" } } }],
    ["none", { preliminary_basis: basisOf("central_bkk") }],
    ["invalid", { auto_panel: false }],
    ["invalid", { auto_panel: false, preliminary_basis: null }],
    ["invalid", { auto_panel: true, preliminary_basis: { region: null } }],
    ["invalid", { auto_panel: true, preliminary_basis: basisOf("mars") }],
    ["invalid", { auto_panel: true, preliminary_basis: basisOf("toString") }],
    ["invalid", { auto_panel: true, preliminary_basis: basisOf(1) }],
    ["invalid", { preliminary_basis: basisOf("north") }],
    ["invalid", { preliminary_basis: null }],
    ["invalid", null],
  ])("reads region %s from the frozen run %j", async (region, snapshot) => {
    const fetchMock = mockFetch(
      jsonResponse({ id: "r/1", spec_id: "spec-1", input_snapshot: snapshot }),
    );
    const { signal } = new AbortController();
    await expect(fetchRunSource("r/1", signal)).resolves.toEqual({
      specId: "spec-1",
      region,
    });
    const { init, url } = firstRequest(fetchMock);
    expect(url).toBe("/api/v1/design-runs/r%2F1");
    expect(init.method).toBe("GET");
    expect(init.signal).toBe(signal);
  });

  it("posts brief turns to the project-scoped endpoint with structured input", async () => {
    const fetchMock = mockFetch(
      jsonResponse({
        assistant_message_id: "assistant-1",
        citations: [],
        confidence: {},
        conversation_id: "conversation-1",
        follow_up_questions: [],
        mapping: {},
        mapping_run_id: "mapping-1",
        mode: "brief",
        project_id: "project-1",
        response_text: "Mapped brief.",
        spec_generated: false,
        spec_id: null,
        unresolved: [],
        user_message_id: "user-message-1",
      }),
    );

    await submitBriefTurn("project-1", {
      conversation_id: null,
      input: {
        content:
          "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. หันหน้าทิศเหนือ",
        type: "text",
      },
    });

    const { init, url } = firstRequest(fetchMock);

    expect(url).toBe("/api/v1/brief/projects/project-1/turns");
    expect(url).not.toContain("/api/v1/api/v1");
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({
      conversation_id: null,
      input: {
        content:
          "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. หันหน้าทิศเหนือ",
        type: "text",
      },
    });
  });

  it("fetches canvas data from the project-scoped canvas endpoint", async () => {
    const fetchMock = mockFetch(
      jsonResponse({
        floors: [],
        project_id: "project-1",
        project_name: "House Test",
        run_id: null,
        spec_version: 1,
      }),
    );

    await fetchCanvasData("project-1");

    const { init, url } = firstRequest(fetchMock);

    expect(url).toBe("/api/v1/projects/project-1/canvas-data");
    expect(url).not.toContain("/api/v1/api/v1");
    expect(init.method).toBe("GET");
  });

  it("generates a single export through the design-run document endpoint", async () => {
    const fetchMock = mockFetch(jsonResponse({ id: "export-1" }));

    await generateDesignRunExport("run-1", "LOAD-SCHEDULE");

    const { init, url } = firstRequest(fetchMock);

    expect(url).toBe(
      "/api/v1/design-runs/run-1/exports/LOAD-SCHEDULE?wait=false",
    );
    expect(init.method).toBe("POST");
  });

  it("waits for a document that the server makes after its answer", async () => {
    const accepted = jsonResponse({ batch_id: "batch-1" });
    const running = { status: "processing", failed_codes: [], reason: null };
    const issued = { id: "export-1", document_code: "FLR-PLAN-DXF" };
    const fetchMock = mockFetch(
      accepted,
      jsonResponse(running),
      jsonResponse([{ id: "export-0", document_code: "A7" }]),
      jsonResponse(running),
      jsonResponse([issued]),
    );

    await expect(
      generateDesignRunExport("run-1", "FLR-PLAN-DXF"),
    ).resolves.toMatchObject(issued);

    const urls = fetchMock.mock.calls.map(([url]) => String(url));
    expect(urls[1]).toBe("/api/v1/design-runs/run-1/exports/batches/batch-1");
    expect(urls[2]).toBe("/api/v1/design-runs/run-1/exports?batch_id=batch-1");
    expect(urls).toHaveLength(5);
  });

  it("shows why the server gave a document up", async () => {
    mockFetch(
      jsonResponse({ batch_id: "batch-1" }),
      jsonResponse({
        status: "processing",
        failed_codes: ["FLR-PLAN-DXF"],
        reason: "The server stopped 3 times",
      }),
      jsonResponse([]),
    );

    await expect(
      generateDesignRunExport("run-1", "FLR-PLAN-DXF"),
    ).rejects.toThrow("The server stopped 3 times");
  });

  it("downloads an export file with content metadata for previews", async () => {
    const fetchMock = mockFetch(binaryResponse());

    const download = await downloadExportFile("export-1");

    const { init, url } = firstRequest(fetchMock);
    const headers = headersOf(init);

    expect(url).toBe("/api/v1/exports/export-1/download");
    expect(headers.get("Accept")).toBe("*/*");
    expect(download.contentType).toBe("application/pdf");
    expect(download.filename).toBe("OWNER-SUMMARY.pdf");
    expect(download.blob.size).toBeGreaterThan(0);
  });
});
