import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";

import * as history from "../../services/runHistory";
import { runExportsKey, scheduleKey } from "../../services/projectQueryKeys";
import * as api from "../../services/scaffoldApi";
import LayoutDraftLinks from "./LayoutDraftLinks";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const draft = (
  version: number,
  change: Partial<api.LayoutDraftSummary> = {},
): api.LayoutDraftSummary => ({
  spec_id: `spec-${version}`,
  version,
  source_spec_id: "spec-1",
  design_run_id: `run-${version}`,
  run_status: "completed",
  status: "held",
  gate_status: "GATE_FAILED",
  created_at: "2026-12-25T00:00:00Z",
  ...change,
});

const reasons = (spec_id: string, gap: string): api.LayoutPromotion => ({
  design_run_id: spec_id.replace("spec", "run"),
  gate_status: "GATE_INCOMPLETE",
  gates: [{ code: "DRAWINGS", problems: [gap], status: "OPEN" }],
  source_spec_id: "spec-1",
  spec_id,
  status: "held",
});

/** The history knows every run in `known` and refuses any other. */
const knowRuns = (known: Record<string, Partial<history.Revision>>) =>
  vi
    .spyOn(history, "fetchRevisionPage")
    .mockImplementation(async (project_id, _signal, options) => {
      const id = "run" in options ? options.run : "";
      const run = known[`${project_id}/${id}`];
      if (!run) throw new Error("Unknown run");
      return {
        project_id,
        runs: [
          {
            id,
            project_id,
            spec_id: "spec-1",
            version: 1,
            status: "completed",
            created_at: "2026-12-25T00:00:00Z",
            draft_status: null,
            is_current: false,
            ...run,
          },
        ],
        has_more: false,
      };
    });

