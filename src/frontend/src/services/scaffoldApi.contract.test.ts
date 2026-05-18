import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  configureAuthTokenProvider,
  downloadExportFile,
  downloadProjectPackage,
  fetchDesignRunExports,
  fetchEngineerReview,
  fetchProjectSchedule,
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
    expect(init.credentials).toBeUndefined();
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
    expect(init.credentials).toBeUndefined();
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
