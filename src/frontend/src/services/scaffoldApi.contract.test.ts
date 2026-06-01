import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  archiveProject,
  configureAuthTokenProvider,
  createDesignRun,
  createProject,
  downloadExportFile,
  downloadProjectPackage,
  fetchDesignRunExports,
  fetchEngineerReview,
  fetchCanvasData,
  fetchProjectSchedule,
  submitBriefTurn,
  generateDesignRunExport,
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

function zipResponse(): Response {
  return new Response("zip-bytes", {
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

function mockFetch(response: Response): FetchMock {
  const fetchMock = vi.fn().mockResolvedValue(response);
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

  it("downloads package zip from the audience endpoint with zip accept header", async () => {
    const fetchMock = mockFetch(zipResponse());

    const blob = await downloadProjectPackage("project-1", "engineer");

    const { init, url } = firstRequest(fetchMock);
    const headers = headersOf(init);

    expect(url).toBe("/api/v1/projects/project-1/packages/engineer.zip");
    expect(init.method).toBe("GET");
    expect(init.credentials).toBe("include");
    expect(headers.get("Accept")).toBe("application/zip");
    expect(headers.get("Authorization")).toBe("Bearer frontend-contract-token");
    expect(blob.size).toBeGreaterThan(0);
  });

  it("lists design-run exports without duplicating the API prefix", async () => {
    const fetchMock = mockFetch(jsonResponse([]));

    await fetchDesignRunExports("run-1");

    const { init, url } = firstRequest(fetchMock);

    expect(url).toBe("/api/v1/design-runs/run-1/exports");
    expect(url).not.toContain("/api/v1/api/v1");
    expect(init.method).toBe("GET");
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

    expect(url).toBe("/api/v1/design-runs/run-1/exports/LOAD-SCHEDULE");
    expect(init.method).toBe("POST");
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
