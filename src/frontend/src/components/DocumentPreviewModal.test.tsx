import { createHash, webcrypto } from "node:crypto";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { strToU8, zipSync } from "fflate";
import { getDocument } from "pdfjs-dist";
import { StrictMode, useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import * as api from "../services/scaffoldApi";
import {
  DocumentPreviewModal,
  readDxfZipPreview,
  type PreviewState,
} from "./DocumentPreviewModal";
import { buildDocuments } from "./documentsCatalog";

vi.mock("pdfjs-dist", () => ({
  GlobalWorkerOptions: {},
  getDocument: vi.fn(),
}));

const documents = buildDocuments(
  ["BIM-MODEL", "FLR-PLAN-PDF"].map((code) => ({
    document_code: code,
    document_name: code,
    exported_at: "2026-05-18T00:00:00Z",
    file_format: code === "BIM-MODEL" ? "ifc" : "pdf",
    file_size_bytes: 128,
    id: `export-${code}`,
  })),
  {
    design_run_id: "run-1",
    project_id: "p",
    project_name: "House Test",
    rows: [],
  },
);
const model = documents.find((row) => row.code === "BIM-MODEL")!;
const plan = documents.find((row) => row.code === "FLR-PLAN-PDF")!;

/** Stands in for the documents page: a control before and after the opener. */
function Page({
  file = model,
  onClose,
  openerLeaves = false,
}: {
  file?: typeof model;
  onClose: () => void;
  openerLeaves?: boolean;
}) {
  const [preview, setPreview] = useState<PreviewState | null>(null);
  return (
    <>
      <button type="button">Before</button>
      {!(openerLeaves && preview) && (
        <button
          type="button"
          onClick={() => setPreview({ document: file, state: "loading" })}
        >
          Open
        </button>
      )}
      {preview && (
        <DocumentPreviewModal
          preview={preview}
          onPreviewChange={setPreview}
          onClose={() => {
            onClose();
            setPreview(null);
          }}
        />
      )}
      <button type="button">After</button>
    </>
  );
}

const button = (name: string | RegExp) => screen.getByRole("button", { name });
const opener = () => button("Open");
const close = () => button("Close");
const save = () => button(/^Download/);

describe("DocumentPreviewModal keyboard focus", () => {
  let answer: (download: api.ExportDownload) => void;
  let refuse: (error: Error) => void;
  let signals: (AbortSignal | undefined)[];
  let revoked: string[];
  const onClose = vi.fn();

  beforeEach(() => {
    signals = [];
    revoked = [];
    onClose.mockClear();
    vi.spyOn(api, "downloadExportFile").mockImplementation(
      (_id, signal) =>
        new Promise((resolve, reject) => {
          signals.push(signal);
          answer = resolve;
          refuse = reject;
        }),
    );
    Object.defineProperty(URL, "createObjectURL", {
      configurable: true,
      value: () => "blob:preview",
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      configurable: true,
      value: (url: string) => revoked.push(url),
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  /** Open the preview with the keyboard only. */
  async function openWithKeyboard() {
    const user = userEvent.setup();
    opener().focus();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("dialog")).toContainElement(close());
    expect(close()).toHaveFocus();
    return user;
  }

  async function finishLoading(
    // jsdom may not read a blob as text.
    blob: Blob = Object.assign(new Blob(["file"]), {
      slice: () => ({ text: async () => "file" }) as Blob,
    }),
  ) {
    answer({
      blob,
      contentType: "application/zip",
      filename: "file.zip",
    });
    await screen.findByRole("button", { name: /^Download/ });
  }

  it("holds the focus while loading, and Escape cancels the request", async () => {
    render(<Page onClose={onClose} />);
    const user = await openWithKeyboard();
    await user.tab();
    expect(close()).toHaveFocus();
    await user.tab({ shift: true });
    expect(close()).toHaveFocus();
    expect(signals[0]?.aborted).toBe(false);

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(signals.map((signal) => signal?.aborted)).toEqual([true]);
    expect(opener()).toHaveFocus();

    // A closed preview listens to nothing, and the page has its own Tab order back.
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
    await user.tab();
    expect(button("After")).toHaveFocus();
  });

  it("goes round the ready file and releases it once on Escape", async () => {
    render(<Page onClose={onClose} />);
    const user = await openWithKeyboard();
    await finishLoading();
    // The answer must not move a reader who is already inside.
    expect(close()).toHaveFocus();
    await user.tab();
    expect(save()).toHaveFocus();
    await user.tab();
    expect(close()).toHaveFocus();
    await user.tab({ shift: true });
    expect(save()).toHaveFocus();
    expect(revoked).toEqual([]);

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(revoked).toEqual(["blob:preview"]);
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(opener()).toHaveFocus();
  });

  it("holds the focus after an error, and the close button still works", async () => {
    render(<Page onClose={onClose} />);
    const user = await openWithKeyboard();
    refuse(new Error("offline"));
    await screen.findByText(/could not be opened/);
    await user.tab();
    expect(close()).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(opener()).toHaveFocus();
  });

  it("goes on from the last place when the focus is outside", async () => {
    render(<Page onClose={onClose} />);
    const user = await openWithKeyboard();
    await finishLoading();
    close().blur();
    expect(document.body).toHaveFocus();
    await user.tab();
    expect(save()).toHaveFocus();
    button("Before").focus();
    await user.tab({ shift: true });
    expect(close()).toHaveFocus();
    close().blur();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("keeps the place in a PDF when a page button or a sheet tile goes away", async () => {
    const page = {
      getViewport: () => ({ width: 500, height: 300 }),
      getTextContent: async () => ({ items: [] }),
      render: () => ({ promise: Promise.resolve(), cancel: () => {} }),
    };
    vi.mocked(getDocument).mockReturnValue({
      promise: Promise.resolve({
        numPages: 2,
        getPage: async () => page,
        getOptionalContentConfig: async () => new Map(),
      }),
      destroy: () => {},
    } as unknown as ReturnType<typeof getDocument>);
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
      drawImage: () => {},
      getImageData: () => ({ data: [0, 0, 0, 255] }),
    } as unknown as CanvasRenderingContext2D);
    render(
      <QueryClientProvider client={new QueryClient()}>
        <Page file={plan} onClose={onClose} />
      </QueryClientProvider>,
    );
    const user = await openWithKeyboard();
    await finishLoading(
      Object.assign(new Blob(), {
        arrayBuffer: async () => new ArrayBuffer(1),
      }),
    );
    const next = await screen.findByRole("button", { name: "Next PDF page" });
    await waitFor(() => expect(next).toBeEnabled());
    const previous = button("Previous PDF page");
    const sheet = screen.getByRole("combobox", { name: "เลือกแผ่น" });

    // The last page disables the button that was just pressed.
    next.focus();
    await user.keyboard("{Enter}");
    expect(next).toBeDisabled();
    await user.tab();
    expect(sheet).toHaveFocus();
    await user.tab({ shift: true });
    expect(previous).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(previous).toBeDisabled();
    await user.tab({ shift: true });
    expect(close()).toHaveFocus();

    // Choosing a sheet from the list does not move the focus.
    await user.selectOptions(sheet, "2");
    expect(sheet).toHaveFocus();
    expect(next).toBeDisabled();

    // Opening a tile removes the whole grid.
    const all = button("ดูทุกแผ่น");
    const openTile = async (index: number) => {
      all.focus();
      await user.keyboard("{Enter}");
      screen.getAllByTestId("pdf-sheet-tile")[index]!.focus();
      await user.keyboard("{Enter}");
      expect(screen.queryByTestId("pdf-sheet-tile")).toBeNull();
      expect(document.body).toHaveFocus();
    };
    await openTile(1);
    await user.tab();
    expect(save()).toHaveFocus();
    await openTile(0);
    await user.tab({ shift: true });
    expect(all).toHaveFocus();
    await openTile(1);
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(opener()).toHaveFocus();
  });

  it("leaves Escape to an inner control that uses it, and closes once", async () => {
    render(<Page onClose={onClose} />);
    const user = await openWithKeyboard();
    await finishLoading();
    const inner = save();
    const use = (event: Event) => event.preventDefault();
    inner.addEventListener("keydown", use);
    inner.focus();
    await user.keyboard("{Escape}");
    expect(onClose).not.toHaveBeenCalled();
    expect(inner).toHaveFocus();

    inner.removeEventListener("keydown", use);
    // Holding the key down after that must not close the preview by itself.
    fireEvent.keyDown(inner, { key: "Escape", repeat: true });
    expect(onClose).not.toHaveBeenCalled();
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("does not look for an opener that has left the page", async () => {
    render(<Page onClose={onClose} openerLeaves />);
    const user = await openWithKeyboard();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.body).toHaveFocus();
  });

  it("returns to the opener in strict mode, where effects start twice", async () => {
    render(
      <StrictMode>
        <Page onClose={onClose} />
      </StrictMode>,
    );
    const user = await openWithKeyboard();
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(opener()).toHaveFocus();
  });
});

describe("CAD package with system plans", () => {
  const digest = (bytes: Uint8Array) =>
    createHash("sha256").update(bytes).digest("hex");
  const lineage = {
    project_id: "p",
    spec_id: "spec-1",
    design_run_id: "run-1",
    export_id: "export-1",
  };

  /** The smallest package that the preview accepts: one discipline file and one network plan. */
  function cadPackage(change: (system: Record<string, unknown>) => void) {
    const architecture = strToU8("architecture");
    const network = strToU8("network");
    const sheet = {
      sheet_id: "A-101",
      drawing_title: "FLOOR PLAN",
      source_status: "derived_preliminary",
      gap_codes: [],
    };
    const file = {
      discipline: "architecture",
      file_name: "A-ARCH.dxf",
      final_status: "needs_engineer_input",
    };
    const contract = strToU8(
      JSON.stringify({
        schema: "scaffold.cad_package_contract/2",
        lineage,
        files: [{ ...file, sheets: [{ ...sheet, scale: "1:100" }], gaps: [] }],
        not_generated: [],
      }),
    );
    const gaps = strToU8(
      JSON.stringify({
        schema: "scaffold.engineering_gaps/1",
        gaps: [],
        not_generated: [],
      }),
    );
    const system: Record<string, unknown> = {
      file_name: "E-NETWORK-F1.dxf",
      sheet_number: "E-301",
      title: "COMMUNICATION PLAN L1",
      sha256: digest(network),
      bytes: network.byteLength,
      paper_format: "A3",
      drawing_scale: "1:150",
      source_status: "derived_preliminary",
      items: ["RK-01", "DT-01"],
      devices: ["SPD"],
      lines: { "DT-01:CD": 8.5 },
    };
    change(system);
    const manifest = {
      schema: "scaffold.dxf.manifest/2",
      ...lineage,
      cad_package_contract: {
        schema: "scaffold.cad_package_contract/2",
        target_files: ["A-ARCH.dxf"],
        discipline_files: [
          {
            schema: "scaffold.cad_discipline_package/1",
            ...file,
            bytes: architecture.byteLength,
            sha256: digest(architecture),
            sheet_count: 1,
            sheets: [{ ...sheet, requested_scale: "1:100" }],
          },
        ],
        proofs: {
          package_contract: "proofs/contract.json",
          engineering_gaps: "proofs/gaps.json",
        },
        proof_hashes: {
          package_contract: digest(contract),
          engineering_gaps: digest(gaps),
        },
        not_generated: [],
      },
      system_drawings: [system],
    };
    const bytes = zipSync({
      "A-ARCH.dxf": architecture,
      "E-NETWORK-F1.dxf": network,
      "proofs/contract.json": contract,
      "proofs/gaps.json": gaps,
      "manifest.json": strToU8(JSON.stringify(manifest)),
    });
    // jsdom has no arrayBuffer on its Blob.
    return { arrayBuffer: async () => bytes.slice().buffer } as Blob;
  }

  beforeEach(() => vi.stubGlobal("crypto", webcrypto));
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("lists the network plan with its parts beside the discipline files", async () => {
    const file = { ...plan, format: "DXF" } as typeof plan;
    const dxfZipPreview = await readDxfZipPreview(
      cadPackage(() => {}),
      { ...file, export: null },
    );
    render(
      <DocumentPreviewModal
        preview={{ document: file, state: "ready", dxfZipPreview }}
        onPreviewChange={() => {}}
        onClose={() => {}}
      />,
    );
    expect(screen.getByText("A-ARCH.dxf")).toBeVisible();
    const plans = within(screen.getByLabelText("CAD system plans"));
    expect(plans.getByText("E-NETWORK-F1.dxf")).toBeVisible();
    expect(plans.getByText("COMMUNICATION PLAN L1")).toBeVisible();
    expect(
      plans.getByText("3 parts, 1 lines: RK-01, DT-01, SPD"),
    ).toBeVisible();
  });

  it.each([
    ["sha256", "0".repeat(64), "SHA-256 mismatch: E-NETWORK-F1.dxf"],
    ["bytes", 1, "CAD file size mismatch: E-NETWORK-F1.dxf"],
    ["file_name", "E-NETWORK-F2.dxf", "CAD file is missing: E-NETWORK-F2.dxf"],
    ["file_name", "A-ARCH.dxf", "Duplicate CAD file: A-ARCH.dxf"],
  ])("refuses a plan whose %s is %s", async (key, value, message) => {
    const zip = cadPackage((system) => {
      system[key] = value;
    });
    await expect(
      readDxfZipPreview(zip, { ...plan, export: null }),
    ).rejects.toThrow(message);
  });
});
