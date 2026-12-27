import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import * as history from "../../services/runHistory";
import * as api from "../../services/scaffoldApi";
import LayoutGateNotice from "./LayoutGateNotice";

function show(promotion: api.LayoutPromotion | null, runId = "run-2") {
  const read = vi
    .spyOn(api, "fetchLayoutPromotion")
    .mockResolvedValue(promotion);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <LayoutGateNotice projectId="p" specId="spec-2" runId={runId} />
    </QueryClientProvider>,
  );
  return read;
}

const promoted: api.LayoutPromotion = {
  design_run_id: "run-2",
  gate_status: "GATE_INCOMPLETE",
  gates: [
    { code: "CALCULATION", problems: [], status: "PASS" },
    { code: "PRICE", problems: ["10 lines"], status: "OPEN" },
    { code: "VIEWER", problems: [], status: "NOT_REGISTERED" },
  ],
  source_spec_id: "spec-1",
  spec_id: "spec-2",
  status: "promoted",
};

const sheets = Array.from(
  { length: 7 },
  (_, index) => `Sheet VIEW-${index + 1} waits for source data`,
);
const held: api.LayoutPromotion = {
  ...promoted,
  gate_status: "GATE_FAILED",
  gates: [
    { code: "CALCULATION", problems: [], status: "PASS" },
    {
      code: "PLAN",
      problems: ["KeyError: 'architecture_geometry'"],
      status: "FAIL",
    },
    {
      code: "PRICE",
      problems: ["package cannot be verified: /srv/app/secret.zip"],
      status: "FAIL",
    },
    { code: "DRAWINGS", problems: sheets, status: "OPEN" },
  ],
  status: "held",
};

