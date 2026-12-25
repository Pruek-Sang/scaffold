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