function show(
  openRunId?: string,
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } }),
) {
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <LayoutDraftLinks
          projectId="p"
          page="documents"
          openRunId={openRunId}
        />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

it("opens each draft by its own run and says which one is open", async () => {
  vi.spyOn(api, "fetchLayoutDrafts").mockResolvedValue([
    draft(4),
    draft(3, { status: "superseded" }),
    draft(2, { design_run_id: null, run_status: null, status: "calculating" }),
  ]);
  vi.spyOn(api, "fetchLayoutPromotion").mockResolvedValue(null);
  show("run-4");
  const plan = await screen.findByRole("link", { name: "เปิดผังร่างรุ่น 4" });
  expect(plan).toHaveAttribute("href", "/projects/p/canvas?run_id=run-4");
  expect(
    screen.getByRole("link", { name: "เปิดเอกสารร่างรุ่น 3" }),
  ).toHaveAttribute("href", "/projects/p/documents?run_id=run-3");
  expect(screen.queryByRole("link", { name: /ร่างรุ่น 2/ })).toBeNull();
  expect(screen.getByRole("note")).toHaveTextContent("ร่างรุ่น 4");
  expect(screen.getByRole("link", { name: "กลับไปแบบหลัก" })).toHaveAttribute(
    "href",
    "/projects/p/documents",
  );
});

it("stays hidden without drafts and does not call the active design a draft", async () => {
  const read = vi.spyOn(api, "fetchLayoutDrafts").mockResolvedValue([]);
  const asked = knowRuns({ "p/run-1": {} });
  show("run-1");
  await waitFor(() => expect(asked).toHaveBeenCalledTimes(1));
  await waitFor(() =>
    expect(screen.queryByTestId("layout-draft-links")).toBeNull(),
  );
  cleanup();
  // The main address names no run, so there is nothing to look up.
  show();
  await waitFor(() => expect(read).toHaveBeenCalledTimes(2));
  expect(screen.queryByTestId("layout-draft-links")).toBeNull();
  expect(asked).toHaveBeenCalledTimes(1);
  cleanup();
  read.mockResolvedValue([draft(2)]);
  show("run-1");
  expect(await screen.findByTestId("layout-draft-links")).toBeInTheDocument();
  await waitFor(() => expect(screen.queryByRole("status")).toBeNull());
  expect(screen.queryByRole("note")).toBeNull();
  expect(screen.queryByRole("alert")).toBeNull();
});

it("gives the reasons of the held draft open in documents and of no other", async () => {
  // Both projects have a draft of version 4, but only its own project may explain it.
  vi.spyOn(api, "fetchLayoutDrafts").mockImplementation(async (project) => {
    if (project === "p")
      return [draft(4), draft(3, { status: "superseded" }), draft(2)];
    return [draft(4, { spec_id: "spec-q", design_run_id: "run-q" })];
  });
  knowRuns({});
  const read = vi
    .spyOn(api, "fetchLayoutPromotion")
    .mockImplementation(async (_project, specId) => {
      if (specId === "spec-2") return null;
      return reasons(specId, `Gap of ${specId}`);
    });
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 20_000 } },
  });
  const page = (
    projectId: string,
    openRunId?: string,
    name: "canvas" | "documents" = "documents",
  ) => (
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <LayoutDraftLinks
          projectId={projectId}
          page={name}
          openRunId={openRunId}
        />
      </MemoryRouter>
    </QueryClientProvider>
  );
  const asked = () => read.mock.calls.map((call) => call.slice(0, 2));
  const silent = () => {
    expect(screen.queryByTestId("layout-gate-notice")).toBeNull();
    expect(screen.queryByText(/^Gap of /)).toBeNull();
  };

  // The canvas page has its own notice, so the links must not repeat it.
  const { rerender } = render(page("p", "run-4", "canvas"));
  expect(await screen.findByRole("note")).toHaveTextContent("ร่างรุ่น 4");
  silent();
  expect(asked()).toEqual([]);

  rerender(page("p", "run-4"));
  expect(await screen.findByText("Gap of spec-4")).toBeInTheDocument();
  expect(screen.getAllByTestId("layout-gate-notice")).toHaveLength(1);
  expect(asked()).toEqual([["p", "spec-4"]]);

  // Back to the active design, then a draft that another revision overtook.
  rerender(page("p"));
  silent();
  expect(screen.getByTestId("layout-draft-links")).toBeInTheDocument();
  rerender(page("p", "run-3"));
  expect(screen.getByRole("note")).toHaveTextContent("ร่างรุ่น 3");
  silent();
  expect(asked()).toHaveLength(1);

  // A held draft without a stored result keeps its own line and claims no reason.
  rerender(page("p", "run-2"));
  await waitFor(() => expect(asked()).toHaveLength(2));
  expect(screen.getByRole("note")).toHaveTextContent("ร่างรุ่น 2");
  silent();

  // A run of project p is not a draft of project q.
  rerender(page("p", "run-4"));
  expect(screen.getByText("Gap of spec-4")).toBeInTheDocument();
  rerender(page("q", "run-4"));
  silent();
  expect(await screen.findByTestId("layout-draft-links")).toBeInTheDocument();
  silent();
  rerender(page("q", "run-q"));
  expect(await screen.findByText("Gap of spec-q")).toBeInTheDocument();
  expect(screen.queryByText("Gap of spec-4")).toBeNull();
  expect(asked()).toEqual([
    ["p", "spec-4"],
    ["p", "spec-2"],
    ["q", "spec-q"],
  ]);
});

