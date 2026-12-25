import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { getDocument } from "pdfjs-dist";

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
