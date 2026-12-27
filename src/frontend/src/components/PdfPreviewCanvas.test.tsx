import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { getDocument } from "pdfjs-dist";

import * as api from "../services/scaffoldApi";
import type { DocumentViewModel } from "./documentsCatalog";
import PdfCompare from "./PdfCompare";
import PdfPreviewCanvas from "./PdfPreviewCanvas";

vi.mock("pdfjs-dist", () => ({
  GlobalWorkerOptions: {},
  getDocument: vi.fn(),
}));

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it("toggles the rendered PDF layer and resets it for a flat file", async () => {
  const group = { name: "แนวกริด", visible: true };
  const config = Object.assign(new Map([["G", group]]), {
    setVisibility: vi.fn((_id: string, visible: boolean) => {
      group.visible = visible;
    }),
  });
  const paint = vi.fn(() => ({ promise: Promise.resolve(), cancel: vi.fn() }));
  const page = {
    getViewport: () => ({ width: 500, height: 300 }),
    getTextContent: async () => ({ items: [] }),
    render: paint,
  };
  const layers = vi
    .fn()
    .mockResolvedValueOnce(config)
    .mockResolvedValue(new Map());
  const task = {
    promise: Promise.resolve({
      numPages: 1,
      getPage: async () => page,
      getOptionalContentConfig: layers,
    }),
    destroy: vi.fn(),
  };
  vi.mocked(getDocument).mockReturnValue(
    task as unknown as ReturnType<typeof getDocument>,
  );
  const context = {
    drawImage: vi.fn(),
    getImageData: () => ({ data: [0, 0, 0, 255] }),
  };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(
    context as unknown as CanvasRenderingContext2D,
  );
  const file = () =>
    Object.assign(new Blob(), { arrayBuffer: async () => new ArrayBuffer(1) });
  const view = render(<PdfPreviewCanvas blob={file()} title="A6" />);
  const grid = await screen.findByRole("checkbox", { name: "แนวกริด" });
  await waitFor(() => expect(paint).toHaveBeenCalledTimes(1));
  fireEvent.click(grid);
  expect(config.setVisibility).toHaveBeenCalledWith("G", false);
  await waitFor(() => expect(paint).toHaveBeenCalledTimes(2));
  expect(paint).toHaveBeenLastCalledWith(
    expect.objectContaining({
      optionalContentConfigPromise: expect.any(Promise),
    }),
  );
  view.rerender(<PdfPreviewCanvas blob={file()} title="A2" />);
  await waitFor(() => expect(paint).toHaveBeenCalledTimes(3));
  expect(screen.queryByRole("checkbox")).toBeNull();
});

it("keeps the page and zoom when a second PDF finishes, and resets for another file", async () => {
  // Each file has as many pages as bytes, so the page count names the file.
  const file = (pages: number) =>
    Object.assign(new Blob(), {
      arrayBuffer: async () => new ArrayBuffer(pages),
    });
  const page = {
    getViewport: () => ({ width: 500, height: 300 }),
    getTextContent: async () => ({ items: [] }),
    render: () => ({ promise: Promise.resolve(), cancel: () => {} }),
  };
  const open = vi.mocked(getDocument).mockReset();
  open.mockImplementation((source) => {
    const { data } = source as { data: Uint8Array };
    return {
      promise: Promise.resolve({
        numPages: data.length,
        getPage: async () => page,
        getOptionalContentConfig: async () => new Map(),
      }),
      destroy: () => {},
    } as unknown as ReturnType<typeof getDocument>;
  });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    drawImage: () => {},
    getImageData: () => ({ data: [0, 0, 0, 255] }),
  } as unknown as CanvasRenderingContext2D);
  vi.spyOn(api, "downloadExportFile").mockImplementation(async (id) => ({
    blob: file(id === "A6-old" ? 3 : 5),
    contentType: "application/pdf",
    filename: `${id}.pdf`,
  }));

  const row = (code: string, id: string) =>
    ({
      code,
      title: code,
      format: "PDF",
      status: "live",
      export: { id },
      sourceContext: { project_id: "p", design_run_id: "run-1" },
    }) as DocumentViewModel;
  const current = row("A2", "A2");
  const client = new QueryClient();
  const reading = (blob: Blob, ...others: DocumentViewModel[]) => (
    <QueryClientProvider client={client}>
      <PdfCompare current={current} documents={[current, ...others]}>
        <PdfPreviewCanvas blob={blob} title="A2" />
      </PdfCompare>
    </QueryClientProvider>
  );
  const choice = () => screen.queryByRole("combobox", { name: /เทียบกับ/ });
  const button = (sheet: HTMLElement, name: string) =>
    within(sheet).getByRole("button", { name });
  const press = (sheet: HTMLElement, name: string) =>
    fireEvent.click(button(sheet, name));
  const shows = (sheet: HTMLElement, pages: string, zoom: string) => {
    expect(within(sheet).getByText(pages)).toBeInTheDocument();
    expect(within(sheet).getByText(zoom)).toBeInTheDocument();
  };

  // The only finished PDF is open on page 2, at 150%.
  const first = file(4);
  const view = render(reading(first));
  expect(choice()).toBeNull();
  await screen.findByText("Page 1 / 4");
  const canvas = screen.getByTestId("pdf-preview-canvas");
  const reader = canvas.closest<HTMLElement>(".pdf-preview-shell")!;
  press(reader, "Next PDF page");
  press(reader, "ขยายแบบ");
  shows(reader, "Page 2 / 4", "150%");
  const zoomIn = button(reader, "ขยายแบบ");
  zoomIn.focus();

  // Another PDF finishes, goes away while it is made again, and comes back.
  const second = row("A6", "A6-old");
  for (const others of [[second], [], [second]]) {
    view.rerender(reading(first, ...others));
    expect(Boolean(choice())).toBe(others.length > 0);
    expect(screen.getByTestId("pdf-preview-canvas")).toBe(canvas);
    shows(reader, "Page 2 / 4", "150%");
    expect(zoomIn).toHaveFocus();
  }
  expect(open).toHaveBeenCalledOnce();

  // The second sheet has its own page and zoom.
  fireEvent.change(choice()!, { target: { value: "A6" } });
  await screen.findByText("Page 1 / 3");
  const beside = screen.getByRole("region", { name: "เทียบกับ A6" });
  press(beside, "Next PDF page");
  press(beside, "ขยายแบบ");
  press(beside, "ขยายแบบ");
  shows(beside, "Page 2 / 3", "200%");
  shows(reader, "Page 2 / 4", "150%");

  // Another file in the reader starts at its first page and fits the screen.
  const replaced = file(6);
  view.rerender(reading(replaced, second));
  await screen.findByText("Page 1 / 6");
  shows(reader, "Page 1 / 6", "พอดีจอ");
  shows(beside, "Page 2 / 3", "200%");

  // So does a newer file of the second sheet, and the reader stays where it is.
  press(reader, "Next PDF page");
  view.rerender(reading(replaced, row("A6", "A6-new")));
  await screen.findByText("Page 1 / 5");
  shows(beside, "Page 1 / 5", "พอดีจอ");
  shows(reader, "Page 2 / 6", "พอดีจอ");
  expect(open).toHaveBeenCalledTimes(4);
});
