import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { strToU8, zipSync } from "fflate";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import * as api from "../services/scaffoldApi";
import { DOCUMENTS } from "./documentsCatalog";
import { DocumentsPage } from "./DocumentsPage";

const { createHash } = await vi.importActual<{
  createHash(algorithm: "sha256"): {
    update(data: Uint8Array): {
      digest(): Uint8Array;
      digest(encoding: "hex"): string;
    };
  };
}>("node:crypto");

const browserCryptoStub = {
  subtle: {
    async digest(
      _algorithm: AlgorithmIdentifier,
      data: BufferSource,
    ): Promise<ArrayBuffer> {
      const bytes = ArrayBuffer.isView(data)
        ? new Uint8Array(data.buffer, data.byteOffset, data.byteLength)
        : new Uint8Array(data);
      return Uint8Array.from(createHash("sha256").update(bytes).digest())
        .buffer;
    },
  },
} as Crypto;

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

function createDxfPackageFixture() {
  // Synthetic UI contract fixture, not proof of discipline geometry or viewports.
  const dxf = strToU8(
    [
      "0",
      "SECTION",
      "2",
      "HEADER",
      "9",
      "$ACADVER",
      "1",
      "AC1024",
      "0",
      "ENDSEC",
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
      "30",
      "0",
      "11",
      "3000",
      "21",
      "0",
      "31",
      "0",
      "0",
      "LWPOLYLINE",
      "8",
      "A-ROOM",
      "90",
      "4",
      "70",
      "1",
      "10",
      "0",
      "20",
      "0",
      "10",
      "3000",
      "20",
      "0",
      "10",
      "3000",
      "20",
      "3000",
      "10",
      "0",
      "20",
      "3000",
      "0",
      "ENDSEC",
      "0",
      "EOF",
      "",
    ].join("\n"),
  );
  const lineage = {
    project_id: "proj-001",
    spec_id: "spec-001",
    design_run_id: "run-001",
    export_id: "export-001",
  };
  const gap = {
    code: "OPENING_SOURCE_INCOMPLETE",
    discipline: "architecture",
    severity: "blocking",
    blocks_final: true,
    message: "Door geometry is absent from the Architecture Snapshot.",
  };
  const files: Record<string, Uint8Array> = {
    "A-ARCH.dxf": dxf,
    "E-ELECTRICAL.dxf": dxf,
    "P-SANITARY.dxf": dxf,
    "dxf/floor-1.dxf": dxf,
    "proofs/cad_package_contract.json": strToU8(JSON.stringify({ lineage })),
    "proofs/engineering_gaps.json": strToU8(
      JSON.stringify({ gaps: [{ file_name: "A-ARCH.dxf", ...gap }] }),
    ),
  };
  const manifest = {
    schema: "scaffold.dxf.manifest/2",
    ...lineage,
    audit_tag: "SCAFFOLD-RUN:proj-001:run-001",
    cad_package_contract: {
      schema: "scaffold.cad_package_contract/1",
      target_files: [] as string[],
      discipline_files: [
        {
          schema: "scaffold.cad_discipline_package/1",
          discipline: "architecture",
          file_name: "A-ARCH.dxf",
          bytes: dxf.byteLength,
          sha256: createHash("sha256").update(dxf).digest("hex"),
          final_status: "NEEDS_ENGINEER_INPUT",
          sheet_count: 1,
          sheets: [
            {
              sheet_id: "A-201",
              drawing_title: "FLOOR PLAN - LEVEL 1",
              display_scale: "1:50",
              requested_scale: "AUTO_STANDARD",
              viewport_scale: "1:50",
              viewport_twist_deg: 0,
              gap_codes: [gap.code],
              source_status: "derived_preliminary",
            },
          ],
        },
        {
          schema: "scaffold.cad_discipline_package/1",
          discipline: "electrical",
          file_name: "E-ELECTRICAL.dxf",
          bytes: dxf.byteLength,
          sha256: createHash("sha256").update(dxf).digest("hex"),
          final_status: "NEEDS_ENGINEER_REVIEW",
          sheet_count: 1,
          sheets: [
            {
              sheet_id: "E-601",
              drawing_title: "ELECTRICAL SINGLE LINE DIAGRAM",
              display_scale: "NTS",
              requested_scale: "NTS",
              viewport_scale: "1:100",
              viewport_twist_deg: 0,
              gap_codes: [],
              source_status: "calculated",
            },
          ],
        },
        {
          schema: "scaffold.cad_discipline_package/1",
          discipline: "sanitary",
          file_name: "P-SANITARY.dxf",
          bytes: dxf.byteLength,
          sha256: createHash("sha256").update(dxf).digest("hex"),
          final_status: "NEEDS_ENGINEER_REVIEW",
          sheet_count: 1,
          sheets: [
            {
              sheet_id: "P-201",
              drawing_title: "SANITARY AND WATER SUPPLY PLAN - LEVEL 1",
              display_scale: "1:75",
              requested_scale: "1:50",
              viewport_scale: "1:75",
              viewport_twist_deg: 90,
              gap_codes: [],
              source_status: "derived_preliminary",
            },
          ],
        },
      ],
      not_generated: [
        {
          discipline: "structural",
          status: "NOT_GENERATED",
          reason: "No source-proven structural model exists.",
        },
      ],
      proofs: {
        package_contract: "proofs/cad_package_contract.json",
        engineering_gaps: "proofs/engineering_gaps.json",
      },
      proof_hashes: {
        package_contract: createHash("sha256")
          .update(files["proofs/cad_package_contract.json"]!)
          .digest("hex"),
        engineering_gaps: createHash("sha256")
          .update(files["proofs/engineering_gaps.json"]!)
          .digest("hex"),
      },
    },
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
  const fixture = { manifest, files };
  updateDxfFixtureProofs(fixture);
  return fixture;
}

function updateDxfFixtureProofs(
  fixture: ReturnType<typeof createDxfPackageFixture>,
): void {
  const { manifest, files } = fixture;
  const contract = manifest.cad_package_contract;
  const gapProof = JSON.parse(
    new TextDecoder().decode(files[contract.proofs.engineering_gaps]),
  ) as { gaps: { file_name: string }[] };
  contract.target_files = contract.discipline_files.map((row) => row.file_name);
  for (const row of contract.discipline_files)
    row.sheet_count = row.sheets.length;
  const proofs = {
    package_contract: {
      schema: contract.schema,
      lineage: {
        project_id: manifest.project_id,
        spec_id: manifest.spec_id,
        design_run_id: manifest.design_run_id,
        export_id: manifest.export_id,
      },
      files: contract.discipline_files.map((row) => ({
        discipline: row.discipline,
        file_name: row.file_name,
        final_status: row.final_status,
        sheets: row.sheets.map((sheet) => ({
          sheet_id: sheet.sheet_id,
          drawing_title: sheet.drawing_title,
          source_status: sheet.source_status,
          scale: sheet.requested_scale,
          gap_codes: sheet.gap_codes,
        })),
        gaps: gapProof.gaps.filter((gap) => gap.file_name === row.file_name),
      })),
      not_generated: contract.not_generated,
      unsupported_capabilities: [],
    },
    engineering_gaps: {
      schema: "scaffold.engineering_gaps/1",
      gaps: gapProof.gaps,
      not_generated: contract.not_generated,
      unsupported_capabilities: [],
    },
  };
  for (const key of ["package_contract", "engineering_gaps"] as const) {
    const bytes = strToU8(JSON.stringify(proofs[key]));
    files[contract.proofs[key]] = bytes;
    contract.proof_hashes[key] = createHash("sha256")
      .update(bytes)
      .digest("hex");
  }
}

function createDxfPackageBlob(
  {
    manifest,
    files,
  }: {
    manifest: unknown;
    files: Record<string, Uint8Array>;
  } = createDxfPackageFixture(),
): Blob {
  const bytes = zipSync({
    ...files,
    "manifest.json": strToU8(JSON.stringify(manifest)),
  });
  const blob = new Blob([bytes], { type: "application/zip" });
  Object.defineProperty(blob, "arrayBuffer", {
    configurable: true,
    value: async () => Uint8Array.from(bytes).buffer,
  });
  return blob;
}

async function openDxfPackage(blob: Blob): Promise<HTMLElement> {
  vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
  vi.spyOn(api, "fetchDesignRunExports").mockResolvedValue([
    {
      ...exportsList[0]!,
      document_code: "FLR-PLAN-DXF",
      file_format: "zip",
      file_size_bytes: blob.size,
    },
  ]);
  vi.spyOn(api, "downloadExportFile").mockResolvedValue({
    blob,
    contentType: "application/zip",
    filename: "FLR-PLAN-DXF.zip",
  });
  render(<DocumentsPage projectId="proj-001" />, { wrapper: createWrapper() });
  const preview = await screen.findByRole(
    "button",
    { name: "Preview" },
    { timeout: 5000 },
  );
  await userEvent.click(preview);
  return screen.findByRole("dialog", {}, { timeout: 5000 });
}

describe("DocumentsPage", () => {
  beforeEach(() => {
    // Keep the test in the jsdom realm. Node WebCrypto rejects jsdom-owned
    // BufferSource objects on some Linux/Node combinations before hashing.
    vi.stubGlobal("crypto", browserCryptoStub);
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
    vi.unstubAllGlobals();
    createObjectUrlMock.mockClear();
    revokeObjectUrlMock.mockClear();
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
      expect(download).toHaveBeenCalledWith("proj-001", audience, "run-001");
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
    expect(download).toHaveBeenCalledExactlyOnceWith("run-001");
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
    expect(generate).toHaveBeenCalledWith("run-001", "A6");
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
    expect(generate).toHaveBeenCalledWith("run-001", "A7");
  });

  it("shows producer metadata, verified ZIP bytes, lineage and same-blob download", async () => {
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

    expect(await screen.findByText(/พร้อมดาวน์โหลดแล้ว/i)).toBeInTheDocument();
    expect(screen.queryByText(/Design run run-001/i)).not.toBeInTheDocument();
    expect(screen.getByText("Engineer CAD Package")).toBeInTheDocument();
    expect(await screen.findByText("live")).toBeInTheDocument();
    expect(screen.queryByText(/Export export-001/)).not.toBeInTheDocument();
    expect(screen.getByText("2026-05-18")).toHaveAttribute(
      "datetime",
      "2026-05-18T00:00:00Z",
    );

    await userEvent.click(
      await screen.findByRole("button", { name: "Preview" }),
    );

    const dialog = await screen.findByRole("dialog");
    expect(
      await within(dialog).findByTestId("dxf-package-preview"),
    ).toBeInTheDocument();
    expect(dialog).toHaveAttribute("data-preview-export-id", "export-001");
    expect(dialog).toHaveAttribute(
      "data-preview-object-url",
      "blob:scaffold-preview",
    );
    expect(dialog).toHaveAttribute(
      "data-preview-byte-size",
      String(packageBlob.size),
    );
    expect(within(dialog).getByText("A-ARCH.dxf")).toBeInTheDocument();
    expect(within(dialog).getByText("E-ELECTRICAL.dxf")).toBeInTheDocument();
    expect(within(dialog).getByText("P-SANITARY.dxf")).toBeInTheDocument();
    expect(
      within(dialog).getByText("SANITARY AND WATER SUPPLY PLAN - LEVEL 1"),
    ).toBeInTheDocument();
    expect(within(dialog).getByText("Viewport 1:75")).toBeInTheDocument();
    expect(within(dialog).getByText("Requested 1:50")).toBeInTheDocument();
    expect(within(dialog).getByText("Twist 90 deg")).toBeInTheDocument();
    expect(within(dialog).getByText("Scale NTS")).toBeInTheDocument();
    expect(
      within(dialog).getAllByText(/OPENING_SOURCE_INCOMPLETE/).length,
    ).toBeGreaterThan(0);
    expect(
      within(dialog).getByText(/Door geometry is absent/),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText("No source-proven structural model exists."),
    ).toBeInTheDocument();
    expect(
      within(dialog).queryByText("Legacy floor package"),
    ).not.toBeInTheDocument();
    expect(
      within(dialog).getAllByText("Bytes and SHA-256 verified"),
    ).toHaveLength(3);
    const entry =
      createDxfPackageFixture().manifest.cad_package_contract
        .discipline_files[0]!;
    expect(dialog).toHaveTextContent(`${entry.bytes.toLocaleString()} bytes`);
    expect(within(dialog).getAllByText(entry.sha256)).toHaveLength(3);
    await userEvent.click(within(dialog).getByText("Package lineage"));
    const zipHash = createHash("sha256")
      .update(new Uint8Array(await packageBlob.arrayBuffer()))
      .digest("hex");
    expect(within(dialog).getByText(zipHash)).toBeVisible();
    for (const value of ["proj-001", "run-001", "spec-001", "export-001"]) {
      expect(within(dialog).getAllByText(value).length).toBeGreaterThan(0);
    }
    expect(
      within(dialog).getByText("Project, design run and export matched"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Download FLR-PLAN-DXF.zip" }),
    ).toBeInTheDocument();
    expect(api.downloadExportFile).toHaveBeenCalledWith("export-001");
    expect(api.downloadExportFile).toHaveBeenCalledTimes(1);
    expect(createObjectUrlMock).toHaveBeenCalledTimes(1);

    const anchorClick = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});
    await userEvent.click(
      within(dialog).getByRole("button", { name: "Download FLR-PLAN-DXF.zip" }),
    );
    expect(anchorClick).toHaveBeenCalledTimes(1);
    expect(createObjectUrlMock).toHaveBeenLastCalledWith(packageBlob);
    expect(api.downloadExportFile).toHaveBeenCalledTimes(1);

    await userEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(revokeObjectUrlMock).toHaveBeenCalledWith("blob:scaffold-preview");
  });

  it.each([
    {
      code: "ARCH_DOOR_SOURCE_GAP",
      message:
        "Door geometry is absent from the Architecture Snapshot; no door symbol was synthesized.",
    },
    {
      code: "ARCH_WINDOW_SOURCE_GAP",
      message:
        "Window geometry is absent from the Architecture Snapshot; no window symbol was synthesized.",
    },
    {
      code: "ARCH_OPENING_SOURCE_GAP",
      message:
        "Opening schedule omitted: no source-proven door or window is available.",
    },
  ])(
    "keeps propagated $code visible on A/E/P despite verified file integrity",
    async ({ code, message }) => {
      const fixture = createDxfPackageFixture();
      const contract = fixture.manifest.cad_package_contract;
      const electrical = contract.discipline_files[1]!;
      electrical.sheets.push({
        ...contract.discipline_files[0]!.sheets[0]!,
        sheet_id: "E-201",
        drawing_title: "LIGHTING PLAN - LEVEL 1",
      });
      for (const discipline of contract.discipline_files) {
        discipline.final_status = "NEEDS_ENGINEER_INPUT";
        for (const sheet of discipline.sheets) {
          if (sheet.sheet_id === "E-601") continue;
          sheet.gap_codes = [code];
          sheet.source_status = "needs_engineer_input";
        }
      }
      const proofPath = contract.proofs.engineering_gaps;
      fixture.files[proofPath] = strToU8(
        JSON.stringify({
          schema: "scaffold.engineering_gaps/1",
          gaps: contract.discipline_files.map((discipline) => ({
            file_name: discipline.file_name,
            code,
            message,
            discipline: "architecture",
            severity: "blocking",
            blocks_final: true,
            source_path: "drawing_set.composition.floors[*].openings",
          })),
          not_generated: contract.not_generated,
          unsupported_capabilities: [],
        }),
      );
      updateDxfFixtureProofs(fixture);

      const dialog = await openDxfPackage(createDxfPackageBlob(fixture));
      const gaps = await within(dialog).findByRole("region", {
        name: "Engineering gaps",
      });
      expect(within(gaps).getAllByText(code)).toHaveLength(3);
      for (const text of within(gaps).getAllByText(message)) {
        expect(text).toBeVisible();
      }
      expect(gaps).toHaveTextContent("Architecture / Blocking");
      for (const discipline of contract.discipline_files) {
        const article = within(dialog)
          .getByText(discipline.file_name)
          .closest("article")!;
        expect(within(article).getByText(`Gaps: ${code}`)).toBeVisible();
        expect(
          within(article).getAllByText("Needs Engineer Input"),
        ).toHaveLength(2);
        expect(
          within(article).getByText("Bytes and SHA-256 verified"),
        ).toBeVisible();
      }
      const sld = within(dialog).getByText("E-601").closest("li")!;
      expect(within(sld).getByText("Calculated")).toBeVisible();
      expect(within(sld).getByText("Scale NTS")).toBeVisible();
      expect(within(sld).queryByText(/Gaps:/)).not.toBeInTheDocument();
      expect(within(dialog).queryByRole("alert")).not.toBeInTheDocument();
    },
  );

  it.each([
    ["missing file", "CAD file is missing"],
    ["byte count", "size mismatch"],
    ["same-length tamper", "SHA-256 mismatch"],
    ["hash", "SHA-256 mismatch"],
    ["missing hash", "SHA-256 is missing or invalid"],
    ["proof hash", "SHA-256 mismatch"],
  ])(
    "rejects %s without falling back to legacy success",
    async (mutation, error) => {
      const fixture = createDxfPackageFixture();
      const row = fixture.manifest.cad_package_contract.discipline_files[2]!;
      if (mutation === "missing file") delete fixture.files[row.file_name];
      if (mutation === "byte count") row.bytes += 1;
      if (mutation === "same-length tamper") {
        const changed = Uint8Array.from(fixture.files[row.file_name]!);
        changed[0] = 1;
        fixture.files[row.file_name] = changed;
      }
      if (mutation === "hash") row.sha256 = "0".repeat(64);
      if (mutation === "missing hash") row.sha256 = "";
      if (mutation === "proof hash")
        fixture.manifest.cad_package_contract.proof_hashes.engineering_gaps =
          "0".repeat(64);
      const dialog = await openDxfPackage(createDxfPackageBlob(fixture));
      expect(await within(dialog).findByRole("alert")).toHaveTextContent(error);
      expect(
        within(dialog).queryByTestId("dxf-package-preview"),
      ).not.toBeInTheDocument();
      expect(
        within(dialog).getByRole("button", {
          name: "Download unverified FLR-PLAN-DXF.zip",
        }),
      ).toBeInTheDocument();
    },
  );

  it.each([false, true])(
    "uses discipline files without requiring legacy content (omit rows: %s)",
    async (omitRows) => {
      const fixture = createDxfPackageFixture();
      delete fixture.files["dxf/floor-1.dxf"];
      const blob = createDxfPackageBlob({
        ...fixture,
        manifest: {
          ...fixture.manifest,
          floors: omitRows ? undefined : fixture.manifest.floors,
        },
      });
      const dialog = await openDxfPackage(blob);
      expect(
        await within(dialog).findByText("P-SANITARY.dxf"),
      ).toBeInTheDocument();
      expect(within(dialog).queryByRole("alert")).not.toBeInTheDocument();
    },
  );

  it("retains the explicitly labeled legacy floor fallback", async () => {
    const fixture = createDxfPackageFixture();
    for (const name of Object.keys(fixture.files)) {
      if (name !== "dxf/floor-1.dxf") delete fixture.files[name];
    }
    const dialog = await openDxfPackage(
      createDxfPackageBlob({
        ...fixture,
        manifest: { ...fixture.manifest, cad_package_contract: undefined },
      }),
    );
    expect(
      await within(dialog).findByText("Legacy floor package"),
    ).toBeInTheDocument();
    expect(within(dialog).getByText("1:75")).toBeInTheDocument();
    expect(within(dialog).getByText("A-ROOM, A-WALL")).toBeInTheDocument();
    expect(
      within(dialog).getByText(/architecture=derived_preliminary/),
    ).toBeInTheDocument();
    expect(
      within(dialog).queryByLabelText("CAD discipline files"),
    ).not.toBeInTheDocument();
  });

  it("shows declared conditional structural inventory without proving source geometry", async () => {
    const fixture = createDxfPackageFixture();
    const structural = {
      ...fixture.manifest.cad_package_contract.discipline_files[0]!,
      discipline: "structural",
      file_name: "S-STRUCTURAL-PRELIM.dxf",
      sheets: [
        {
          ...fixture.manifest.cad_package_contract.discipline_files[0]!
            .sheets[0]!,
          sheet_id: "S-001",
          drawing_title: "STRUCTURAL PRELIMINARY",
          gap_codes: ["NEEDS_ENGINEER_INPUT"],
        },
      ],
    };
    fixture.files[structural.file_name] = fixture.files["A-ARCH.dxf"]!;
    fixture.manifest.cad_package_contract.discipline_files.push(structural);
    fixture.manifest.cad_package_contract.not_generated = [];
    updateDxfFixtureProofs(fixture);
    const dialog = await openDxfPackage(createDxfPackageBlob(fixture));
    expect(
      await within(dialog).findByText("S-STRUCTURAL-PRELIM.dxf"),
    ).toBeInTheDocument();
    expect(
      within(dialog).queryByText("No source-proven structural model exists."),
    ).not.toBeInTheDocument();
  });

  it.each(["project_id", "design_run_id", "export_id"] as const)(
    "rejects %s mismatching the selected API context",
    async (key) => {
      const fixture = createDxfPackageFixture();
      fixture.manifest[key] = "different-id";
      const dialog = await openDxfPackage(createDxfPackageBlob(fixture));
      expect(await within(dialog).findByRole("alert")).toHaveTextContent(
        `Lineage mismatch: ${key}`,
      );
    },
  );

  it("rejects conflicting embedded spec lineage without inventing an API spec ID", async () => {
    const fixture = createDxfPackageFixture();
    fixture.manifest.spec_id = "different-spec";
    const dialog = await openDxfPackage(createDxfPackageBlob(fixture));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "Lineage mismatch: spec_id",
    );
  });

  it("makes the package searchable under its new name without changing its code", async () => {
    vi.spyOn(api, "fetchProjectSchedule").mockResolvedValue(schedule);
    vi.spyOn(api, "fetchDesignRunExports").mockResolvedValue([]);
    render(<DocumentsPage projectId="proj-001" />, {
      wrapper: createWrapper(),
    });
    await userEvent.type(screen.getByRole("searchbox"), "Engineer CAD Package");
    const card = await screen.findByTestId("document-card");
    expect(card).toHaveTextContent("Engineer CAD Package");
    expect(card).toHaveTextContent("FLR-PLAN-DXF");
  });

  it("keeps verification unavailable distinct from verified content", async () => {
    vi.stubGlobal("crypto", {});
    const dialog = await openDxfPackage(createDxfPackageBlob());
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "SHA-256 verification is unavailable",
    );
    expect(
      within(dialog).queryByText("Bytes and SHA-256 verified"),
    ).not.toBeInTheDocument();
  });

  it("rejects a missing modern lineage value", async () => {
    const fixture = createDxfPackageFixture();
    fixture.manifest.export_id = "";
    const dialog = await openDxfPackage(createDxfPackageBlob(fixture));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "Manifest lineage is missing: export_id",
    );
  });

  it("rejects a missing declared proof instead of hiding its gaps", async () => {
    const fixture = createDxfPackageFixture();
    delete fixture.files["proofs/engineering_gaps.json"];
    const dialog = await openDxfPackage(createDxfPackageBlob(fixture));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "Package proof is missing: engineering_gaps",
    );
  });

  it("rejects malformed discipline rows instead of presenting legacy success", async () => {
    const fixture = createDxfPackageFixture();
    const dialog = await openDxfPackage(
      createDxfPackageBlob({
        ...fixture,
        manifest: {
          ...fixture.manifest,
          cad_package_contract: {
            ...fixture.manifest.cad_package_contract,
            discipline_files: {},
          },
        },
      }),
    );
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "discipline_files must be an array",
    );
  });

  it.each(["package_contract", "engineering_gaps"] as const)(
    "rejects missing proof key %s even when the proof file still exists",
    async (key) => {
      const fixture = createDxfPackageFixture();
      Reflect.deleteProperty(fixture.manifest.cad_package_contract.proofs, key);
      const dialog = await openDxfPackage(createDxfPackageBlob(fixture));
      expect(await within(dialog).findByRole("alert")).toHaveTextContent(
        `Package proof is missing: ${key}`,
      );
      expect(
        within(dialog).queryByTestId("dxf-package-preview"),
      ).not.toBeInTheDocument();
    },
  );

  it.each([
    { label: "null", value: null },
    { label: "array", value: [] },
    { label: "string", value: "invalid" },
    { label: "empty object", value: {} },
  ])(
    "rejects malformed modern contract $label instead of legacy fallback",
    async ({ value: cadPackage }) => {
      const fixture = createDxfPackageFixture();
      const dialog = await openDxfPackage(
        createDxfPackageBlob({
          ...fixture,
          manifest: { ...fixture.manifest, cad_package_contract: cadPackage },
        }),
      );
      expect(await within(dialog).findByRole("alert")).toHaveTextContent(
        /cad_package_contract/,
      );
      expect(
        within(dialog).queryByText("Legacy floor package"),
      ).not.toBeInTheDocument();
    },
  );

  it.each([
    { label: "missing", rows: undefined },
    { label: "empty", rows: [] },
  ])("rejects $label modern discipline inventory", async ({ rows }) => {
    const fixture = createDxfPackageFixture();
    const dialog = await openDxfPackage(
      createDxfPackageBlob({
        ...fixture,
        manifest: {
          ...fixture.manifest,
          cad_package_contract: {
            ...fixture.manifest.cad_package_contract,
            discipline_files: rows,
          },
        },
      }),
    );
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      /discipline_files/,
    );
  });

  it("rejects a stripped modern contract while its ZIP proof remains", async () => {
    const fixture = createDxfPackageFixture();
    const dialog = await openDxfPackage(
      createDxfPackageBlob({
        ...fixture,
        manifest: { ...fixture.manifest, cad_package_contract: undefined },
      }),
    );
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      /cad_package_contract/,
    );
  });

  it.each(["manifest", "cad_package_contract", "discipline"])(
    "rejects an unsupported %s schema",
    async (target) => {
      const fixture = createDxfPackageFixture();
      const contract = fixture.manifest.cad_package_contract;
      const row =
        target === "manifest"
          ? fixture.manifest
          : target === "discipline"
            ? contract.discipline_files[0]!
            : contract;
      row.schema = "unsupported/999";
      const dialog = await openDxfPackage(createDxfPackageBlob(fixture));
      expect(await within(dialog).findByRole("alert")).toHaveTextContent(
        /schema/,
      );
    },
  );

  it.each([
    ["package_contract", "schema"],
    ["package_contract", "files"],
    ["package_contract", "not_generated"],
    ["engineering_gaps", "schema"],
    ["engineering_gaps", "gaps"],
    ["engineering_gaps", "not_generated"],
  ] as const)(
    "rejects missing %s.%s with a valid proof hash",
    async (key, field) => {
      const fixture = createDxfPackageFixture();
      const contract = fixture.manifest.cad_package_contract;
      const path = contract.proofs[key];
      const proof = JSON.parse(
        new TextDecoder().decode(fixture.files[path]),
      ) as Record<string, unknown>;
      Reflect.deleteProperty(proof, field);
      fixture.files[path] = strToU8(JSON.stringify(proof));
      contract.proof_hashes[key] = createHash("sha256")
        .update(fixture.files[path])
        .digest("hex");
      const dialog = await openDxfPackage(createDxfPackageBlob(fixture));
      expect(await within(dialog).findByRole("alert")).toHaveTextContent(field);
    },
  );

  it.each(["target_files", "not_generated"] as const)(
    "rejects malformed manifest %s instead of treating it as empty",
    async (field) => {
      const fixture = createDxfPackageFixture();
      const dialog = await openDxfPackage(
        createDxfPackageBlob({
          ...fixture,
          manifest: {
            ...fixture.manifest,
            cad_package_contract: {
              ...fixture.manifest.cad_package_contract,
              [field]: null,
            },
          },
        }),
      );
      expect(await within(dialog).findByRole("alert")).toHaveTextContent(field);
    },
  );

  it.each([
    "missing discipline row",
    "missing target",
    "unlisted ZIP discipline",
    "missing sheet row",
    "extra sheet row",
    "hidden sheet gaps",
    "hidden omission",
    "changed omission reason",
  ])("rejects %s against unchanged hash-verified proofs", async (mutation) => {
    const fixture = createDxfPackageFixture();
    const contract = fixture.manifest.cad_package_contract;
    const row = contract.discipline_files[0]!;
    if (mutation === "missing sheet row") {
      row.sheets.push({ ...row.sheets[0]!, sheet_id: "A-202" });
      updateDxfFixtureProofs(fixture);
    }
    const hashes = { ...contract.proof_hashes };
    if (mutation === "missing discipline row") contract.discipline_files.pop();
    if (mutation === "missing target") contract.target_files.pop();
    if (mutation === "unlisted ZIP discipline")
      fixture.files["P-UNLISTED.dxf"] = fixture.files["P-SANITARY.dxf"]!;
    if (mutation === "missing sheet row") {
      row.sheets.pop();
      row.sheet_count -= 1;
    }
    if (mutation === "extra sheet row") {
      row.sheets.push({ ...row.sheets[0]!, sheet_id: "A-999" });
      row.sheet_count += 1;
    }
    if (mutation === "hidden sheet gaps") row.sheets[0]!.gap_codes = [];
    if (mutation === "hidden omission") contract.not_generated = [];
    if (mutation === "changed omission reason")
      contract.not_generated[0]!.reason = "Not needed";
    const dialog = await openDxfPackage(createDxfPackageBlob(fixture));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      /mismatch/,
    );
    expect(contract.proof_hashes).toEqual(hashes);
    expect(
      within(dialog).queryByTestId("dxf-package-preview"),
    ).not.toBeInTheDocument();
  });

  it("rejects a hidden omission in a validly hashed gaps proof", async () => {
    const fixture = createDxfPackageFixture();
    const contract = fixture.manifest.cad_package_contract;
    const path = contract.proofs.engineering_gaps;
    const proof = JSON.parse(
      new TextDecoder().decode(fixture.files[path]),
    ) as Record<string, unknown>;
    proof.not_generated = [];
    fixture.files[path] = strToU8(JSON.stringify(proof));
    contract.proof_hashes.engineering_gaps = createHash("sha256")
      .update(fixture.files[path])
      .digest("hex");
    const dialog = await openDxfPackage(createDxfPackageBlob(fixture));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      /omission mismatch/i,
    );
  });

  it("accepts reordered manifest inventory without rewriting source proofs", async () => {
    const fixture = createDxfPackageFixture();
    fixture.manifest.cad_package_contract.discipline_files.reverse();
    fixture.manifest.cad_package_contract.target_files.reverse();
    const dialog = await openDxfPackage(createDxfPackageBlob(fixture));
    expect(
      await within(dialog).findByTestId("dxf-package-preview"),
    ).toBeInTheDocument();
    expect(within(dialog).queryByRole("alert")).not.toBeInTheDocument();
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

    expect(api.generateDesignRunExport).toHaveBeenCalledWith(
      "run-001",
      "OWNER-SUMMARY",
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
    expect(genOne).toHaveBeenCalledWith("run-001", "OWNER-SUMMARY");
    expect(genOne).toHaveBeenCalledWith("run-001", "X2");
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
      undefined,
      "current-batch",
    );
    expect(statusRequest).toHaveBeenCalledWith("run-001", "current-batch");
    expect(screen.getByRole("button", { name: "Preview" })).toBeEnabled();
  });
});
