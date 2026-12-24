import { describe, expect, it } from "vitest";

import {
  matchRun,
  paperName,
  readSheetInfo,
  scaleLabel,
  sheetLabel,
  type SheetInfo,
  type SheetText,
} from "./pdfSheetInfo";

const A3: [number, number] = [1191, 842];
const A4: [number, number] = [595, 842];
const at = (text: string, x: number, y: number, size: number): SheetText => ({
  size,
  text,
  x,
  y,
});
const elevation = (side: string, scale: string, run: string) =>
  readSheetInfo(
    [
      at("ROOF MEMBER AXES - HIDDEN REFERENCE", 57, 104, 10.5),
      at(`รูปด้านอาคาร (BUILDING ELEVATIONS)  |  ${side}`, 40, 40, 9.2),
      at("สถานะ: แบบเบื้องต้น", 999, 41, 8),
      at("หมายเหตุรูปด้าน", 50, 635, 11.5),
      at("มาตราส่วน / SCALE", 760, 731, 7.8),
      at(`SCALE ${scale}`, 857, 731, 8.3),
      at(`REF: ${run}`, 40, 830, 7),
    ],
    ...A3,
  );

describe("sheet facts read from the PDF itself", () => {
  it("names an elevation by its own title, not by larger notes on the drawing", () => {
    const front = elevation("FRONT ELEVATION - SOUTH", "1:75", "01D7F93A");
    expect(front).toEqual({
      name: "รูปด้านอาคาร (BUILDING ELEVATIONS) | FRONT ELEVATION - SOUTH",
      notToScale: false,
      paper: "A3",
      run: "01D7F93A",
      scales: ["1:75"],
    });
    expect(scaleLabel(front)).toBe("มาตราส่วน 1:75");
  });

  it("lists sheets of one set by the part that differs", () => {
    const sides = ["FRONT ELEVATION - SOUTH", "REAR ELEVATION - NORTH"].map(
      (side) => elevation(side, "1:50", "A82033E7"),
    );
    expect(sheetLabel(sides, 2)).toBe("2 · REAR ELEVATION - NORTH");
    expect(sheetLabel(sides.slice(0, 1), 1)).toContain("รูปด้านอาคาร");
    expect(sheetLabel([], 3)).toBe("แผ่นที่ 3");
  });

  it("leaves the product name out and keeps every scale of a detail sheet", () => {
    const sheet = readSheetInfo(
      [
        at("SCAFFOLD", 1080, 52, 18),
        at("ผังระบบท่อ  |  WET-ROOM PIPE DETAILS", 40, 52, 18),
        at("SCALE 1:20", 60, 400, 9),
        at("SCALE 1:25", 700, 500, 9),
        at("SCALE 1:20", 700, 700, 9),
      ],
      ...A3,
    );
    expect(sheet.name).toBe("ผังระบบท่อ | WET-ROOM PIPE DETAILS");
    expect(scaleLabel(sheet)).toBe("มาตราส่วน 1:20, 1:25");
  });

  it("falls back to the running header when a report page opens with a table", () => {
    const page = readSheetInfo(
      [
        at("ชื่อห้อง (Room)", 60, 80, 9),
        at("X2 · รายงานตรวจสอบ", 53, 28, 8),
        at("บ้านตัวอย่าง (P-1)", 480, 28, 8),
      ],
      ...A4,
    );
    expect(page.name).toBe("X2 · รายงานตรวจสอบ");
    expect(scaleLabel(page)).toBe("ไม่ระบุมาตราส่วน");
    const diagram = readSheetInfo([at("NTS", 60, 700, 9)], ...A3);
    expect(scaleLabel(diagram)).toBe("ไม่ตามมาตราส่วน (NTS)");
  });

  it("recognises the paper in either direction", () => {
    expect([
      paperName(...A3),
      paperName(842, 595),
      paperName(1684, 1191),
    ]).toEqual(["A3", "A4", "A2"]);
    expect(paperName(500, 500)).toBe("176 × 176 มม.");
  });

  it("compares the printed REF even when the project code contains a UUID", () => {
    const selected = "2222bbbb-0000-4000-8000-000000000002";
    const plan = (ref: string) =>
      readSheetInfo(
        [
          at("FLOOR PLAN - LEVEL 1", 40, 40, 18),
          at("RS-1111aaaa-0000-4000-8000-000000000001", 995, 180, 10),
          at("REF:", 1000, 798, 10.5),
          at(ref, 1030, 798, 10.5),
        ],
        ...A3,
      );
    const current = plan("2222bbbb");
    expect(current.run).toBe("2222BBBB");
    expect(matchRun([current], selected)).toBe("match");
    // A stale PDF with the project prefix must still warn, as must another run.
    expect(matchRun([plan("1111AAAA")], selected)).toBe("mismatch");
    expect(matchRun([plan("3333CCCC")], selected)).toBe("mismatch");
    expect(matchRun([current, plan("3333CCCC")], selected)).toBe("mismatch");
  });

  it("warns when any sheet carries another run", () => {
    const sheet = (run: string | null) => ({ run }) as SheetInfo;
    const selected = "01d7f93a-6ed2-4e7f-8a4d-d7060c6d189e";
    expect(matchRun([sheet("01D7F93A"), sheet(null)], selected)).toBe("match");
    expect(matchRun([sheet("01D7F93A"), sheet("A82033E7")], selected)).toBe(
      "mismatch",
    );
    expect(matchRun([sheet(null)], selected)).toBe("unprinted");
    expect(matchRun([sheet("01D7F93A")], undefined)).toBe("unprinted");
  });
});
