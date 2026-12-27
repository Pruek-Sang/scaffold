import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";

import * as api from "../../services/scaffoldApi";
import LayoutDraftLinks from "./LayoutDraftLinks";

afterEach(() => {
  cleanup();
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
  design_run_id: "run",
  gate_status: "GATE_INCOMPLETE",
  gates: [{ code: "DRAWINGS", problems: [gap], status: "OPEN" }],
  source_spec_id: "spec-1",
  spec_id,
  status: "held",
});

function show(openRunId?: string) {
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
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
  show("run-1");
  await waitFor(() => expect(read).toHaveBeenCalledTimes(1));
  expect(screen.queryByTestId("layout-draft-links")).toBeNull();
  cleanup();
  read.mockResolvedValue([draft(2)]);
  show("run-1");
  expect(await screen.findByTestId("layout-draft-links")).toBeInTheDocument();
  expect(screen.queryByRole("note")).toBeNull();
});

it("gives the reasons of the held draft open in documents and of no other", async () => {
  // Both projects have a draft of version 4, but only its own project may explain it.
  vi.spyOn(api, "fetchLayoutDrafts").mockImplementation(async (project) => {
    if (project === "p")
      return [draft(4), draft(3, { status: "superseded" }), draft(2)];
    return [draft(4, { spec_id: "spec-q", design_run_id: "run-q" })];
  });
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
