import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import * as api from "../services/scaffoldApi";
import { DesignChecksPanel } from "./DesignChecksPanel";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const row = {
  floor_number: 1,
  place: "โถง · ประตู ครัว",
  element_ids: ["d1"],
  at_mm: [1200, 3400] as [number, number],
  value: 225,
  unit: "มม.",
  note: "บานกว้าง 900 มม.",
};

it("shows the measured value, the source of its limit and what has no limit yet", async () => {
  const load = vi.spyOn(api, "fetchDesignChecks").mockResolvedValue({
    run_id: "run-1",
    limit_bases: { OWNER_DRAFT: "เกณฑ์ร่างของเจ้าของ" },
    checks: [
      {
        code: "DOOR_LEAF_PASSAGE",
        title: "ทางเดินข้างบาน",
        options: "กลับด้านเปิด",
        measured: 6,
        rows: [
          { ...row, limit: 1000, limit_basis: "OWNER_DRAFT" },
          { ...row, place: "เสา C1", limit: null, limit_basis: null },
        ],
      },
      {
        code: "DRIVE_SLOPE",
        title: "ทางรถ",
        options: "",
        measured: null,
        rows: [],
      },
    ],
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <DesignChecksPanel runId="run-1" />
    </QueryClientProvider>,
  );
  expect(load).not.toHaveBeenCalled();
  await userEvent.click(screen.getByText("จุดใช้งานในผังที่ต้องตัดสินใจ"));
  const [measured, waiting] = await screen.findAllByRole("listitem");
  expect(measured).toHaveTextContent("225 มม. · เกณฑ์ 1,000 มม.");
  expect(measured).toHaveTextContent("X 1,200 Y 3,400");
  expect(measured).toHaveTextContent("เกณฑ์ร่างของเจ้าของ");
  expect(waiting).toHaveTextContent("ยังไม่มีเกณฑ์");
  expect(screen.getByText("วัด 6 จุด พบ 2 จุดที่ต้องดู")).toBeInTheDocument();
  expect(screen.getByLabelText("ทางรถ")).toHaveTextContent("ยังไม่ได้วัด");
});

it("reports a failed measurement instead of an empty list", async () => {
  vi.spyOn(api, "fetchDesignChecks").mockRejectedValue(
    new Error("ข้อมูลไม่ครบ"),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <DesignChecksPanel runId="run-1" />
    </QueryClientProvider>,
  );
  await userEvent.click(screen.getByText("จุดใช้งานในผังที่ต้องตัดสินใจ"));
  expect(await screen.findByRole("alert")).toHaveTextContent("ข้อมูลไม่ครบ");
});