describe("LayoutGateNotice", () => {
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("names every check that waits for data or has no checker yet", async () => {
    show(promoted);
    const notice = await screen.findByTestId("layout-gate-notice");
    expect(notice).toHaveTextContent("GATE_INCOMPLETE");
    expect(notice).toHaveTextContent("PRELIMINARY / NOT FOR CONSTRUCTION");
    expect(notice).toHaveTextContent("ยังรอข้อมูล: ปริมาณและราคา");
    expect(notice).toHaveTextContent("รายการที่ยังขาด (1)");
    expect(notice).toHaveTextContent("10 lines");
    expect(notice).toHaveTextContent("ยังไม่มีผลตรวจอัตโนมัติ: ภาพ 3 มิติ");
    expect(notice).not.toHaveTextContent("การคำนวณทุกสาขา");
  });

  it("says that a draft is not the active design", async () => {
    show({ ...promoted, gate_status: "GATE_FAILED", status: "held" });
    expect(await screen.findByRole("alert")).toHaveTextContent("ยังเป็นร่าง");
  });

  it("lists what a held draft waits for without any internal error", async () => {
    show(held);
    const notice = await screen.findByRole("alert");
    expect(notice).toHaveTextContent("แบบหลักยังเป็นรุ่นเดิม");
    expect(notice).toHaveTextContent("PRELIMINARY / NOT FOR CONSTRUCTION");
    expect(notice).toHaveTextContent("ยังรอข้อมูล: แบบและโมเดลอาคาร");
    expect(notice).toHaveTextContent(
      "ตรวจไม่ผ่าน: ประตู ทางเดิน และเฟอร์นิเจอร์, ปริมาณและราคา",
    );
    const summary = screen.getByText("รายการที่ยังขาด (7)");
    expect(summary.closest("details")!.open).toBe(false);
    const items = screen.getAllByText(/^Sheet /);
    expect(items.map((item) => item.textContent)).toEqual(sheets);
    expect(notice).not.toHaveTextContent(/KeyError|architecture_geometry/);
    expect(notice).not.toHaveTextContent(/cannot be verified|secret/);
  });

  it("says when a held draft has no recorded reason", async () => {
    show({ ...held, gates: [] });
    const notice = await screen.findByRole("alert");
    expect(notice).toHaveTextContent("ยังไม่มีข้อมูลสาเหตุของร่างนี้");
    expect(notice).not.toHaveTextContent("รายการที่ยังขาด");
    cleanup();
    // A draft that is still being checked has no reason yet, and that is normal.
    show({ ...held, gate_status: null, gates: [], status: "checking" });
    const checking = await screen.findByRole("alert");
    expect(checking).toHaveTextContent("ยังเป็นร่าง");
    expect(checking).not.toHaveTextContent("สาเหตุ");
  });

  it("never keeps the list of the revision opened before", async () => {
    const other: api.LayoutPromotion = {
      ...held,
      design_run_id: "run-3",
      gates: [{ code: "PIPES", problems: ["DRAIN-02"], status: "OPEN" }],
      spec_id: "spec-3",
    };
    const read = vi
      .spyOn(api, "fetchLayoutPromotion")
      .mockImplementation(async (_project, specId) => {
        if (specId === "spec-2") return held;
        return specId === "spec-3" ? other : null;
      });
    // As in the app, an answer stays fresh, so a revision can reopen from the cache.
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false, staleTime: 20_000 } },
    });
    const page = (specId: string) => (
      <QueryClientProvider client={client}>
        <LayoutGateNotice
          projectId="p"
          specId={specId}
          runId={specId.replace("spec", "run")}
        />
      </QueryClientProvider>
    );
    const list = async (count: number) => {
      const summary = await screen.findByText(`รายการที่ยังขาด (${count})`);
      return summary.closest("details")!;
    };
    const { rerender } = render(page("spec-2"));
    await list(7);

    rerender(page("spec-3"));
    expect(screen.queryByText(/^Sheet /)).toBeNull();
    (await list(1)).open = true;
    expect(screen.getByText("DRAIN-02")).toBeInTheDocument();

    rerender(page("spec-2"));
    expect((await list(7)).open).toBe(false);
    expect(screen.queryByText("DRAIN-02")).toBeNull();

    rerender(page("spec-1"));
    await waitFor(() => expect(read).toHaveBeenCalledTimes(3));
    expect(screen.queryByTestId("layout-gate-notice")).toBeNull();
  });

  it("never explains one run with the result of another run", async () => {
    // No run is recorded until a calculation of the draft has finished.
    for (const design_run_id of ["run-2", null]) {
      show({ ...held, design_run_id }, "run-1");
      const notice = await screen.findByRole("alert");
      expect(notice).toHaveTextContent("รุ่นนี้ยังเป็นร่าง");
      expect(notice).toHaveTextContent("PRELIMINARY / NOT FOR CONSTRUCTION");
      expect(notice).toHaveTextContent("ยังไม่มีผลตรวจของผลคำนวณที่เปิดอยู่");
      expect(notice).not.toHaveTextContent(/ตรวจไม่ผ่าน|ยังรอข้อมูล|Sheet/);
      if (design_run_id) expect(notice).toHaveTextContent("ผลคำนวณอีกชุด");
      else expect(notice).not.toHaveTextContent("ผลคำนวณอีกชุด");
      cleanup();
    }
  });

  it("does not blame a run for a recalculation that failed after it", async () => {
    show({
      ...held,
      gates: [{ code: "CALCULATION", problems: ["500"], status: "FAIL" }],
    });
    const notice = await screen.findByRole("alert");
    expect(notice).toHaveTextContent("รุ่นนี้ยังเป็นร่าง");
    expect(notice).toHaveTextContent("ยังไม่มีผลตรวจของผลคำนวณที่เปิดอยู่");
    expect(notice).not.toHaveTextContent("การคำนวณทุกสาขา");
  });

  it.each([
    [false, "ผลคำนวณที่เปิดอยู่ไม่ใช่แบบหลัก"],
    [true, "ผลคำนวณที่เปิดอยู่เป็นแบบหลัก แต่ยังไม่ผ่านการตรวจ"],
    [null, "ตรวจไม่ได้ว่าผลคำนวณที่เปิดอยู่เป็นแบบหลักหรือไม่"],
  ])(
    "does not lend a promoted result to another run (current: %s)",
    async (is_current, heading) => {
      vi.spyOn(history, "fetchRevisionPage").mockImplementation(async () => {
        if (is_current === null) throw new Error("offline");
        return {
          project_id: "p",
          runs: [
            {
              id: "run-1",
              project_id: "p",
              spec_id: "spec-2",
              version: 2,
              status: "completed",
              created_at: "2026-12-27T00:00:00Z",
              draft_status: "promoted",
              is_current,
            },
          ],
          has_more: false,
        };
      });
      show({ ...promoted, gate_status: "GATE_COMPLETE" }, "run-1");
      expect(await screen.findByText(heading)).toBeInTheDocument();
      const notice = screen.getByTestId("layout-gate-notice");
      expect(notice).toHaveTextContent("ยังไม่มีผลตรวจ");
      expect(notice).not.toHaveTextContent("ยังเป็นร่าง");
    },
  );

  it("follows a check to its end and then stops asking", async () => {
    vi.useFakeTimers();
    const pass = (ms: number) =>
      act(async () => {
        await vi.advanceTimersByTimeAsync(ms);
      });
    const read = show({
      ...held,
      gate_status: null,
      gates: [],
      status: "checking",
    });
    await pass(100);
    expect(screen.getByRole("alert")).toHaveTextContent("ยังเป็นร่าง");
    expect(screen.queryByText(/^รายการที่ยังขาด/)).toBeNull();

    read.mockResolvedValue(held);
    await pass(15_000);
    expect(screen.getByText("รายการที่ยังขาด (7)")).toBeInTheDocument();
    expect(read).toHaveBeenCalledTimes(2);
    await pass(60_000);
    expect(read).toHaveBeenCalledTimes(2);
  });

  it("stays quiet for a revision without a swap or with every check passed", async () => {
    for (const value of [
      null,
      { ...promoted, gate_status: "GATE_COMPLETE" as const },
    ]) {
      const read = show(value);
      await waitFor(() => expect(read).toHaveBeenCalled());
      expect(screen.queryByTestId("layout-gate-notice")).toBeNull();
      cleanup();
    }
  });
});
