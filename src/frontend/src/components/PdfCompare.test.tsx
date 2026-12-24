import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import * as api from "../services/scaffoldApi";
import type { DocumentViewModel } from "./documentsCatalog";
import PdfCompare from "./PdfCompare";

vi.mock("./PdfPreviewCanvas", () => ({
  default: ({ title }: { title: string }) => <div>sheet {title}</div>,
}));

const row = (code: string, patch: Partial<DocumentViewModel> = {}) =>
  ({
    code,
    title: `Title ${code}`,
    format: "PDF",
    status: "live",
    export: { id: `export-${code}` },
    sourceContext: { project_id: "p", design_run_id: "run-1" },
    ...patch,
  }) as DocumentViewModel;

function show(documents: DocumentViewModel[]) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <PdfCompare current={row("A2")} documents={documents}>
        <p>first sheet</p>
      </PdfCompare>
    </QueryClientProvider>,
  );
}

describe("PdfCompare", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("opens a second sheet of the same run beside the first", async () => {
    const download = vi.spyOn(api, "downloadExportFile").mockResolvedValue({
      blob: new Blob(["pdf"]),
      contentType: "application/pdf",
      filename: "A6.pdf",
    });
    show([
      row("A2"),
      row("A6"),
      row("BOQ-ARCH", { format: "XLSX" }),
      row("A7", { export: null }),
      row("A-11", {
        sourceContext: { project_id: "p", design_run_id: "run-2" },
      }),
    ]);

    const choice = screen.getByRole("combobox", { name: /เทียบกับ/ });
    expect(
      [...choice.querySelectorAll("option")].map((option) => option.value),
    ).toEqual(["", "A6"]);
    expect(download).not.toHaveBeenCalled();
    fireEvent.change(choice, { target: { value: "A6" } });

    expect(await screen.findByText("sheet Title A6")).toBeInTheDocument();
    expect(screen.getByText("first sheet")).toBeInTheDocument();
    expect(download).toHaveBeenCalledWith("export-A6");
  });

  it("offers a retry when the second file cannot be opened", async () => {
    vi.spyOn(api, "downloadExportFile").mockRejectedValue(new Error("gone"));
    show([row("A2"), row("A6")]);
    fireEvent.change(screen.getByRole("combobox"), {
      target: { value: "A6" },
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("A6");
    expect(screen.getByText("first sheet")).toBeInTheDocument();
  });
});
