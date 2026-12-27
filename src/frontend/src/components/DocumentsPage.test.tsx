import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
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
import * as optionalScope from "../services/optionalScope";
import * as history from "../services/runHistory";
import { scheduleKey } from "../services/projectQueryKeys";
import {
  compareLines,
  compareRevisions,
  type RevisionLine,
} from "./revisionComparison";
import RunHistory from "./RunHistory";
import { MemoryRouter } from "react-router-dom";
import { DocumentPreviewModal } from "./DocumentPreviewModal";
import { buildDocuments, DOCUMENTS, downloadBlob } from "./documentsCatalog";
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

  /** Every run has its own file. `replace` is another tab changing the main design. */
  function previewSession() {
    let latest = "run-v1";
    vi.spyOn(api, "fetchProjectSchedule").mockImplementation(async () => ({
      ...schedule,
      design_run_id: latest,
    }));
    vi.spyOn(api, "fetchDesignRunIdentity").mockImplementation(async (id) => ({
      id,
      project_id: "proj-001",
    }));
    vi.spyOn(api, "fetchDesignRunExports").mockImplementation(async (run) => [
      {
        document_code: "AUTOLISP",
        document_name: "AutoLISP Script",
        exported_at: "2026-05-18T00:00:00Z",
        file_format: "lsp",
        file_size_bytes: 128,
        id: `file-${run}`,
      },
    ]);
    const file = (id: string): api.ExportDownload => ({
      blob: new Blob([id]),
      contentType: "application/zip",
      filename: `${id}.zip`,
    });
    const download = vi
      .spyOn(api, "downloadExportFile")
      .mockImplementation(async (id) => file(id));
    // Object URLs that are still held by the page.
    const urls = new Set<string>();
    let count = 0;
    Object.defineProperty(URL, "createObjectURL", {
      configurable: true,
      value: () => {
        const url = `blob:preview-${++count}`;
        urls.add(url);
        return url;
      },
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      configurable: true,
      value: (url: string) => urls.delete(url),
    });
    const saved: string[] = [];
    const schedules = vi.mocked(api.fetchProjectSchedule);
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      saved.push(this.download);
    });
    // The same defaults as the app.
    const client = new QueryClient({
      defaultOptions: {
        queries: {
          refetchOnWindowFocus: false,
          retry: false,
          staleTime: 20_000,
        },
      },
    });
    return {
      created: () => count,
      schedules,
      /** Another tab made `run` the main design. The user then comes back here. */
      comeBack: (run: string) => {
        latest = run;
        act(() => {
          window.dispatchEvent(new Event("visibilitychange"));
        });
      },
      download,
      file,
      saved,
      urls,
      show: (run?: string) =>
        render(
          <QueryClientProvider client={client}>
            <DocumentsPage projectId="proj-001" designRunId={run} />
          </QueryClientProvider>,
        ),
      replace: async (run: string) => {
        latest = run;
        await act(async () => {
          await client.invalidateQueries({ queryKey: scheduleKey("proj-001") });
          // The query client tells the page about the answer in a timer.
          await new Promise((resolve) => setTimeout(resolve, 0));
        });
      },
      open: async () => {
        const title = await screen.findByText("AutoLISP Script");
        const card = title.closest<HTMLElement>(
          "[data-testid='document-card']",
        )!;
        await userEvent.click(
          await within(card).findByRole("button", { name: "Preview" }),
        );
      },
    };
  }

  it("drops a preview that was loading when another tab replaced its run", async () => {
    const page = previewSession();
    let finish!: (file: api.ExportDownload) => void;
    page.download.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    page.show();
    await page.open();
    expect(screen.getByRole("dialog")).toHaveTextContent("Loading file");
    const [id, signal] = page.download.mock.calls[0]!;
    expect(id).toBe("file-run-v1");
    expect(signal?.aborted).toBe(false);

    await page.replace("run-v2");
    expect(screen.getByText(/รุ่นแบบ RUN-V2/)).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(signal?.aborted).toBe(true);

    // The answer for V1 arrives while the file of V2 is open.
    await page.open();
    const name = "Download file-run-v2.zip";
    expect(await screen.findByRole("button", { name })).toBeInTheDocument();
    await act(async () => finish(page.file("file-run-v1")));
    expect(screen.getByRole("button", { name })).toBeInTheDocument();
    expect(screen.queryByText(/file-run-v1/)).not.toBeInTheDocument();
    expect(page.urls.size).toBe(1);
  });

  it("closes an open preview on each change through V1, V2 and back to V1", async () => {
    const page = previewSession();
    page.show();
    for (const run of ["run-v1", "run-v2", "run-v1"]) {
      await page.replace(run);
      // The file of the previous run is gone, even when its run is current again.
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(page.urls.size).toBe(0);
      await page.open();
      const button = await screen.findByRole("button", {
        name: `Download file-${run}.zip`,
      });
      expect(screen.getByRole("dialog")).toHaveAttribute(
        "data-preview-export-id",
        `file-${run}`,
      );
      expect(page.urls.size).toBe(1);
      // Reading the same run again leaves the file open.
      await page.replace(run);
      expect(button).toBeInTheDocument();
    }
  });

  it("keeps a preview opened from the address of an earlier run", async () => {
    const page = previewSession();
    const view = page.show("run-v1");
    await page.open();
    const name = "Download file-run-v1.zip";
    await screen.findByRole("button", { name });
    await page.replace("run-v2");
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Generate all" }),
      ).toBeDisabled(),
    );
    await userEvent.click(screen.getByRole("button", { name }));
    expect(page.saved).toEqual(["file-run-v1.zip"]);
    view.unmount();
    // An earlier run can also be opened after the change.
    page.show("run-v1");
    await page.open();
    expect(await screen.findByRole("button", { name })).toBeInTheDocument();
  });

  it("reads the main design again when the user comes back to the tab", async () => {
    const page = previewSession();
    page.show();
    await page.open();
    await screen.findByRole("button", { name: "Download file-run-v1.zip" });
    expect(page.schedules).toHaveBeenCalledTimes(1);

    // The schedule is still fresh by the clock, but no longer true.
    page.comeBack("run-v2");
    expect(await screen.findByText(/รุ่นแบบ RUN-V2/)).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(page.urls.size).toBe(0);
    expect(page.schedules).toHaveBeenCalledTimes(2);
    expect(screen.getByRole("button", { name: "Generate all" })).toBeEnabled();

    // Without an answer nothing can be written. The next return opens it again.
    page.schedules.mockRejectedValueOnce(new Error("offline"));
    page.comeBack("run-v2");
    const all = screen.getByRole("button", { name: "Generate all" });
    await waitFor(() => expect(all).toBeDisabled());
    page.comeBack("run-v2");
    await waitFor(() => expect(all).toBeEnabled());
    expect(page.schedules).toHaveBeenCalledTimes(4);
  });

  it("keeps an earlier run readable when the user comes back to the tab", async () => {
    const page = previewSession();
    page.show("run-v1");
    await page.open();
    const name = "Download file-run-v1.zip";
    await screen.findByRole("button", { name });
    const all = screen.getByRole("button", { name: "Generate all" });
    await waitFor(() => expect(all).toBeEnabled());

    page.comeBack("run-v2");
    await waitFor(() => expect(all).toBeDisabled());
    // The summary and the open preview both show RUN-V1; target the summary.
    expect(screen.getByText(/พร้อมดาวน์โหลดแล้ว/)).toHaveTextContent(
      "รุ่นแบบ RUN-V1",
    );
    await userEvent.click(screen.getByRole("button", { name }));
    expect(page.saved).toEqual(["file-run-v1.zip"]);
  });

  /** The two forms that hold unsent values, with every call that would send them. */
  function draftSession() {
    const page = previewSession();
    vi.spyOn(api, "fetchRunSource").mockImplementation(async (run) => ({
      specId: `spec-${run}`,
      region: "none",
    }));
    vi.spyOn(api, "fetchProfessionalInputs").mockImplementation(
      async (_, spec) => ({
        spec_id: spec,
        version: 1,
        is_latest: true,
        bases: { DESIGN: "ค่าออกแบบ" },
        rooms: [],
        groups: [
          {
            code: "S02",
            section: "โครงสร้าง",
            title: "เกณฑ์",
            provider: "วิศวกร",
            scope: "project",
            target_hint: "",
            used_by: null,
            status: "MISSING",
            records: [],
            fields: [{ key: "cover_mm", label: "ระยะหุ้ม", unit: "มม." }],
          },
        ],
      }),
    );
    vi.spyOn(api, "fetchEstimateReview").mockImplementation(
      async (run) =>
        ({
          run,
          status: "PRELIMINARY",
          edition: "ab".repeat(32),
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
          optional_scope: {
            project_id: "proj-001",
            spec_id: `spec-${run}`,
            run_id: run,
            edition: "ab".repeat(32),
            ev: "no",
            solar: "none",
            scopes: [
              { code: "YARD", label: "ลานเพิ่มเติม", unit: "ตร.ม.", hint: "" },
            ],
          },
        }) as unknown as api.EstimateReview,
    );
    const sends = [
      vi.spyOn(api, "saveProfessionalInputs"),
      vi.spyOn(api, "createDesignRun"),
      vi.spyOn(api, "downloadOptionalBoq"),
      vi.spyOn(optionalScope, "reviewOptions"),
    ].map((spy) => spy.mockRejectedValue(new Error("must not be called")));
    const inputs = () => screen.queryByLabelText("ชื่อเอกสาร");
    const optional = () => screen.queryByLabelText("รหัสงานหรือตำแหน่ง");
    // The design checks panel has the same class, so find this one by its summary.
    const panel = () => {
      const summary = screen.queryByText(/ข้อมูลที่ต้องขอจากเจ้าของ/);
      return summary?.closest<HTMLDetailsElement>("details") ?? null;
    };
    return {
      ...page,
      inputs,
      optional,
      panel,
      sends,
      /** Opens both forms, which start empty, and types into them. */
      fill: async () => {
        const details = await waitFor(() => {
          const found = panel();
          expect(found).not.toBeNull();
          return found!;
        });
        // jsdom does not send the toggle event by itself.
        act(() => {
          details.open = true;
          details.dispatchEvent(new Event("toggle"));
        });
        // The entry form sits in the group's own <details>; open it once the
        // inputs have loaded, the way a user expands the group before typing.
        const group = await waitFor(() => {
          const summary = screen.queryByText(/S02.*เกณฑ์/);
          expect(summary).not.toBeNull();
          return summary!.closest<HTMLDetailsElement>("details")!;
        });
        act(() => {
          group.open = true;
        });
        await waitFor(() => expect(inputs()).toHaveValue(""));
        await userEvent.type(inputs()!, "แบบ A");
        // The price list itself stays open when only the forms were removed.
        const prices = screen.queryByRole("button", {
          name: "ดูราคาและงานที่ยังไม่รวม",
        });
        if (prices) await userEvent.click(prices);
        // Expand the optional-work <details> before choosing a scope.
        const scope = await waitFor(() => {
          const summary = screen.queryByText(/งานเพิ่มและงานนอกบ้าน/);
          expect(summary).not.toBeNull();
          return summary!.closest<HTMLDetailsElement>("details")!;
        });
        act(() => {
          scope.open = true;
        });
        await userEvent.selectOptions(
          await screen.findByRole("combobox", {
            hidden: true,
            name: "ลานเพิ่มเติม",
          }),
          "ADD",
        );
        expect(optional()).toHaveValue("");
        await userEvent.type(optional()!, "ฝั่งตะวันออก");
      },
      /** The next schedule read fails when the user comes back to the tab. */
      fail: async (error: Error) => {
        const reads = page.schedules.mock.calls.length;
        page.schedules.mockRejectedValueOnce(error);
        act(() => {
          window.dispatchEvent(new Event("visibilitychange"));
        });
        await waitFor(() =>
          expect(page.schedules).toHaveBeenCalledTimes(reads + 1),
        );
        await screen.findByText(/Could not load project schedule/);
      },
    };
  }

  it("holds unsent form values while the schedule cannot be read", async () => {
    const page = draftSession();
    const stored = vi.spyOn(Storage.prototype, "setItem");
    page.show();
    await page.fill();

    await page.fail(new TypeError("Failed to fetch"));
    expect(page.inputs()).toHaveValue("แบบ A");
    expect(page.optional()).toHaveValue("ฝั่งตะวันออก");
    // Nothing can be changed or sent.
    const locked = [
      page.inputs()!,
      page.optional()!,
      ...["บันทึกเป็นรุ่นข้อมูลใหม่", "เทียบยอดกับ BOQ", "บันทึก JSON"].map(
        (name) => screen.getByRole("button", { hidden: true, name }),
      ),
    ];
    for (const control of locked) {
      expect(control).toBeDisabled();
      await userEvent.click(control);
    }
    await userEvent.type(page.inputs()!, "x{Enter}");
    expect(page.inputs()).toHaveValue("แบบ A");
    expect(screen.getByRole("button", { name: "Generate all" })).toBeDisabled();

    // A second failure changes nothing. The same run then opens the forms again.
    await page.fail(new api.ApiError("busy", 503, "server_busy"));
    expect(page.inputs()).toHaveValue("แบบ A");
    const notice = screen.getByText(/อ่านรุ่นปัจจุบันไม่ได้ชั่วคราว/);
    const again = within(notice).getByRole("button");
    await waitFor(() => expect(again).toBeEnabled());
    await userEvent.click(again);
    await waitFor(() => expect(page.inputs()).toBeEnabled());
    expect(page.inputs()).toHaveValue("แบบ A");
    expect(page.optional()).toBeEnabled();
    expect(page.optional()).toHaveValue("ฝั่งตะวันออก");
    for (const send of page.sends) expect(send).not.toHaveBeenCalled();
    expect(JSON.stringify(stored.mock.calls)).not.toMatch(/แบบ A|ฝั่งตะวันออก/);
  });

  it("drops held form values when the main design became another run", async () => {
    const page = draftSession();
    page.show();
    await page.fill();
    await page.fail(new TypeError("Failed to fetch"));
    page.comeBack("run-v2");
    expect(await screen.findByText(/รุ่นแบบ RUN-V2/)).toBeInTheDocument();
    expect(page.optional()).not.toBeInTheDocument();
    // Both forms start empty for V2, and again when V1 returns.
    await page.fill();
    page.comeBack("run-v1");
    expect(await screen.findByText(/รุ่นแบบ RUN-V1/)).toBeInTheDocument();
    await page.fill();
    for (const send of page.sends) expect(send).not.toHaveBeenCalled();
  });

  it("opens no form for an earlier run, a refusal or an unconfirmed run", async () => {
    const page = draftSession();
    const { panel } = page;
    const view = page.show("run-v1");
    await page.fill();
    await page.fail(new TypeError("Failed to fetch"));
    expect(page.inputs()).toBeDisabled();
    page.comeBack("run-v2");
    await waitFor(() => expect(panel()).toBeNull());
    expect(page.optional()).not.toBeInTheDocument();
    // V1 is history now, so a failed read brings nothing back.
    await page.fail(new TypeError("Failed to fetch"));
    expect(panel()).toBeNull();

    // A refusal is an answer, not a lost connection.
    page.comeBack("run-v1");
    await page.fill();
    await page.fail(new api.ApiError("forbidden", 403));
    expect(panel()).toBeNull();
    expect(page.optional()).not.toBeInTheDocument();
    view.unmount();

    // A schedule from an earlier visit does not confirm the run for this one.
    page.schedules.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    page.show("run-v1");
    await screen.findByText(/Could not load project schedule/);
    expect(panel()).toBeNull();
    for (const send of page.sends) expect(send).not.toHaveBeenCalled();
  });

  /** The forms of one page, and what the schedule says when the user comes back. */
  function savingSession() {
    const page = draftSession();
    const save = vi.mocked(api.saveProfessionalInputs);
    const run = vi.mocked(api.createDesignRun);
    const button = (name: string) =>
      screen.findByRole("button", { hidden: true, name });
    return {
      ...page,
      save,
      run,
      calculate: () => button("คำนวณรุ่นแบบใหม่"),
      submit: async () => {
        const send = await button("บันทึกเป็นรุ่นข้อมูลใหม่");
        fireEvent.submit(send.closest("form")!);
      },
      comeBackTo: async (next: string | null) => {
        page.schedules.mockResolvedValue({ ...schedule, design_run_id: next });
        const reads = page.schedules.mock.calls.length;
        await act(async () => {
          window.dispatchEvent(new Event("visibilitychange"));
          // The answer arrives before the first timer. The page hears of it in the next.
          await new Promise((resolve) => setTimeout(resolve, 0));
          await new Promise((resolve) => setTimeout(resolve, 0));
        });
        expect(page.schedules).toHaveBeenCalledTimes(reads + 1);
      },
    };
  }
  const version2 = { id: "spec-2", version: 2 } as api.ProjectSpecRead;
  const refused = (code: string) => new api.ApiError("refused", 409, code);

  it.each([undefined, "run-v1"])(
    "keeps the form of its own save while no run exists (address %s)",
    async (address) => {
      const page = savingSession();
      page.save.mockResolvedValue(version2);
      page.run
        .mockRejectedValueOnce(refused("PLAN_CHANGED_DURING_RUN"))
        .mockRejectedValueOnce(refused("SPEC_REVISION_SUPERSEDED"));
      page.show(address);
      await page.fill();
      await page.submit();
      await page.calculate();
      await userEvent.type(page.inputs()!, "แบบ B");
      await userEvent.click(await page.calculate());
      await screen.findByText(/ผังเปลี่ยนระหว่างคำนวณ/);

      await page.comeBackTo(null);
      expect(screen.getByText(/ผังเปลี่ยนระหว่างคำนวณ/)).toBeInTheDocument();
      expect(page.inputs()).toHaveValue("แบบ B");
      expect(page.inputs()).toBeEnabled();
      // Only this panel stays open. The documents and other forms do not.
      expect(
        screen.getByRole("button", { name: "Generate all" }),
      ).toBeDisabled();
      expect(page.optional()).not.toBeInTheDocument();

      // A lost connection holds the values. The next answer opens them again.
      await page.fail(new TypeError("Failed to fetch"));
      expect(page.inputs()).toHaveValue("แบบ B");
      expect(page.inputs()).toBeDisabled();
      expect(await page.calculate()).toBeDisabled();
      await page.comeBackTo(null);
      expect(page.inputs()).toBeEnabled();

      await userEvent.click(await page.calculate());
      await screen.findByText(/มีรุ่นที่ใหม่กว่าแทนรุ่นนี้แล้ว/);
      expect(page.run.mock.calls.map((call) => call.slice(0, 2))).toEqual([
        ["proj-001", "spec-2"],
        ["proj-001", "spec-2"],
      ]);
      await page.comeBackTo(null);
      expect(page.inputs()).toHaveValue("แบบ B");
      expect(await page.calculate()).toBeDisabled();
      await page.submit();
      await userEvent.click(await page.calculate());
      expect(page.save).toHaveBeenCalledTimes(1);
      expect(page.run).toHaveBeenCalledTimes(2);

      // Another run ends it, and an empty schedule afterwards brings nothing back.
      await page.comeBackTo("run-v2");
      await waitFor(() => expect(page.inputs()).toBeNull());
      await page.comeBackTo(null);
      expect(page.panel()).toBeNull();
    },
  );

  it("keeps the panel when the schedule answers before its own save", async () => {
    const page = savingSession();
    let finish = (_spec: api.ProjectSpecRead) => {};
    page.save.mockImplementation(
      () => new Promise((resolve) => (finish = resolve)),
    );
    page.show();
    await page.fill();
    await page.submit();
    await waitFor(() => expect(page.save).toHaveBeenCalledTimes(1));
    await page.comeBackTo(null);
    expect(page.inputs()).toHaveValue("แบบ A");
    await act(async () => finish(version2));
    expect(await page.calculate()).toBeEnabled();
  });

  it.each([undefined, "run-v1"])(
    "drops the form when another page saved a version (address %s)",
    async (address) => {
      const page = savingSession();
      page.show(address);
      await page.fill();
      await page.comeBackTo(null);
      expect(page.panel()).toBeNull();
      for (const send of page.sends) expect(send).not.toHaveBeenCalled();
    },
  );

  it("drops the form when its own save was refused", async () => {
    const page = savingSession();
    page.save.mockRejectedValue(refused("E409002"));
    page.show();
    await page.fill();
    await page.submit();
    await screen.findByText(/มีรุ่นที่ใหม่กว่าแทนรุ่นนี้แล้ว/);
    expect(page.inputs()).toHaveValue("แบบ A");
    await page.comeBackTo(null);
    expect(page.panel()).toBeNull();
    expect(page.run).not.toHaveBeenCalled();
  });

  /** A page that saved a version and still shows its panel without a run. */
  async function savedSession() {
    const page = savingSession();
    page.save.mockResolvedValue(version2);
    const view = page.show();
    await page.fill();
    await page.submit();
    await page.calculate();
    await page.comeBackTo(null);
    expect(page.panel()).not.toBeNull();
    return { ...page, view };
  }

  it("drops the form of its own save when the server refuses the user", async () => {
    const page = await savedSession();
    await page.fail(new api.ApiError("forbidden", 403));
    expect(page.panel()).toBeNull();
    await page.comeBackTo(null);
    expect(page.panel()).toBeNull();
    expect(page.run).not.toHaveBeenCalled();
  });

  it("does not take its own save to another project", async () => {
    const page = await savedSession();
    page.schedules.mockResolvedValue({
      ...schedule,
      project_id: "proj-002",
      project_name: "Second house",
      design_run_id: null,
    });
    page.view.rerender(
      <QueryClientProvider client={new QueryClient()}>
        <DocumentsPage projectId="proj-002" />
      </QueryClientProvider>,
    );
    await screen.findByText("Second house");
    expect(page.panel()).toBeNull();
    expect(page.run).not.toHaveBeenCalled();
  });

  it("releases a finished file that the page drops before showing it", async () => {
    const page = previewSession();
    const document = buildDocuments(
      await api.fetchDesignRunExports("run-v1"),
      schedule,
    ).find((item) => item.code === "AUTOLISP")!;
    let drop = () => {};
    const view = render(
      <DocumentPreviewModal
        onClose={() => {}}
        onPreviewChange={() => drop()}
        preview={{ document, state: "loading" }}
      />,
    );
    drop = view.unmount;
    await waitFor(() => expect(view.container).toBeEmptyDOMElement());
    expect(page.created()).toBe(1);
    expect(page.urls.size).toBe(0);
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
