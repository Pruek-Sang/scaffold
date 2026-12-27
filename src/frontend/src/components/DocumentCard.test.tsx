import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { runExportsKey } from "../services/projectQueryKeys";
import * as history from "../services/runHistory";
import * as api from "../services/scaffoldApi";
import { DocumentsPage } from "./DocumentsPage";

const file = (id: string): api.ExportRead => ({
  document_code: "BIM-MODEL",
  document_name: "BIM Model (IFC4)",
  exported_at: "2026-05-18T00:00:00Z",
  file_format: "ifc",
  file_size_bytes: 128,
  id,
});

/** The buttons of one document on the real page. */
const card = () =>
  within(
    screen
      .getByText("BIM-MODEL", { selector: ".document-code" })
      .closest<HTMLElement>("article")!,
  );
const preview = () => card().findByRole("button", { name: "Preview" });

/** Lets a request that should not exist leave before the test looks for it. */
const settle = () =>
  act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });

describe("DocumentCard focus around a preview", () => {
  let client: QueryClient;
  let current: string;
  let filesOfV1: api.ExportRead[];
  let answerV2: (files: api.ExportRead[]) => void;

  beforeEach(() => {
    current = "run-v1";
    filesOfV1 = [file("file-v1")];
    const waiting = new Promise<api.ExportRead[]>((resolve) => {
      answerV2 = resolve;
    });
    vi.spyOn(history, "fetchRevisionPage").mockResolvedValue({
      project_id: "p",
      runs: [],
      has_more: false,
    });
    vi.spyOn(api, "fetchProjectSchedule").mockImplementation(async () => ({
      design_run_id: current,
      project_id: "p",
      project_name: "House Test",
      rows: [],
    }));
    vi.spyOn(api, "fetchDesignRunExports").mockImplementation(async (run) =>
      run === "run-v1" ? filesOfV1 : waiting,
    );
    vi.spyOn(api, "downloadExportFile").mockImplementation(async (id) => ({
      // jsdom may not read a blob as text.
      blob: Object.assign(new Blob([id]), {
        slice: () => ({ text: async () => id }) as Blob,
      }),
      contentType: "application/zip",
      filename: `${id}.zip`,
    }));
    vi.spyOn(api, "generateDesignRunExport").mockImplementation(async () =>
      file("made"),
    );
    Object.defineProperty(URL, "createObjectURL", {
      configurable: true,
      value: () => "blob:preview",
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      configurable: true,
      value: () => {},
    });
    client = new QueryClient({
      defaultOptions: { queries: { retry: false, staleTime: 20_000 } },
    });
    // The address names no run, so the page follows the main design.
    render(
      <QueryClientProvider client={client}>
        <DocumentsPage projectId="p" />
      </QueryClientProvider>,
    );
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  async function openWithKeyboard() {
    const user = userEvent.setup();
    const opener = await preview();
    opener.focus();
    await user.keyboard("{Enter}");
    await screen.findByRole("button", { name: /^Download file-v1/ });
    expect(screen.getByRole("button", { name: "Close" })).toHaveFocus();
    return { user, opener };
  }

  it.each([
    ["Enter", "{Enter}"],
    ["Space", " "],
  ])(
    "makes no file for the new run when %s is pressed as the preview goes away",
    async (_name, key) => {
      const { user, opener } = await openWithKeyboard();
      // Another tab changed the main design. The user then comes back here.
      current = "run-v2";
      act(() => {
        window.dispatchEvent(new Event("visibilitychange"));
      });
      await waitFor(() =>
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
      );
      // The files of the new run are not known yet, so the card offers to make one.
      const generate = card().getByRole("button", { name: "Generate" });
      expect(generate).toBeEnabled();
      expect(opener).not.toBeInTheDocument();
      expect(generate).not.toHaveFocus();
      expect(document.body).toHaveFocus();

      // The press was meant for Close.
      const reads = vi.mocked(api.fetchProjectSchedule).mock.calls.length;
      await user.keyboard(key);
      await settle();
      expect(api.generateDesignRunExport).not.toHaveBeenCalled();
      // Generate would first have read the main design again.
      expect(api.fetchProjectSchedule).toHaveBeenCalledTimes(reads);

      // The file of the new run arrives later, and it does not open by itself.
      answerV2([file("file-v2")]);
      expect(await preview()).not.toHaveFocus();
      await user.keyboard(key);
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

      // A press on the button itself still works, for the new run.
      (await preview()).focus();
      await user.keyboard(key);
      expect(
        await screen.findByRole("button", { name: /^Download file-v2/ }),
      ).toBeInTheDocument();
    },
  );

  it("still makes a file when Generate itself is pressed after the change", async () => {
    const { user } = await openWithKeyboard();
    current = "run-v2";
    act(() => {
      window.dispatchEvent(new Event("visibilitychange"));
    });
    const generate = await card().findByRole("button", { name: "Generate" });
    generate.focus();
    await user.keyboard("{Enter}");
    await waitFor(() =>
      expect(api.generateDesignRunExport).toHaveBeenCalledOnce(),
    );
    expect(vi.mocked(api.generateDesignRunExport).mock.calls[0]).toEqual([
      "run-v2",
      "BIM-MODEL",
      expect.any(AbortSignal),
    ]);
  });

  it.each([
    ["Enter on Close", "{Enter}"],
    ["Space on Close", " "],
    ["Escape", "{Escape}"],
  ])(
    "returns to the same Preview button after %s, also when the list was read again",
    async (_name, key) => {
      const { user, opener } = await openWithKeyboard();
      // The same run answers again, with a newer file for this document.
      filesOfV1 = [file("file-v1b")];
      await act(async () => {
        await client.invalidateQueries({ queryKey: runExportsKey("run-v1") });
      });
      await settle();
      expect(api.fetchDesignRunExports).toHaveBeenCalledTimes(2);
      expect(screen.getByRole("dialog")).toBeInTheDocument();

      await user.keyboard(key);
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(opener).toHaveFocus();
      expect(await preview()).toBe(opener);
      expect(api.generateDesignRunExport).not.toHaveBeenCalled();
    },
  );
});
