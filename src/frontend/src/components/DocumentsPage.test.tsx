import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { strToU8, zipSync } from "fflate";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import * as api from "../services/scaffoldApi";
import { DOCUMENTS } from "./documentsCatalog";
import { DocumentsPage } from "./DocumentsPage";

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

function createDxfPackageBlob(): Blob {
  const manifest = {
    schema: "scaffold.dxf.manifest/2",
    project_id: "proj-001",
    spec_id: "spec-001",
    design_run_id: "run-001",
    export_id: "export-001",
    audit_tag: "SCAFFOLD-RUN:proj-001:run-001",
    floors: [
      {
        floor_number: 1,
        dxf_file: "dxf/floor-1.dxf",
        drawing_scale: "1:75",
        source_status: "derived_preliminary",
        architectural_detail_entity_count: 14,
        circulation: { room_count: 3 },
        source_status_by_discipline: {
          architecture: "derived_preliminary",
          sanitary: "calculated",
        },
      },
    ],
  };
  const dxf = [
    "0",
    "SECTION",
    "2",
    "ENTITIES",
    "0",
    "LINE",
    "8",
    "A-WALL",
    "10",
    "0",
    "20",
    "0",
    "11",
    "3000",
    "21",
    "0",
    "0",
    "LWPOLYLINE",
    "8",
    "A-ROOM",
    "90",
    "4",
    "0",
    "ENDSEC",
    "0",
    "EOF",
  ].join("\n");
  const bytes = zipSync({
    "manifest.json": strToU8(JSON.stringify(manifest)),
    "dxf/floor-1.dxf": strToU8(dxf),
  });
  const blob = new Blob([bytes], { type: "application/zip" });
  Object.defineProperty(blob, "arrayBuffer", {
    configurable: true,
    value: async () => Uint8Array.from(bytes).buffer,
  });
  return blob;
}

describe("DocumentsPage", () => {
  beforeEach(() => {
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
    vi.restoreAllMocks();
    createObjectUrlMock.mockClear();
    revokeObjectUrlMock.mockClear();
  });

  it("keeps the UI catalog aligned with the backend canonical document set", () => {
    expect(DOCUMENTS.map((document) => document.code)).toEqual([
      "OWNER-SUMMARY",
      "FLR-PLAN-PDF",
      "FLR-PLAN-DXF",
      "SLD",
      "LOAD-SCHEDULE",
      "PIPE-LAYOUT",
      "FIXTURE-SCHEDULE",
      "REBAR-SCHEDULE",
      "STR-CALC",
      "PUMP-CALC",
      "AUTOLISP",
      "BOQ-ARCH",
      "BOQ-ELEC",
      "BOQ-SAN",
      "BOQ-CONC",
      "BOQ-DW",
    ]);
  });

  it("renders documents from export API and opens a real preview modal", async () => {
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
    vi.spyOn(api, "fetchDesignRunExports").mockResolvedValue([
      {
        document_code: "FLR-PLAN-DXF",
        document_name: "Floor Plan DXF",
        exported_at: "2026-05-18T00:00:00Z",
        file_format: "zip",
        file_size_bytes: 256,
        id: "export-001",
      },
    ]);
    const packageBlob = createDxfPackageBlob();
    vi.spyOn(api, "downloadExportFile").mockResolvedValue({
      blob: packageBlob,
      contentType: "application/zip",
      filename: "FLR-PLAN-DXF.zip",
    });

    render(<DocumentsPage projectId="proj-001" />, {
      wrapper: createWrapper(),
    });

    expect(await screen.findByText(/Design run run-001/i)).toBeInTheDocument();
    expect(screen.getByText("Floor Plan DXF")).toBeInTheDocument();
    expect(await screen.findByText("live")).toBeInTheDocument();
    expect(
      screen.getByText(/Export export-001 · Generated/),
    ).toBeInTheDocument();
    expect(screen.getByText("2026-05-18")).toHaveAttribute(
      "datetime",
      "2026-05-18T00:00:00Z",
    );

    await userEvent.click(
      await screen.findByRole("button", { name: "Preview" }),
    );

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveAttribute("data-preview-export-id", "export-001");
    expect(dialog).toHaveAttribute(
      "data-preview-object-url",
      "blob:scaffold-preview",
    );
    expect(dialog).toHaveAttribute(
      "data-preview-byte-size",
      String(packageBlob.size),
    );
    expect(
      await within(dialog).findByTestId("dxf-package-preview"),
    ).toBeInTheDocument();
    expect(within(dialog).getByText("1:75")).toBeInTheDocument();
    expect(within(dialog).getByText("A-ROOM, A-WALL")).toBeInTheDocument();
    expect(
      within(dialog).getByText(/architecture=derived_preliminary/),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText("SCAFFOLD-RUN:proj-001:run-001"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Download FLR-PLAN-DXF.zip" }),
    ).toBeInTheDocument();
    expect(api.downloadExportFile).toHaveBeenCalledWith("export-001");
    expect(api.downloadExportFile).toHaveBeenCalledTimes(1);
    expect(createObjectUrlMock).toHaveBeenCalledTimes(1);

    await userEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(revokeObjectUrlMock).toHaveBeenCalledWith("blob:scaffold-preview");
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

    expect(await screen.findByText(/Design run run-001/i)).toBeInTheDocument();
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
    expect(await screen.findByText(/Design run run-001/i)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Preview" }),
    ).not.toBeInTheDocument();

    await userEvent.click(
      screen.getAllByRole("button", { name: "Generate" })[0]!,
    );

    expect(api.generateDesignRunExport).toHaveBeenCalledWith(
      "run-001",
      "OWNER-SUMMARY",
    );
  });
});
