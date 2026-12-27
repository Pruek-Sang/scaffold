import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  render,
  renderHook,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { strToU8, zipSync } from "fflate";
import { StrictMode, type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import * as api from "../services/scaffoldApi";
import * as history from "../services/runHistory";
import { scheduleKey } from "../services/projectQueryKeys";
import {
  compareLines,
  compareRevisions,
  type RevisionLine,
} from "./revisionComparison";
import RunHistory from "./RunHistory";
import { MemoryRouter } from "react-router-dom";
import { DOCUMENTS, downloadBlob } from "./documentsCatalog";
import { DocumentsPage } from "./DocumentsPage";
import {
  useDocumentsQuery,
  waitForCanonicalExports,
} from "./useDocumentsQuery";

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}

const schedule: api.ProjectScheduleResponse = {
  design_run_id: "run-001",
  project_id: "proj-001",
  project_name: "House Test",
  rows: [
    {
      discipline: "architecture",
      export_action: "/api/v1/design-runs/run-001/exports",
      export_codes: ["OWNER-SUMMARY", "FLR-PLAN-PDF"],
      floor: "Floor 1",
      floor_number: 1,
      room: "Living",
      room_id: "room-1",
      status: "ready",
    },
  ],
};

const exportsList: api.ExportRead[] = [
  {
    document_code: "OWNER-SUMMARY",
    document_name: "Owner Summary",
    exported_at: "2026-05-18T00:00:00Z",
    file_format: "pdf",
    file_size_bytes: 128,
    id: "export-001",
  },
];

const createObjectUrlMock = vi.fn(() => "blob:scaffold-preview");
const revokeObjectUrlMock = vi.fn();

