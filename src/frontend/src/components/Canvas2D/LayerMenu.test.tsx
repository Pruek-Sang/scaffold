import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import LayerMenu, { type LayerMenuProps } from "./LayerMenu";
import { DEFAULT_LAYERS, floorSystems, type LayerId } from "./planLayers";
import { samplePlan } from "./planLayers.fixture";
import type { FloorLayoutDTO } from "./types";

const floor = {
  floor_id: "f1",
  rooms: [{}, {}],
  wall_segments: [],
  openings: [],
  fixtures: [],
} as unknown as FloorLayoutDTO;

let current: ReadonlySet<LayerId>;
function Menu(props: Partial<LayerMenuProps>) {
  const [visible, setVisible] = useState(props.visible ?? DEFAULT_LAYERS);
  current = visible;
  return (
    <LayerMenu
      floor={floor}
      loading={false}
      onRetry={vi.fn()}
      {...props}
      visible={visible}
      onChange={setVisible}
    />
  );
}
const box = (name: string) =>
  screen.getByRole<HTMLInputElement>("checkbox", { name });

describe("LayerMenu", () => {
  afterEach(cleanup);

  it("keeps several systems on and switches one off without the others", () => {
    render(<Menu systems={floorSystems(samplePlan(), "f1")!} />);
    for (const name of ["ดวงโคม", "ท่อน้ำดี", "เสา"])
      fireEvent.click(box(name));
    expect([...current]).toEqual([
      ...DEFAULT_LAYERS,
      "lights",
      "supply",
      "columns",
    ]);
    fireEvent.click(box("ท่อน้ำดี"));
    expect([...current]).toEqual([...DEFAULT_LAYERS, "lights", "columns"]);
    fireEvent.click(screen.getByRole("button", { name: "ค่าเริ่มต้น" }));
    expect(current).toEqual(DEFAULT_LAYERS);
  });

  it("shows a part of a group as mixed, then switches the whole group", () => {
    render(<Menu />);
    const group = box("ไฟฟ้าและแสงสว่าง ทั้งกลุ่ม");
    expect(group).not.toBeChecked();
    expect(group.indeterminate).toBe(false);
    fireEvent.click(box("สวิตช์"));
    expect(group.indeterminate).toBe(true);
    fireEvent.click(group);
    expect(group).toBeChecked();
    expect(group.indeterminate).toBe(false);
    expect(box("แนวท่อร้อยสายไฟ")).toBeChecked();
    fireEvent.click(group);
    expect(current).toEqual(DEFAULT_LAYERS);
  });

  it("searches and folds without changing what is on", () => {
    render(<Menu />);
    fireEvent.click(box("คาน"));
    const before = current;
    fireEvent.change(screen.getByRole("searchbox"), {
      target: { value: "เต้ารับ" },
    });
    expect(screen.queryByRole("checkbox", { name: "คาน" })).toBeNull();
    expect(box("เต้ารับ")).toBeVisible();
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: /^โครงสร้าง/ }));
    expect(screen.queryByRole("checkbox", { name: "คาน" })).toBeNull();
    expect(current).toBe(before);
  });

  it("tells off, loading, failed, empty, partial and present apart", () => {
    const visible = new Set<LayerId>(["lights", "vent", "drain", "beams"]);
    const { rerender } = render(<Menu visible={visible} loading />);
    expect(box("ดวงโคม")).toHaveAccessibleDescription("กำลังโหลด");
    expect(box("สวิตช์")).not.toHaveAccessibleDescription();
    const retry = vi.fn();
    rerender(
      <Menu visible={visible} error="โหลดงานระบบไม่ได้" onRetry={retry} />,
    );
    expect(box("ดวงโคม")).toBeChecked();
    expect(box("ดวงโคม")).toHaveAccessibleDescription("โหลดไม่ได้");
    fireEvent.click(screen.getByRole("button", { name: "ลองอีกครั้ง" }));
    expect(retry).toHaveBeenCalledOnce();
    rerender(
      <Menu visible={visible} systems={floorSystems(samplePlan(), "f1")!} />,
    );
    expect(box("ดวงโคม")).toHaveAccessibleDescription("1 รายการ");
    expect(box("ท่ออากาศ")).toHaveAccessibleDescription("ไม่พบข้อมูลในรุ่นนี้");
    expect(box("คาน")).toHaveAccessibleDescription("ไม่มีบนชั้นนี้");
    expect(box("ท่อน้ำทิ้ง")).toHaveAccessibleDescription(
      "1 รายการ · ขาดระดับ 1 จุด แสดงเฉพาะแนวราบ",
    );
    expect(screen.getByText(/ท่อดิ่งไม่มีพิกัด RISER-X/)).toBeVisible();
  });
});
