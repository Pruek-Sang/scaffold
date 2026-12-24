import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import * as api from "../services/scaffoldApi";
import { missingCsv, ProfessionalInputsPanel } from "./ProfessionalInputsPanel";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const data = (isLatest = true): api.ProfessionalInputs => ({
  spec_id: "spec-1",
  version: 3,
  is_latest: isLatest,
  bases: { DESIGN: "ค่าออกแบบ", MEASURED: "ค่าวัดจริง" },
  rooms: [{ floor_number: 2, room_code: "BATH-03", name: "Bathroom 3" }],
  groups: [
    {
      code: "P04",
      section: "สุขาภิบาล",
      title: "พื้นเปียก",
      provider: "สถาปนิก",
      scope: "room",
      target_hint: "",
      used_by: "PIPE-LAYOUT",
      status: "MISSING",
      records: [],
      fields: [
        {
          key: "slab_drop_mm",
          label: "ลดพื้น",
          unit: "มม.",
          low: 0,
          high: 600,
        },
        { key: "layer1_material", label: "ชั้นที่ 1" },
      ],
    },
    {
      code: "S02",
      section: "โครงสร้าง",
      title: "เกณฑ์",
      provider: "วิศวกรโครงสร้าง",
      scope: "project",
      target_hint: "",
      used_by: null,
      status: "PARTIAL",
      fields: [{ key: "cover_mm", label: "ระยะหุ้ม", unit: "มม." }],
      records: [
        {
          code: "S02",
          target: {},
          values: {},
          missing: ["ระยะหุ้ม"],
          source: {
            document: "รายการคำนวณ",
            issued_by: "วิศวกร",
            issued_on: "2026-12-01",
            basis: "DESIGN",
          },
        },
      ],
    },
  ],
});

async function openPanel(isLatest = true) {
  vi.spyOn(api, "fetchRunSpecId").mockResolvedValue("spec-1");
  vi.spyOn(api, "fetchProfessionalInputs").mockResolvedValue(data(isLatest));
  const user = userEvent.setup();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ProfessionalInputsPanel projectId="p" runId="run-1" />
    </QueryClientProvider>,
  );
  expect(api.fetchRunSpecId).not.toHaveBeenCalled();
  // jsdom does not send the toggle event by itself.
  const panel = document.querySelector<HTMLDetailsElement>("details")!;
  panel.open = true;
  panel.dispatchEvent(new Event("toggle"));
  await screen.findByText(/ยังขาด 2 จาก 2 หัวข้อ/);
  return user;
}

it("sends a value with its unit, room and source, then offers a new run", async () => {
  const user = await openPanel();
  const save = vi.spyOn(api, "saveProfessionalInputs").mockResolvedValue({
    id: "spec-2",
    version: 4,
  } as api.ProjectSpecRead);
  const run = vi
    .spyOn(api, "createDesignRun")
    .mockResolvedValue({ id: "abcdef12-0" } as api.DesignRunResponse);
  const form = within(screen.getByRole("form", { hidden: true, name: /P04/ }));
  await user.selectOptions(form.getByLabelText("ห้อง"), "2|BATH-03");
  await user.type(form.getByLabelText("ลดพื้น (มม.)"), "50");
  await user.type(form.getByLabelText("ชื่อเอกสาร"), "แบบ A");
  await user.type(form.getByLabelText("ผู้ให้ข้อมูล"), "สถาปนิก");
  await user.type(form.getByLabelText("วันที่ออก"), "2026-12-24");
  await user.selectOptions(form.getByLabelText("ที่มาของค่า"), "DESIGN");
  await user.click(form.getByRole("button", { hidden: true }));
  const records = save.mock.calls[0]![2];
  expect(save.mock.calls[0]!.slice(0, 2)).toEqual(["p", "spec-1"]);
  // The other answers stay, without the field that only the server writes.
  expect(records[0]!.missing).toBeUndefined();
  expect(records[1]).toMatchObject({
    code: "P04",
    target: { floor_number: 2, room_code: "BATH-03" },
    values: { slab_drop_mm: { value: 50, unit: "มม." } },
    source: { document: "แบบ A", basis: "DESIGN" },
  });
  expect(records[1]!.values).not.toHaveProperty("layer1_material");
  await user.click(
    await screen.findByRole("button", {
      hidden: true,
      name: "คำนวณรุ่นแบบใหม่",
    }),
  );
  expect(run).toHaveBeenCalledWith("p", "spec-2");
  const link = await screen.findByText("เปิดเอกสารรุ่นใหม่");
  expect(link.getAttribute("href")).toBe(
    "/projects/p/documents?run_id=abcdef12-0",
  );
});

it("keeps an older version read-only and says what no drawing uses", async () => {
  await openPanel(false);
  expect(screen.queryByRole("form", { hidden: true })).toBeNull();
  expect(screen.getByText(/นี่คือข้อมูลรุ่นเก่า/)).toBeTruthy();
  expect(screen.getByText(/ยังไม่นำไปคำนวณหรือวาดเอง/)).toBeTruthy();
});

it("lists every missing answer with its unit and the person to ask", () => {
  const rows = missingCsv(data()).split("\r\n");
  expect(rows).toHaveLength(4);
  expect(rows[1]).toBe('"P04","พื้นเปียก","สถาปนิก","","ลดพื้น","มม."');
  expect(rows[3]).toContain('"ทั้งโครงการ","ระยะหุ้ม","มม."');
});
