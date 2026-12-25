import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import * as api from "../../services/scaffoldApi";
import LayoutGateNotice from "./LayoutGateNotice";

function show(promotion: api.LayoutPromotion | null) {
  const read = vi
    .spyOn(api, "fetchLayoutPromotion")
    .mockResolvedValue(promotion);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <LayoutGateNotice projectId="p" specId="spec-2" />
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

describe("LayoutGateNotice", () => {
  afterEach(() => {
    cleanup();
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
