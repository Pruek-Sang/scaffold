import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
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
    expect(download).toHaveBeenCalledExactlyOnceWith(
      "export-A6",
      expect.any(AbortSignal),
    );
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

  it("cancels the second file on another choice, another run and close", async () => {
    const finish = new Map<string, () => void>();
    const signals = new Map<string, AbortSignal | undefined>();
    vi.spyOn(api, "downloadExportFile").mockImplementation(
      (id, signal) =>
        new Promise((resolve) => {
          signals.set(id, signal);
          finish.set(id, () =>
            resolve({
              blob: new Blob([id]),
              contentType: "application/pdf",
              filename: `${id}.pdf`,
            }),
          );
        }),
    );
    const client = new QueryClient();
    const page = (run: string) => {
      const [current, ...others] = ["A2", "A6", "A7"].map((code) =>
        row(code, {
          export: { id: `${run}-${code}` } as DocumentViewModel["export"],
          sourceContext: { project_id: "p", design_run_id: run },
        }),
      );
      return (
        <QueryClientProvider client={client}>
          <PdfCompare current={current!} documents={others}>
            <p>first sheet</p>
          </PdfCompare>
        </QueryClientProvider>
      );
    };
    const choose = (value: string) =>
      fireEvent.change(screen.getByRole("combobox"), { target: { value } });
    // No file may stay in memory after its sheet is gone.
    const released = (id: string) =>
      waitFor(() =>
        expect(
          client.getQueryCache().find({ queryKey: ["compare-export", id] }),
        ).toBeUndefined(),
      );
    const view = render(page("run-1"));

    choose("A6");
    await waitFor(() => expect(signals.has("run-1-A6")).toBe(true));
    expect(signals.get("run-1-A6")?.aborted).toBe(false);
    choose("A7");
    await waitFor(() => expect(signals.has("run-1-A7")).toBe(true));
    expect(signals.get("run-1-A6")?.aborted).toBe(true);
    // The first answer arrives late and changes nothing.
    await act(async () => finish.get("run-1-A6")!());
    expect(screen.queryByText(/^sheet /)).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toBeInTheDocument();
    await released("run-1-A6");

    view.rerender(page("run-2"));
    await waitFor(() => expect(signals.has("run-2-A7")).toBe(true));
    expect(signals.get("run-1-A7")?.aborted).toBe(true);
    await act(async () => finish.get("run-1-A7")!());
    expect(screen.queryByText(/^sheet /)).not.toBeInTheDocument();
    await act(async () => finish.get("run-2-A7")!());
    expect(await screen.findByText("sheet Title A7")).toBeInTheDocument();

    choose("");
    expect(screen.queryByText("sheet Title A7")).not.toBeInTheDocument();
    await released("run-2-A7");

    choose("A6");
    await waitFor(() => expect(signals.has("run-2-A6")).toBe(true));
    view.unmount();
    expect(signals.get("run-2-A6")?.aborted).toBe(true);
    await released("run-2-A6");
  });
});