it("keeps an earlier run of a recalculated draft marked as a draft", async () => {
  vi.spyOn(api, "fetchLayoutDrafts").mockImplementation(async (project) =>
    project === "p" ? [draft(4)] : [draft(4, { spec_id: "spec-q" })],
  );
  vi.spyOn(api, "fetchLayoutPromotion").mockImplementation(
    async (_project, specId) => reasons(specId, "Gap of run-4"),
  );
  const asked = knowRuns({
    "p/run-old": { spec_id: "spec-4", version: 4, draft_status: "held" },
    "p/run-main": { is_current: true },
  });
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 20_000 } },
  });
  const page = (projectId: string, openRunId: string, canvasSpec?: string) => (
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <LayoutDraftLinks
          projectId={projectId}
          page={canvasSpec ? "canvas" : "documents"}
          openRunId={openRunId}
          openSpecId={canvasSpec}
        />
      </MemoryRouter>
    </QueryClientProvider>
  );

  // The canvas knows the revision and has its own notice, so nothing is asked or repeated.
  const { rerender } = render(page("p", "run-old", "spec-4"));
  expect(await screen.findByRole("note")).toHaveTextContent(
    "ผลคำนวณอีกชุดของร่างรุ่น 4 ซึ่งยังไม่ใช่แบบหลัก",
  );
  expect(screen.queryByTestId("layout-gate-notice")).toBeNull();
  expect(asked).not.toHaveBeenCalled();

  rerender(page("p", "run-old"));
  expect(await screen.findByTestId("layout-gate-notice")).toHaveTextContent(
    "ยังไม่มีผลตรวจของผลคำนวณที่เปิดอยู่",
  );
  expect(screen.getByRole("note")).toHaveTextContent("ยังไม่ใช่แบบหลัก");
  expect(screen.queryByText("Gap of run-4")).toBeNull();

  // The checked run keeps its own reasons, and the earlier run still gets none.
  rerender(page("p", "run-4"));
  expect(await screen.findByText("Gap of run-4")).toBeInTheDocument();
  expect(screen.getAllByTestId("layout-gate-notice")).toHaveLength(1);
  rerender(page("p", "run-old"));
  expect(screen.queryByText("Gap of run-4")).toBeNull();
  expect(screen.getByRole("note")).toHaveTextContent("ผลคำนวณอีกชุด");

  // The active design is no draft, and a run of project p says nothing about project q.
  rerender(page("p", "run-main"));
  await waitFor(() => expect(screen.queryByRole("status")).toBeNull());
  expect(screen.queryByRole("note")).toBeNull();
  expect(screen.queryByTestId("layout-gate-notice")).toBeNull();
  rerender(page("q", "run-old"));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "ตรวจไม่ได้ว่าผลคำนวณที่เปิดอยู่เป็นร่างหรือไม่",
  );
  expect(screen.queryByRole("note")).toBeNull();
});

it.each([
  { spec: "spec-2", current: true, refresh: true },
  { spec: "spec-2", current: false, refresh: false },
  { spec: "spec-3", current: true, refresh: false },
])("checks promotion $spec $current", async ({ spec, current, refresh }) => {
  vi.useFakeTimers();
  const pass = (ms: number) =>
    act(async () => {
      await vi.advanceTimersByTimeAsync(ms);
    });
  const list = vi
    .spyOn(api, "fetchLayoutDrafts")
    .mockResolvedValue([draft(2, { status: "checking", gate_status: null })]);
  const asked = knowRuns({
    "p/run-2": {
      spec_id: spec,
      draft_status: "promoted",
      is_current: current,
    },
  });
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  const invalidate = vi.spyOn(client, "invalidateQueries");
  show("run-2", client);
  await pass(100);
  expect(screen.getByText(/กำลังทำเอกสารและตรวจ/)).toBeInTheDocument();
  expect(invalidate).not.toHaveBeenCalled();
  list.mockResolvedValue([]);
  await pass(15_000);
  await pass(60_000);
  expect(list).toHaveBeenCalledTimes(2);
  expect(asked).toHaveBeenCalledTimes(1);
  expect(invalidate.mock.calls).toEqual(
    refresh
      ? [
          [{ queryKey: scheduleKey("p"), exact: true }],
          [{ queryKey: runExportsKey("run-2"), exact: true }],
        ]
      : [],
  );
});

it("shows the reasons once the check ends and then stops asking", async () => {
  vi.useFakeTimers();
  const pass = (ms: number) =>
    act(async () => {
      await vi.advanceTimersByTimeAsync(ms);
    });
  const list = vi
    .spyOn(api, "fetchLayoutDrafts")
    .mockResolvedValue([draft(4, { status: "checking", gate_status: null })]);
  const read = vi
    .spyOn(api, "fetchLayoutPromotion")
    .mockResolvedValue(reasons("spec-4", "Gap of run-4"));
  show("run-4");
  await pass(100);
  expect(screen.getByText(/กำลังทำเอกสารและตรวจ/)).toBeInTheDocument();
  expect(read).not.toHaveBeenCalled();

  list.mockResolvedValue([draft(4)]);
  await pass(15_000);
  await pass(100);
  expect(screen.getByText("Gap of run-4")).toBeInTheDocument();
  await pass(60_000);
  expect(list).toHaveBeenCalledTimes(2);
  expect(read).toHaveBeenCalledTimes(1);
});