describe("DocumentsPage", () => {
  beforeEach(() => {
    vi.spyOn(history, "fetchRevisionPage").mockResolvedValue({
      project_id: "proj-001",
      runs: [],
      has_more: false,
    });
    Object.defineProperty(URL, "createObjectURL", {
      configurable: true,
      value: createObjectUrlMock,
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      configurable: true,
      value: revokeObjectUrlMock,
    });
  });

  afterEach(() => {
    cleanup();
    sessionStorage.removeItem("scaffold:documents:batch:proj-001:run-001");
    vi.useRealTimers();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    createObjectUrlMock.mockClear();
    revokeObjectUrlMock.mockClear();
  });

  it("allows the browser to start the download before revoking its URL", () => {
    vi.useFakeTimers();
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => undefined);

    downloadBlob(
      new Blob(["%PDF-test"], { type: "application/pdf" }),
      "OWNER-SUMMARY.pdf",
    );

    expect(click).toHaveBeenCalledTimes(1);
    expect(revokeObjectUrlMock).not.toHaveBeenCalled();
    vi.advanceTimersByTime(60_000);
    expect(revokeObjectUrlMock).toHaveBeenCalledTimes(1);
    expect(revokeObjectUrlMock).toHaveBeenCalledWith("blob:scaffold-preview");
  });

  it("keeps Generate all aligned with the backend canonical document set", () => {
    const generateAllCodes = DOCUMENTS.filter(
      (document) => document.generateAll !== false,
    ).map((document) => document.code);
    expect(generateAllCodes).toHaveLength(32);
    expect(new Set(generateAllCodes).size).toBe(32);
    expect(generateAllCodes).toEqual(
      expect.arrayContaining(["A-00", "A-11", "A-12", "A-24", "BIM-MODEL"]),
    );
    expect(generateAllCodes).toEqual(
      DOCUMENTS.map((document) => document.code),
    );
  });

  it.each([
    ["preview", 409, "preview_empty", "Generate all"],
    ["contractor", 409, "contractor_pack_locked", "ลงนาม"],
    ["engineer", 403, "package_forbidden", "ไม่มีสิทธิ์"],
    ["owner", 409, "package_incomplete", "เอกสารยังไม่ครบ"],
    ["owner", 500, "unknown", "ลองใหม่"],
  ] as const)(
    "shows %s ZIP failure %s (%s) and clears it on retry",
    async (audience, status, code, expected) => {
      vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
      vi.spyOn(api, "fetchDesignRunExports").mockResolvedValue([]);
      const zip = new Blob(
        [zipSync({ "ok.txt": strToU8("ok") }).slice().buffer],
        { type: "application/zip" },
      );
      const download = vi
        .spyOn(api, "downloadProjectPackage")
        .mockRejectedValueOnce(
          new api.ApiError("internal detail", status, code),
        )
        .mockResolvedValueOnce(zip);
      const click = vi
        .spyOn(HTMLAnchorElement.prototype, "click")
        .mockImplementation(() => {});
      render(<DocumentsPage projectId="proj-001" />, {
        wrapper: createWrapper(),
      });
      const button = screen.getByRole("button", {
        name:
          audience === "preview"
            ? "ดาวน์โหลดแบบตัวอย่าง (ZIP)"
            : audience + " zip",
      });
      if (audience === "preview") {
        expect(button).toHaveAccessibleDescription(
          /ห้ามใช้ยื่นขออนุญาตก่อสร้างหรือใช้ก่อสร้าง/,
        );
      }
      await waitFor(() => expect(button).toBeEnabled());
      await userEvent.click(button);
      const alert = await screen.findByTestId("package-download-error");
      expect(alert).toHaveAttribute("role", "alert");
      expect(alert).toHaveTextContent(expected);
      expect(alert).not.toHaveTextContent("internal detail");
      expect(createObjectUrlMock).not.toHaveBeenCalled();
      expect(click).not.toHaveBeenCalled();
      await userEvent.click(button);
      await waitFor(() => expect(click).toHaveBeenCalledTimes(1));
      if (audience === "preview") {
        expect(click.mock.instances[0]).toHaveProperty(
          "download",
          "PRELIMINARY-preview-run-001.zip",
        );
      }
      expect(download).toHaveBeenCalledWith(
        "proj-001",
        audience,
        "run-001",
        expect.any(AbortSignal),
      );
      expect(createObjectUrlMock).toHaveBeenCalledWith(zip);
      expect(
        screen.queryByTestId("package-download-error"),
      ).not.toBeInTheDocument();
    },
  );

  it("shows a Lapin ZIP error without offering a bogus download", async () => {
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
    vi.spyOn(api, "fetchDesignRunExports").mockResolvedValue([]);
    vi.spyOn(api, "downloadLapin3dPackage").mockRejectedValue(
      new Error("offline"),
    );
    render(<DocumentsPage projectId="proj-001" />, {
      wrapper: createWrapper(),
    });
    const button = screen.getByTestId("export-lapin-3d-button");
    await waitFor(() => expect(button).toBeEnabled());
    await userEvent.click(button);
    expect(await screen.findByTestId("lapin-download-error")).toHaveTextContent(
      "Lapin",
    );
    expect(createObjectUrlMock).not.toHaveBeenCalled();
  });

  it("downloads the Lapin package for the active run before document exports exist", async () => {
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
    vi.spyOn(api, "fetchDesignRunExports").mockResolvedValue([]);
    const packageBlob = new Blob(["lapin package"], {
      type: "application/zip",
    });
    const download = vi
      .spyOn(api, "downloadLapin3dPackage")
      .mockResolvedValue(packageBlob);
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    render(<DocumentsPage projectId="proj-001" />, {
      wrapper: createWrapper(),
    });

    const button = screen.getByTestId("export-lapin-3d-button");
    await waitFor(() => expect(button).toBeEnabled());
    await userEvent.click(button);

    await waitFor(() =>
      expect(createObjectUrlMock).toHaveBeenCalledWith(packageBlob),
    );
    expect(download).toHaveBeenCalledExactlyOnceWith(
      "run-001",
      expect.any(AbortSignal),
    );
  });

  it("offers A6 in CAD Set without mixing it into Electrical", async () => {
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
    vi.spyOn(api, "fetchDesignRunExports").mockResolvedValue([]);
    const generate = vi
      .spyOn(api, "generateDesignRunExport")
      .mockResolvedValue({
        document_code: "A6",
        document_name: "Building Sections",
        exported_at: "2026-05-18T00:00:00Z",
        file_format: "pdf",
        file_size_bytes: 128,
        id: "section-export",
      });
    render(<DocumentsPage projectId="proj-001" />, {
      wrapper: createWrapper(),
    });

    const group = screen.getByRole("region", { name: "CAD Set" });
    const section = within(group).getByRole("heading", {
      name: "Building Sections PDF",
    });
    const card = section.closest("article");
    expect(card).not.toBeNull();
    expect(
      within(screen.getByRole("region", { name: "Electrical" })).queryByText(
        "A6",
      ),
    ).toBeNull();
    await waitFor(() =>
      expect(
        within(card!).getByRole("button", { name: "Generate" }),
      ).toBeEnabled(),
    );
    await userEvent.click(
      within(card!).getByRole("button", { name: "Generate" }),
    );
    await waitFor(() =>
      expect(generate).toHaveBeenCalledWith(
        "run-001",
        "A6",
        expect.any(AbortSignal),
      ),
    );
  });

  it("exposes Phase 28I roof plan A7 and all sheet PDFs in their category regions", async () => {
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
    vi.spyOn(api, "fetchDesignRunExports").mockResolvedValue([]);
    const generate = vi
      .spyOn(api, "generateDesignRunExport")
      .mockResolvedValue({
        document_code: "A7",
        document_name: "Roof Plan PDF",
        exported_at: "2026-11-29T00:00:00Z",
        file_format: "pdf",
        file_size_bytes: 256,
        id: "roof-plan-export",
      });
    render(<DocumentsPage projectId="proj-001" />, {
      wrapper: createWrapper(),
    });

    expect(DOCUMENTS.length).toBe(32);
    const cadSet = screen.getByRole("region", { name: "CAD Set" });
    for (const title of [
      "Cover & Drawing Index",
      "Door & Window Details",
      "Cutaway Plans & Stair Diagram",
      "Stiffener Column & Lintel Details",
      "BIM Model (IFC4)",
      "Roof Plan PDF",
      "Building Elevations PDF",
      "Door Schedule",
      "Window Schedule",
    ]) {
      expect(within(cadSet).getByRole("heading", { name: title })).toBeTruthy();
    }
    const civil = screen.getByRole("region", { name: "Civil" });
    for (const title of ["Foundation Plan PDF", "Load Combinations PDF"]) {
      expect(within(civil).getByRole("heading", { name: title })).toBeTruthy();
    }
    const electrical = screen.getByRole("region", { name: "Electrical" });
    for (const title of [
      "Lighting & RCP Plan PDF",
      "Power & Receptacle Plan PDF",
    ]) {
      expect(
        within(electrical).getByRole("heading", { name: title }),
      ).toBeTruthy();
    }
    const ownerPack = screen.getByRole("region", { name: "Owner Pack" });
    expect(
      within(ownerPack).getByRole("heading", { name: "Validation Report PDF" }),
    ).toBeTruthy();

    const roofCard = within(cadSet)
      .getByRole("heading", { name: "Roof Plan PDF" })
      .closest("article");
    expect(roofCard).not.toBeNull();
    await waitFor(() =>
      expect(
        within(roofCard!).getByRole("button", { name: "Generate" }),
      ).toBeEnabled(),
    );
    await userEvent.click(
      within(roofCard!).getByRole("button", { name: "Generate" }),
    );
    await waitFor(() =>
      expect(generate).toHaveBeenCalledWith(
        "run-001",
        "A7",
        expect.any(AbortSignal),
      ),
    );
  });

  it("does not mark a zero-byte export as live or previewable", async () => {
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
    vi.spyOn(api, "fetchDesignRunExports").mockResolvedValue([
      {
        ...exportsList[0]!,
        file_size_bytes: 0,
      },
    ]);

    render(<DocumentsPage projectId="proj-001" />, {
      wrapper: createWrapper(),
    });

    expect(await screen.findByText(/พร้อมดาวน์โหลดแล้ว/i)).toBeInTheDocument();
    const title = await screen.findByText("Owner Summary");
    const card = title.closest("[data-testid='document-card']");
    expect(card).not.toBeNull();
    expect(
      within(card as HTMLElement).getByText("preliminary"),
    ).toBeInTheDocument();
    expect(
      within(card as HTMLElement).queryByRole("button", { name: "Preview" }),
    ).not.toBeInTheDocument();
  });

  it("does not allocate an object URL when a text preview cannot be parsed", async () => {
    const unreadableBlob = new Blob(["unreadable".repeat(32)], {
      type: "text/plain",
    });
    Object.defineProperty(unreadableBlob, "text", {
      configurable: true,
      value: vi.fn().mockRejectedValue(new Error("text parser failed")),
    });
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
    vi.spyOn(api, "fetchDesignRunExports").mockResolvedValue([
      {
        document_code: "AUTOLISP",
        document_name: "AutoLISP Script",
        exported_at: "2026-05-18T00:00:00Z",
        file_format: "lsp",
        file_size_bytes: unreadableBlob.size,
        id: "export-lsp",
      },
    ]);
    vi.spyOn(api, "downloadExportFile").mockResolvedValue({
      blob: unreadableBlob,
      contentType: "text/plain",
      filename: "AUTOLISP.lsp",
    });

    render(<DocumentsPage projectId="proj-001" />, {
      wrapper: createWrapper(),
    });

    const title = await screen.findByText("AutoLISP Script");
    const card = title.closest("[data-testid='document-card']");
    expect(card).not.toBeNull();
    await userEvent.click(
      await within(card as HTMLElement).findByRole("button", {
        name: "Preview",
      }),
    );

    expect(
      await screen.findByText(/This file could not be opened/i),
    ).toBeInTheDocument();
    expect(createObjectUrlMock).not.toHaveBeenCalled();
    expect(revokeObjectUrlMock).not.toHaveBeenCalled();
  });

  it("disables preview and offers generation when an export is missing", async () => {
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue({
      ...schedule,
      rows: [],
    });
    vi.spyOn(api, "fetchDesignRunExports").mockResolvedValue([]);
    vi.spyOn(api, "generateDesignRunExport").mockResolvedValue({
      document_code: "OWNER-SUMMARY",
      document_name: "Owner Summary",
      exported_at: "2026-05-18T00:00:00Z",
      file_format: "pdf",
      file_size_bytes: 128,
      id: "export-001",
    });

    render(<DocumentsPage projectId="proj-001" />, {
      wrapper: createWrapper(),
    });

    expect(await screen.findByText("Owner Summary")).toBeInTheDocument();
    expect(await screen.findByText(/พร้อมดาวน์โหลดแล้ว/i)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Preview" }),
    ).not.toBeInTheDocument();

    await userEvent.click(
      screen.getAllByRole("button", { name: "Generate" })[0]!,
    );

    await waitFor(() =>
      expect(api.generateDesignRunExport).toHaveBeenCalledWith(
        "run-001",
        "OWNER-SUMMARY",
        expect.any(AbortSignal),
      ),
    );
  });

  it("keeps Generate all pending until every batch document has a new export ID", async () => {
    const generatedExports = DOCUMENTS.filter(
      (document) => document.generateAll !== false,
    ).map((document, index) => ({
      document_code: document.code,
      document_name: document.title,
      exported_at: "2026-09-09T00:00:00Z",
      file_format: document.format.toLowerCase(),
      file_size_bytes: 256 + index,
      id: `export-${document.code.toLowerCase()}`,
    }));
    const previousExports = generatedExports.map((item) => ({
      ...item,
      id: `previous-${item.id}`,
    }));
    const fetchExports = vi
      .spyOn(api, "fetchDesignRunExports")
      .mockResolvedValue(previousExports);
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
    vi.spyOn(api, "generateAllDesignRunExports").mockResolvedValue({
      design_run_id: "run-001",
      document_count: DOCUMENTS.length,
      message: "Generation accepted",
      status: "accepted",
    });

    render(<DocumentsPage projectId="proj-001" />, {
      wrapper: createWrapper(),
    });

    await userEvent.click(
      await screen.findByRole("button", { name: "Generate all" }),
    );

    await waitFor(() =>
      expect(fetchExports.mock.calls.length).toBeGreaterThanOrEqual(3),
    );
    expect(
      screen.getByTestId("documents-generation-status"),
    ).toBeInTheDocument();
    fetchExports.mockResolvedValue([...generatedExports, ...previousExports]);
    await waitFor(
      () => {
        expect(
          screen.queryByTestId("documents-generation-status"),
        ).not.toBeInTheDocument();
      },
      { timeout: 4_000 },
    );

    expect(
      await screen.findAllByRole("button", { name: "Preview" }),
    ).toHaveLength(generatedExports.length);
    const sectionHeading = screen.getByRole("heading", {
      name: "Building Sections PDF",
    });
    expect(
      within(sectionHeading.closest("article")!).getByRole("button", {
        name: "Preview",
      }),
    ).toBeEnabled();
    expect(api.generateAllDesignRunExports).toHaveBeenCalledWith("run-001");
    expect(fetchExports.mock.calls.length).toBeGreaterThanOrEqual(2);
    expect(
      screen.queryByTestId("documents-generation-status"),
    ).not.toBeInTheDocument();
  });

  it("supports generating a single category pack directly", async () => {
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
    vi.spyOn(api, "fetchDesignRunExports").mockResolvedValue([]);
    const genOne = vi
      .spyOn(api, "generateDesignRunExport")
      .mockImplementation(async (_runId, code) => ({
        document_code: code,
        document_name: code,
        exported_at: "2026-09-09T00:00:00Z",
        file_format: "pdf",
        file_size_bytes: 512,
        id: `exp-${code}`,
      }));

    render(<DocumentsPage projectId="proj-001" />, {
      wrapper: createWrapper(),
    });

    const btn = await screen.findByTestId("generate-category-Owner Pack");
    await userEvent.click(btn);
    await waitFor(() => expect(genOne).toHaveBeenCalledTimes(2));
    expect(genOne).toHaveBeenCalledWith(
      "run-001",
      "OWNER-SUMMARY",
      expect.any(AbortSignal),
    );
    expect(genOne).toHaveBeenCalledWith(
      "run-001",
      "X2",
      expect.any(AbortSignal),
    );
  });

  it("continues the same batch when CAD takes more than six minutes", async () => {
    vi.useFakeTimers();
    const client = new QueryClient();
    const files = DOCUMENTS.filter((doc) => doc.generateAll !== false).map(
      (doc) => ({
        id: doc.code,
        batch_id: "slow",
        document_code: doc.code,
        document_name: doc.title,
        file_format: doc.format.toLowerCase(),
        file_size_bytes: 256,
        exported_at: "2026-09-09T00:00:00Z",
      }),
    );
    const fetchFiles = vi
      .spyOn(api, "fetchDesignRunExports")
      .mockResolvedValue(files.slice(0, 26));
    vi.spyOn(api, "fetchExportBatchStatus").mockResolvedValue({
      status: "processing",
      failed_codes: [],
    });
    const progress = vi.fn();
    const result = waitForCanonicalExports(
      client,
      "run-001",
      new Set(),
      { id: "slow", count: files.length },
      progress,
    );
    await vi.advanceTimersByTimeAsync(7 * 60_000);
    expect(progress).toHaveBeenLastCalledWith(26, 32);
    fetchFiles.mockResolvedValue(files);
    await vi.advanceTimersByTimeAsync(5_000);
    await expect(result).resolves.toEqual(files);
    expect(progress).toHaveBeenLastCalledWith(32, 32);
    expect(fetchFiles).toHaveBeenLastCalledWith("run-001", undefined, "slow");
    client.clear();
  });

  it("resumes an accepted batch after remount without a second POST", async () => {
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
    const files = DOCUMENTS.map((doc) => ({
      id: doc.code,
      batch_id: "reload-batch",
      document_code: doc.code,
      document_name: doc.title,
      file_format: doc.format.toLowerCase(),
      file_size_bytes: 256,
      exported_at: "2026-09-09T00:00:00Z",
    }));
    const fetchFiles = vi
      .spyOn(api, "fetchDesignRunExports")
      .mockResolvedValue(files.slice(0, 26));
    const post = vi
      .spyOn(api, "generateAllDesignRunExports")
      .mockResolvedValue({
        design_run_id: "run-001",
        batch_id: "reload-batch",
        document_count: files.length,
        message: "Accepted",
        status: "processing",
      });
    vi.spyOn(api, "fetchExportBatchStatus").mockResolvedValue({
      status: "processing",
      failed_codes: [],
    });
    const first = render(<DocumentsPage projectId="proj-001" />, {
      wrapper: createWrapper(),
    });
    await userEvent.click(
      await screen.findByRole("button", { name: "Generate all" }),
    );
    await waitFor(() =>
      expect(fetchFiles).toHaveBeenCalledWith(
        "run-001",
        expect.anything(),
        "reload-batch",
      ),
    );
    first.unmount();
    expect(
      sessionStorage.getItem("scaffold:documents:batch:proj-001:run-001"),
    ).toContain("reload-batch");
    fetchFiles.mockResolvedValue(files);
    render(
      <StrictMode>
        <DocumentsPage projectId="proj-001" />
      </StrictMode>,
      { wrapper: createWrapper() },
    );
    await waitFor(() =>
      expect(
        sessionStorage.getItem("scaffold:documents:batch:proj-001:run-001"),
      ).toBeNull(),
    );
    expect(post).toHaveBeenCalledTimes(1);
    expect(
      await screen.findAllByRole("button", { name: "Preview" }),
    ).toHaveLength(files.length);
  });

  it("stops polling the old run when the hook switches runs", async () => {
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
    const fetchFiles = vi
      .spyOn(api, "fetchDesignRunExports")
      .mockResolvedValue([]);
    const status = vi
      .spyOn(api, "fetchExportBatchStatus")
      .mockResolvedValue({ status: "processing", failed_codes: [] });
    const post = vi.spyOn(api, "generateAllDesignRunExports");
    sessionStorage.setItem(
      "scaffold:documents:batch:proj-001:run-001",
      JSON.stringify({ id: "old", count: 32 }),
    );
    const hook = renderHook(({ run }) => useDocumentsQuery("proj-001", run), {
      initialProps: { run: "run-001" },
      wrapper: createWrapper(),
    });
    await waitFor(() => expect(status).toHaveBeenCalledWith("run-001", "old"));
    const oldSignal = fetchFiles.mock.calls.find(
      (call) => call[2] === "old",
    )?.[1];
    hook.rerender({ run: "run-002" });
    expect(oldSignal?.aborted).toBe(true);
    await waitFor(() =>
      expect(fetchFiles).toHaveBeenCalledWith("run-002", expect.anything()),
    );
    expect(hook.result.current.generateAllProgress).toBeNull();
    expect(post).not.toHaveBeenCalled();
    expect(
      sessionStorage.getItem("scaffold:documents:batch:proj-001:run-001"),
    ).not.toBeNull();
    hook.unmount();
  });

  it("reports the current batch failure while keeping older exports available", async () => {
    const previous = {
      id: "previous-summary",
      batch_id: "previous-batch",
      document_code: "OWNER-SUMMARY",
      document_name: "Owner Summary",
      file_format: "pdf",
      file_size_bytes: 256,
      exported_at: "2026-09-09T00:00:00Z",
    };
    const exportsRequest = vi
      .spyOn(api, "fetchDesignRunExports")
      .mockResolvedValue([previous]);
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
    vi.spyOn(api, "generateAllDesignRunExports").mockResolvedValue({
      design_run_id: "run-001",
      batch_id: "current-batch",
      document_count: DOCUMENTS.length,
      message: "Generation accepted",
      status: "processing",
    });
    const statusRequest = vi
      .spyOn(api, "fetchExportBatchStatus")
      .mockResolvedValue({
        status: "failed",
        failed_codes: ["A2"],
      });

    render(<DocumentsPage projectId="proj-001" />, {
      wrapper: createWrapper(),
    });
    await userEvent.click(
      await screen.findByRole("button", { name: "Generate all" }),
    );
    expect(
      await screen.findByText("Document generation failed: A2."),
    ).toBeInTheDocument();
    expect(exportsRequest).toHaveBeenCalledWith(
      "run-001",
      expect.anything(),
      "current-batch",
    );
    expect(statusRequest).toHaveBeenCalledWith("run-001", "current-batch");
    expect(screen.getByRole("button", { name: "Preview" })).toBeEnabled();
  });

  it("binds document queries and package downloads strictly to an explicit designRunId without mixing latest schedule runs", async () => {
    vi.spyOn(api, "fetchDesignRunIdentity").mockResolvedValue({
      id: "run-historical-001",
      project_id: "proj-001",
    });
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
    const exportsSpy = vi
      .spyOn(api, "fetchDesignRunExports")
      .mockResolvedValue(exportsList);
    const zip = new Blob(
      [zipSync({ "ok.txt": strToU8("ok") }).slice().buffer],
      { type: "application/zip" },
    );
    const pkgSpy = vi
      .spyOn(api, "downloadProjectPackage")
      .mockResolvedValue(zip);
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    render(
      <DocumentsPage projectId="proj-001" designRunId="run-historical-001" />,
      { wrapper: createWrapper() },
    );

    await waitFor(() =>
      expect(exportsSpy).toHaveBeenCalledWith(
        "run-historical-001",
        expect.anything(),
      ),
    );
    expect(exportsSpy).not.toHaveBeenCalledWith("run-001", expect.anything());
    expect(screen.getByText("Engineering HOLD")).toBeVisible();
    expect(screen.getByRole("button", { name: "Generate all" })).toBeDisabled();
    expect(
      screen.queryByRole("button", { name: "Generate" }),
    ).not.toBeInTheDocument();
    expect(
      await screen.findByRole("button", { name: "Preview" }),
    ).toBeEnabled();

    await userEvent.click(
      await screen.findByRole("button", { name: /ดาวน์โหลดแบบตัวอย่าง/i }),
    );
    await waitFor(() =>
      expect(pkgSpy).toHaveBeenCalledWith(
        "proj-001",
        "preview",
        "run-historical-001",
        expect.any(AbortSignal),
      ),
    );
  });

  it("blocks a foreign run before reading exports or falling back to the latest schedule", async () => {
    vi.spyOn(api, "fetchDesignRunIdentity").mockResolvedValue({
      id: "other-run",
      project_id: "other-project",
    });
    const scheduleSpy = vi
      .spyOn(api, "fetchProjectSchedule")
      .mockResolvedValue(schedule);
    const exportsSpy = vi
      .spyOn(api, "fetchDesignRunExports")
      .mockResolvedValue(exportsList);
    render(<DocumentsPage projectId="proj-001" designRunId="other-run" />, {
      wrapper: createWrapper(),
    });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "ไม่พบรุ่นแบบที่เลือก",
    );
    expect(exportsSpy).not.toHaveBeenCalled();
    expect(scheduleSpy).not.toHaveBeenCalled();
  });

  it("opens an exact saved version and compares across history pages", async () => {
    const row: history.Revision = {
      project_id: "proj-001",
      spec_id: "spec1",
      id: "run-old",
      status: "completed",
      version: 1,
      created_at: "2026-05-18T00:00:00Z",
      draft_status: null,
      is_current: false,
    };
    const newRun = {
      ...row,
      id: "run-new",
      spec_id: "spec2",
      version: 2,
      is_current: true,
    };
    vi.mocked(history.fetchRevisionPage).mockImplementation(
      async (_id, _signal, options) => {
        const first = "page" in options && !options.page;
        return {
          project_id: row.project_id,
          runs: first
            ? [newRun, { ...row, id: "bad", status: "failed" }]
            : [row],
          has_more: first,
        };
      },
    );
    const pair = vi.spyOn(history, "fetchRevisionPair").mockResolvedValue([
      { plan: null, review: null },
      { plan: null, review: null },
    ]);
    const proto = HTMLDialogElement.prototype;
    const originalShow = proto.showModal,
      originalClose = proto.close;
    proto.showModal = function () {
      this.open = true;
    };
    proto.close = function () {
      this.open = false;
    };
    try {
      const { unmount } = render(
        <MemoryRouter>
          <RunHistory
            projectId="proj-001"
            projectName="House Test"
            page="canvas"
          />
        </MemoryRouter>,
        { wrapper: createWrapper() },
      );
      await userEvent.click(
        screen.getByRole("button", { name: "ประวัติและเทียบรุ่น" }),
      );
      await userEvent.click(
        await screen.findByRole("radio", { name: /รุ่นเทียบ V2/ }),
      );
      expect(screen.getAllByRole("radio")).toHaveLength(2);
      await userEvent.click(screen.getByRole("button", { name: "หน้าถัดไป" }));
      await userEvent.click(
        await screen.findByRole("radio", { name: /รุ่นฐาน V1/ }),
      );
      expect(screen.getByRole("link", { name: /เปิดผัง V1/ })).toHaveAttribute(
        "href",
        "/projects/proj-001/canvas?run_id=run-old",
      );
      expect(
        screen.getByRole("link", { name: /เปิดเอกสาร V1/ }),
      ).toHaveAttribute("href", "/projects/proj-001/documents?run_id=run-old");
      await userEvent.click(
        screen.getByRole("button", { name: "เปรียบเทียบ" }),
      );
      expect(await screen.findByRole("alert")).toHaveTextContent("ข้อมูลไม่พอ");
      expect(pair).toHaveBeenCalledWith(
        row.project_id,
        "run-old",
        "run-new",
        expect.any(AbortSignal),
      );
      unmount();
    } finally {
      proto.showModal = originalShow;
      proto.close = originalClose;
    }
  });

  it("does not infer a payable change from missing, ambiguous or provisional items", () => {
    const line: RevisionLine = {
      ref: "wall.01",
      name: "A",
      discipline: "architecture",
      unit: "m2",
      quantity: 1,
      amount: 120.2,
      status: "VERIFIED",
      vatBasis: "VAT_EXCLUDED",
    };
    const next = { ...line, amount: 151.3, quantity: 2 };
    expect(compareLines("items", [line], [next])[0]).toMatchObject({
      changes: ["quantity", "price"],
      amountChange: 31.1,
    });
    expect(
      compareLines("items", [line], [{ ...next, status: "ASSUMED" }])[0]
        ?.amountChange,
    ).toBeNull();
    expect(
      compareLines(
        "items",
        [line],
        [{ ...next, status: "UNPRICED", amount: null }],
      )[0]?.amountChange,
    ).toBeNull();
    expect(compareLines("items", [line], [line])).toEqual([]);
    expect(
      compareLines("items", [line, line], [next]).map((d) => d.changes),
    ).toEqual([["review"], ["review"], ["review"]]);
    expect(
      compareRevisions(
        { plan: null, review: null },
        { plan: null, review: null },
      ).unavailable,
    ).toContain("items");
  });

  it("shows a VAT basis change and never subtracts across bases", () => {
    const row = {
      ref: "roof.01",
      name: "Roof",
      discipline: "architecture",
      unit: "m2",
      quantity: 10,
      rate: 100,
      amount: 1000,
      status: "VERIFIED",
      vat_basis: "VAT_EXCLUDED" as string | null,
    };
    const between = (
      before: string | null,
      after: string | null,
      amount = 1000,
    ) => {
      const review = (basis: string | null, total: number) =>
        ({
          status: "PRELIMINARY",
          prices: [{ ...row, vat_basis: basis, amount: total }],
          pending: [],
          scope: [],
          boq_budget: {
            status: "PROVISIONAL",
            items: [
              {
                ref: row.ref,
                name: row.name,
                code: "A1",
                unit: row.unit,
                quantity: row.quantity,
                unit_price_thb: 100,
                total_price_thb: total,
                vat_basis: basis,
              },
            ],
          },
        }) as unknown as api.EstimateReview;
      return compareRevisions(
        { plan: null, review: review(before, 1000) },
        { plan: null, review: review(after, amount) },
      ).differences;
    };

    const changed = between("VAT_EXCLUDED", "VAT_INCLUDED");
    expect(changed.map((d) => [d.section, d.changes, d.amountChange])).toEqual([
      ["items", ["vat"], null],
      ["budget", ["vat"], null],
    ]);
    expect(changed[0]).toMatchObject({
      before: { vatBasis: "VAT_EXCLUDED" },
      after: { vatBasis: "VAT_INCLUDED" },
    });
    // Two spellings of one basis are not a change.
    expect(between("inc_vat_7", "VAT_INCLUDED")).toEqual([]);
    expect(between("inc_vat_7", "VAT_INCLUDED", 1070)[0]).toMatchObject({
      changes: ["price"],
      amountChange: 70,
    });
    expect(between("VAT_EXCLUDED", "VAT_INCLUDED", 1070)[0]).toMatchObject({
      changes: ["price", "vat"],
      amountChange: null,
    });
    // An unstated or assumed basis cannot support a difference, even on both sides.
    for (const basis of [null, "UNCONFIRMED", "ASSUMED_EXCLUDED"])
      expect(between(basis, basis, 1070)[0]).toMatchObject({
        changes: ["price"],
        amountChange: null,
      });
    expect(between(null, "VAT_EXCLUDED")[0]).toMatchObject({
      changes: ["vat"],
      amountChange: null,
    });
  });

  it("follows the current run through V1, V2, V3 and back to V1", async () => {
    let latest = "run-v1";
    vi.spyOn(api, "fetchProjectSchedule").mockImplementation(async () => ({
      ...schedule,
      design_run_id: latest,
    }));
    vi.spyOn(api, "fetchDesignRunExports").mockResolvedValue([]);
    vi.spyOn(api, "fetchDesignRunIdentity").mockImplementation(async (id) => ({
      id,
      project_id: "proj-001",
    }));
    // The app keeps answers for 20 seconds, so an old schedule outlives a swap.
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false, staleTime: 20_000 } },
    });
    const open = async (run: string | undefined, writable: boolean) => {
      const view = render(
        <QueryClientProvider client={client}>
          <DocumentsPage projectId="proj-001" designRunId={run} />
        </QueryClientProvider>,
      );
      const all = await screen.findByRole("button", { name: "Generate all" });
      const zip = screen.getByRole("button", { name: "owner zip" });
      if (writable) {
        await waitFor(() => expect(all).toBeEnabled());
        expect(zip).toBeEnabled();
      } else {
        // The cached schedule never opens the old run, not even for one render.
        expect(all).toBeDisabled();
        await waitFor(() =>
          expect(client.getQueryData(scheduleKey("proj-001"))).toMatchObject({
            design_run_id: latest,
          }),
        );
        expect(all).toBeDisabled();
        expect(zip).toBeDisabled();
      }
      view.unmount();
    };

    await open("run-v1", true);
    latest = "run-v2";
    await open("run-v1", false);
    await open("run-v2", true);
    latest = "run-v3";
    await open("run-v2", false);
    await open("run-v3", true);
    await open("run-v1", false);
    await open(undefined, true);
  });

  it("writes nothing when another tab replaced the run after the page opened", async () => {
    const current = vi
      .spyOn(api, "fetchProjectSchedule")
      .mockResolvedValue(schedule);
    vi.spyOn(api, "fetchDesignRunExports").mockResolvedValue([]);
    vi.spyOn(api, "fetchDesignRunIdentity").mockResolvedValue({
      id: "run-001",
      project_id: "proj-001",
    });
    const writes = [
      vi.spyOn(api, "generateAllDesignRunExports"),
      vi.spyOn(api, "generateDesignRunExport"),
      vi.spyOn(api, "downloadProjectPackage"),
      vi.spyOn(api, "downloadLapin3dPackage"),
    ].map((spy) => spy.mockRejectedValue(new Error("must not be called")));
    for (const name of [
      "Generate all",
      "owner zip",
      /^สร้างหมวดนี้/,
      "Generate",
      /Export 3D for Lapin/,
    ]) {
      current.mockResolvedValue(schedule);
      const view = render(
        <DocumentsPage projectId="proj-001" designRunId="run-001" />,
        { wrapper: createWrapper() },
      );
      await waitFor(() =>
        expect(
          screen.getByRole("button", { name: "Generate all" }),
        ).toBeEnabled(),
      );
      current.mockResolvedValue({ ...schedule, design_run_id: "run-002" });
      await userEvent.click(screen.getAllByRole("button", { name })[0]!);
      await waitFor(() =>
        expect(
          screen.getByRole("button", { name: "Generate all" }),
        ).toBeDisabled(),
      );
      view.unmount();
    }
    for (const write of writes) expect(write).not.toHaveBeenCalled();
  });

  it("cancels downloads when navigating away from the revision", async () => {
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
    vi.spyOn(api, "fetchDesignRunExports").mockResolvedValue([]);
    let finish!: (blob: Blob) => void;
    const zip = vi.spyOn(api, "downloadProjectPackage").mockImplementation(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    const { unmount } = render(<DocumentsPage projectId="proj-001" />, {
      wrapper: createWrapper(),
    });
    const button = screen.getByRole("button", { name: "owner zip" });
    await waitFor(() => expect(button).toBeEnabled());
    await userEvent.click(button);
    await waitFor(() => expect(zip).toHaveBeenCalledTimes(1));
    const signal = zip.mock.calls[0]?.[3];
    unmount();
    expect(signal?.aborted).toBe(true);
    finish(new Blob());
    await Promise.resolve();
    expect(createObjectUrlMock).not.toHaveBeenCalled();
  });
});
