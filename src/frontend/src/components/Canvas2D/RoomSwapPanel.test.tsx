import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import * as api from "../../services/scaffoldApi";
import RoomSwapPanel from "./RoomSwapPanel";
import type { RoomLayoutDTO } from "./types";

const room = (room_code: string | undefined, name: string): RoomLayoutDTO => ({
  area_m2: 10,
  design_run_id: "run-1",
  dimension_source: "persisted_boundary",
  geometry_lineage_status: "run_scoped",
  length: 2.5,
  name,
  room_code,
  room_id: name,
  room_type: "bedroom",
  source_spec_id: "spec-1",
  source_status: "preliminary",
  width: 4,
  x: 0,
  y: 0,
});
const rooms = [room("LIV-01", "Living"), room("DIN-01", "Dining")];
const draft = {
  draft_id: "draft-1",
  infeasibility_reasons: [],
  source_fingerprint: "f".repeat(64),
  status: "FEASIBLE" as const,
  warnings: ["Review light"],
};

function saved(
  status: api.LayoutPromotion["status"],
  gates: api.LayoutPromotion["gates"] = [],
): api.LayoutCommitResponse {
  return {
    design_run_id: "run-2",
    promotion: {
      design_run_id: "run-2",
      gate_status: status === "held" ? "GATE_FAILED" : null,
      gates,
      source_spec_id: "spec-1",
      spec_id: "spec-2",
      status,
    },
    run_status: "completed",
    source_spec_id: "spec-1",
    spec_id: "spec-2",
    version: 2,
  };
}

function show(list = rooms, current = true) {
  const onCommitted = vi.fn();
  const client = new QueryClient();
  const panel = (isCurrent: boolean) => (
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <RoomSwapPanel
          projectId="p"
          runId="run-1"
          rooms={list}
          current={isCurrent}
          onCommitted={onCommitted}
        />
      </MemoryRouter>
    </QueryClientProvider>
  );
  const view = render(panel(current));
  return Object.assign(onCommitted, {
    turnCurrent: (isCurrent: boolean) => view.rerender(panel(isCurrent)),
  });
}

function pickAndPreview() {
  fireEvent.change(screen.getByLabelText("ห้องแรก"), {
    target: { value: "LIV-01" },
  });
  fireEvent.change(screen.getByLabelText("ห้องที่สอง"), {
    target: { value: "DIN-01" },
  });
  fireEvent.click(screen.getByRole("button", { name: "ดูตัวอย่าง" }));
}

