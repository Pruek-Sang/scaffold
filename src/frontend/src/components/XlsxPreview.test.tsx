import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { strToU8, zipSync } from "fflate";
import { afterEach, describe, expect, it } from "vitest";

import XlsxPreview from "./XlsxPreview";

const ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
const rel =
  "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const summary = `<row r="1"><c r="A1" t="inlineStr"><is><t>Panel board</t></is></c></row>
  <row r="53"><c r="A53" t="inlineStr"><is><t>C-12</t></is></c>
  <c r="D53" t="inlineStr"><is><t>Water Pump</t></is></c>
  <c r="BD53"><v>1104</v></c></row>
  <row r="87"><c r="BE87"><v>0</v></c></row>`;

function fixture() {
  const bytes = zipSync({
    "xl/workbook.xml":
      strToU8(`<workbook xmlns="${ns}" xmlns:r="${rel}"><sheets>
       <sheet name="LOAD-SCHEDULE" sheetId="1" r:id="rId1"/>
       <sheet name="แบบ ปร.4" sheetId="2" r:id="rId2"/>
       <sheet name="Empty" sheetId="3" r:id="rId3"/>
       <sheet name="Unavailable" sheetId="4" r:id="rId4"/>
       </sheets></workbook>`),
    "xl/_rels/workbook.xml.rels":
      strToU8(`<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
      <Relationship Id="rId1" Type="${rel}/worksheet" Target="/xl/worksheets/schedule.xml"/>
      <Relationship Id="rId2" Type="${rel}/worksheet" Target="worksheets/estimate.xml"/>
      <Relationship Id="rId3" Type="${rel}/worksheet" Target="worksheets/empty.xml"/>
      <Relationship Id="rId4" Type="${rel}/worksheet" Target="worksheets/missing.xml"/>
    </Relationships>`),
    "xl/worksheets/schedule.xml":
      strToU8(`<worksheet xmlns="${ns}"><dimension ref="A1:BE87"/><sheetData>${summary}</sheetData>
       <mergeCells count="1"><mergeCell ref="A1:AV3"/></mergeCells></worksheet>`),
    "xl/worksheets/estimate.xml":
      strToU8(`<worksheet xmlns="${ns}"><dimension ref="A1:M35"/><sheetData>
       <row r="1"><c r="A1" t="inlineStr"><is><t>งบประมาณ</t></is></c></row>
       <row r="35"><c r="M35"><f>SUM(M2:M34)</f><v></v></c></row></sheetData></worksheet>`),
    "xl/worksheets/empty.xml": strToU8(
      `<worksheet xmlns="${ns}"><dimension ref="A1:A1"/><sheetData/></worksheet>`,
    ),
  });
  // jsdom's Blob lacks arrayBuffer() in the pinned version.
  return Object.assign(new Blob(), {
    arrayBuffer: async () => Uint8Array.from(bytes).buffer,
  });
}

afterEach(cleanup);

describe("Excel preview", () => {
  it("keeps all circuit data and addresses when folding blank print spacers", async () => {
    const user = userEvent.setup();
    render(<XlsxPreview blob={fixture()} code="LOAD-SCHEDULE" />);
    const table = await screen.findByRole("table", { name: "LOAD-SCHEDULE" });
    expect(within(table).getByText("C-12")).toBeInTheDocument();
    expect(within(table).getByText("Water Pump")).toBeInTheDocument();
    expect(within(table).getByTitle("BD53")).toHaveTextContent("1104");
    expect(within(table).getByTitle("BE87")).toHaveTextContent("0");
    expect(within(table).getByTitle("A1")).toHaveAttribute("colspan", "2");
    await user.click(
      screen.getByRole("checkbox", { name: "ซ่อนแถวและคอลัมน์ว่าง" }),
    );
    expect(table.querySelectorAll("tbody tr")).toHaveLength(87);
    expect(table.querySelectorAll("thead th")).toHaveLength(58);
    expect(within(table).getByTitle("A1")).toHaveAttribute("colspan", "48");
    expect(within(table).getByTitle("A1")).toHaveAttribute("rowspan", "3");
    expect(within(table).getByTitle("BD53")).toHaveTextContent("1104");
  });
  it("starts BOQ on the market sheet and clears stale content for empty or missing sheets", async () => {
    const user = userEvent.setup();
    render(<XlsxPreview blob={fixture()} code="BOQ-ARCH" />);
    expect(await screen.findByTitle("M35")).toHaveTextContent("=SUM(M2:M34)");
    expect(screen.getByText(/ไม่มีผลคำนวณ/)).toBeInTheDocument();
    const select = screen.getByRole("combobox", { name: "ชีต" });
    expect(select).toHaveValue("แบบ ปร.4");
    await user.selectOptions(select, "Empty");
    expect(await screen.findByText("ชีตนี้ไม่มีข้อมูล")).toBeInTheDocument();
    expect(screen.queryByTitle("M35")).not.toBeInTheDocument();
    await user.selectOptions(select, "Unavailable");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "แสดงชีตนี้ไม่ได้",
    );
    await user.selectOptions(select, "LOAD-SCHEDULE");
    expect(await screen.findByText("C-12")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
