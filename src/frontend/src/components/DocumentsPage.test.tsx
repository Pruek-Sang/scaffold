import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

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

describe("DocumentsPage", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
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
    vi.spyOn(api, "downloadExportFile").mockResolvedValue({
      blob: new Blob(["PK\u0003\u0004"], {
        type: "application/zip",
      }),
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

    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Download FLR-PLAN-DXF.zip" }),
    ).toBeInTheDocument();
    expect(api.downloadExportFile).toHaveBeenCalledWith("export-001");
    expect(api.downloadExportFile).toHaveBeenCalledTimes(1);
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