it.each([
  ["an empty list", []],
  ["a full list", Array.from({ length: 20 }, (_, index) => draft(index + 30))],
])("recognises a draft that is missing from %s", async (_name, listed) => {
  vi.spyOn(api, "fetchLayoutDrafts").mockResolvedValue(listed);
  const asked = knowRuns({
    "p/run-5": { spec_id: "spec-5", version: 5, draft_status: "held" },
    "p/run-5b": { spec_id: "spec-5", version: 5, draft_status: "held" },
    "p/run-6": { spec_id: "spec-6", version: 6, draft_status: "superseded" },
    "p/run-7": { spec_id: "spec-7", version: 7, draft_status: "promoted" },
    "p/run-8": { spec_id: "spec-8", version: 8 },
  });
  const read = vi
    .spyOn(api, "fetchLayoutPromotion")
    .mockImplementation(async (_project, specId) =>
      reasons(specId, `Gap of ${specId}`),
    );
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 20_000 } },
  });
  const page = (openRunId: string) => (
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <LayoutDraftLinks
          projectId="p"
          page="documents"
          openRunId={openRunId}
        />
      </MemoryRouter>
    </QueryClientProvider>
  );
  const { rerender } = render(page("run-5"));
  expect(await screen.findByText("Gap of spec-5")).toBeInTheDocument();
  expect(screen.getByRole("note")).toHaveTextContent(
    "กำลังดูร่างรุ่น 5 ซึ่งยังไม่ใช่แบบหลัก",
  );
  expect(screen.getAllByTestId("layout-gate-notice")).toHaveLength(1);

  // Another run of the same old draft gets the label but not the reasons.
  rerender(page("run-5b"));
  expect(await screen.findByTestId("layout-gate-notice")).toHaveTextContent(
    "ยังไม่มีผลตรวจของผลคำนวณที่เปิดอยู่",
  );
  expect(screen.getByRole("note")).toHaveTextContent("ยังไม่ใช่แบบหลัก");
  expect(screen.queryByText("Gap of spec-5")).toBeNull();

  const checks = read.mock.calls.length;
  rerender(page("run-6"));
  expect(await screen.findByRole("note")).toHaveTextContent("ร่างรุ่น 6");
  expect(screen.queryByTestId("layout-gate-notice")).toBeNull();
  // A promoted revision and one that never was a draft get no draft label.
  for (const run of ["run-7", "run-8"]) {
    rerender(page(run));
    await waitFor(() => expect(screen.queryByRole("status")).toBeNull());
    expect(screen.queryByRole("note")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  }
  expect(read).toHaveBeenCalledTimes(checks);

  // An unknown run is never passed off as the active design.
  rerender(page("run-9"));
  expect(await screen.findByRole("alert")).toHaveTextContent("ตรวจไม่ได้");
  // A run opened again is answered from the cache.
  rerender(page("run-5"));
  expect(screen.getByText("Gap of spec-5")).toBeInTheDocument();
  expect(asked).toHaveBeenCalledTimes(6);
});

it("follows an unlisted check to its end with one request at a time", async () => {
  vi.useFakeTimers();
  const pass = (ms: number) =>
    act(async () => {
      await vi.advanceTimersByTimeAsync(ms);
    });
  const list = vi.spyOn(api, "fetchLayoutDrafts").mockResolvedValue([]);
  const asked = knowRuns({
    "p/run-5": { spec_id: "spec-5", version: 5, draft_status: "checking" },
  });
  const ended = reasons("spec-5", "Gap of run-5");
  const read = vi.spyOn(api, "fetchLayoutPromotion").mockResolvedValue({
    ...ended,
    gate_status: null,
    gates: [],
    status: "checking",
  });
  show("run-5");
  await pass(100);
  await pass(100);
  expect(screen.getByTestId("layout-gate-notice")).toHaveTextContent(
    "รุ่นนี้ยังเป็นร่าง",
  );
  // The history was read once, so this line must stay true when the check ends.
  expect(screen.getByRole("note")).toHaveTextContent("รุ่น 5 จากประวัติ");
  expect(screen.getByRole("note")).not.toHaveTextContent("ยังไม่ใช่แบบหลัก");

  read.mockResolvedValue(ended);
  await pass(15_000);
  expect(screen.getByText("Gap of run-5")).toBeInTheDocument();
  await pass(60_000);
  expect(read).toHaveBeenCalledTimes(2);
  expect(asked).toHaveBeenCalledTimes(1);
  expect(list).toHaveBeenCalledTimes(1);
});