describe("RoomSwapPanel", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("commits the reviewed preview and opens the new run", async () => {
    const preview = vi
      .spyOn(api, "previewBoundedLayout")
      .mockResolvedValue(draft);
    const commit = vi
      .spyOn(api, "commitBoundedLayout")
      .mockResolvedValue(saved("checking"));
    vi.spyOn(api, "fetchLayoutPromotion").mockResolvedValue(
      saved("promoted").promotion,
    );
    const onCommitted = show();
    pickAndPreview();
    expect(await screen.findByText("Review light")).toBeInTheDocument();
    const request = { source_run_id: "run-1", swap: ["LIV-01", "DIN-01"] };
    expect(preview).toHaveBeenCalledWith("p", "spec-1", request);
    expect(commit).not.toHaveBeenCalled();
    fireEvent.click(
      screen.getByRole("button", { name: "บันทึกและคำนวณทั้งหลัง" }),
    );
    await waitFor(() => expect(onCommitted).toHaveBeenCalledWith("run-2"));
    expect(commit).toHaveBeenCalledWith("p", "spec-1", {
      ...request,
      draft_id: draft.draft_id,
      source_fingerprint: draft.source_fingerprint,
    });
  });

  it("keeps the old run while the draft is still being checked", async () => {
    vi.spyOn(api, "previewBoundedLayout").mockResolvedValue(draft);
    vi.spyOn(api, "commitBoundedLayout").mockResolvedValue(saved("checking"));
    vi.spyOn(api, "fetchLayoutPromotion").mockResolvedValue(
      saved("checking").promotion,
    );
    const onCommitted = show();
    pickAndPreview();
    fireEvent.click(
      await screen.findByRole("button", { name: "บันทึกและคำนวณทั้งหลัง" }),
    );
    expect(await screen.findByText(/แบบหลักยังเป็นรุ่นเดิม/)).toBeVisible();
    expect(onCommitted).not.toHaveBeenCalled();
  });

  it("names the failed check and lets the reader retry the same draft", async () => {
    vi.spyOn(api, "previewBoundedLayout").mockResolvedValue(draft);
    const held = saved("held", [
      { code: "DOCUMENTS", problems: ["A3 was not issued"], status: "FAIL" },
      { code: "DRAWINGS", problems: ["Review pending"], status: "OPEN" },
      { code: "VIEWER", problems: [], status: "NOT_REGISTERED" },
    ]);
    const commit = vi.spyOn(api, "commitBoundedLayout").mockResolvedValue(held);
    vi.spyOn(api, "fetchLayoutPromotion").mockResolvedValue(held.promotion);
    const onCommitted = show();
    pickAndPreview();
    fireEvent.click(
      await screen.findByRole("button", { name: "บันทึกและคำนวณทั้งหลัง" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "เอกสารครบทุกฉบับ",
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "รอข้อมูลด้านแบบและโมเดลอาคาร",
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "ยังไม่มีผลตรวจด้านภาพ 3 มิติ",
    );
    expect(onCommitted).not.toHaveBeenCalled();
    fireEvent.click(
      screen.getByRole("button", { name: "คำนวณร่างนี้อีกครั้ง" }),
    );
    await waitFor(() => expect(commit).toHaveBeenCalledTimes(2));
    expect(commit.mock.calls[1]).toEqual(commit.mock.calls[0]);
  });

  it("shows the reason and offers no save when the pair is rejected", async () => {
    vi.spyOn(api, "previewBoundedLayout").mockResolvedValue({
      ...draft,
      infeasibility_reasons: ["Room too small"],
      status: "INFEASIBLE",
    });
    show();
    pickAndPreview();
    expect(await screen.findByText("Room too small")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "บันทึกและคำนวณทั้งหลัง" }),
    ).not.toBeInTheDocument();
  });

  it("keeps the current plan open when the account may not save", async () => {
    vi.spyOn(api, "previewBoundedLayout").mockResolvedValue(draft);
    vi.spyOn(api, "commitBoundedLayout").mockRejectedValue(
      new api.ApiError("Forbidden", 403),
    );
    const onCommitted = show();
    pickAndPreview();
    fireEvent.click(
      await screen.findByRole("button", { name: "บันทึกและคำนวณทั้งหลัง" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "บันทึกผังไม่ได้",
    );
    expect(onCommitted).not.toHaveBeenCalled();
  });

  it("explains a server refusal in Thai without the raw message", async () => {
    vi.spyOn(api, "previewBoundedLayout").mockResolvedValue(draft);
    vi.spyOn(api, "commitBoundedLayout").mockRejectedValue(
      new api.ApiError("NEEDS_ENGINEER_INPUT: wall", 422),
    );
    show();
    pickAndPreview();
    fireEvent.click(
      await screen.findByRole("button", { name: "บันทึกและคำนวณทั้งหลัง" }),
    );
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("แบบหลักยังเป็นรุ่นเดิม");
    expect(alert).not.toHaveTextContent("NEEDS_ENGINEER_INPUT");
  });

  it("says when a plan was drafted without the swap frame", async () => {
    vi.spyOn(api, "previewBoundedLayout").mockRejectedValue(
      new api.ApiError("Other frame", 409, "LAYOUT_FRAME_MISMATCH"),
    );
    show();
    pickAndPreview();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "กรุณาส่ง Brief และคำนวณใหม่ก่อน",
    );
  });

  it("only reads an earlier version and links to the current design", () => {
    show(rooms, false);
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent("ดูได้อย่างเดียว");
    expect(screen.getByRole("link")).toHaveAttribute(
      "href",
      "/projects/p/canvas",
    );
  });

  it("keeps following a saved swap after its source became an earlier version", async () => {
    vi.spyOn(api, "previewBoundedLayout").mockResolvedValue(draft);
    vi.spyOn(api, "commitBoundedLayout").mockResolvedValue(saved("checking"));
    vi.spyOn(api, "fetchLayoutPromotion").mockResolvedValue(
      saved("checking").promotion,
    );
    const shown = show();
    pickAndPreview();
    fireEvent.click(await screen.findByText("บันทึกและคำนวณทั้งหลัง"));
    expect(await screen.findByText(/กำลังทำเอกสาร/)).toBeInTheDocument();
    shown.turnCurrent(false);
    expect(screen.getByText(/กำลังทำเอกสาร/)).toBeInTheDocument();
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
  });

  it("stays hidden for a plan without layout codes", () => {
    show([room(undefined, "A"), room(undefined, "B")]);
    expect(screen.queryByTestId("room-swap-panel")).not.toBeInTheDocument();
  });
});
