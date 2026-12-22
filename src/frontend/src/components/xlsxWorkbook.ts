import { strFromU8, unzipSync } from "fflate";
import readXlsxFile from "read-excel-file";

interface CellPosition {
  row: number;
  col: number;
}

interface Merge {
  start: CellPosition;
  end: CellPosition;
}

export interface Sheet {
  rows: string[][];
  width: number;
  merges: Merge[];
  uncached: number;
}

function readXml(bytes?: Uint8Array) {
  if (!bytes) throw new Error("Missing workbook part");
  const xml = new DOMParser().parseFromString(
    strFromU8(bytes),
    "application/xml",
  );
  if (xml.querySelector("parsererror")) throw new Error("Invalid workbook XML");
  return xml;
}

export function columnName(index: number): string {
  let name = "";
  for (let n = index + 1; n > 0; n = Math.floor((n - 1) / 26)) {
    name = String.fromCharCode(65 + ((n - 1) % 26)) + name;
  }
  return name;
}

function position(ref?: string): CellPosition {
  const match = /^([A-Z]+)([1-9]\d*)$/.exec(ref ?? "");
  if (!match?.[1]) throw new Error("Invalid worksheet coordinate");
  let n = 0;
  for (const c of match[1]) n = n * 26 + c.charCodeAt(0) - 64;
  return { row: Number(match[2]) - 1, col: n - 1 };
}

// read-excel-file supplies typed values but doesn't return merged ranges or
// formulas without cached results. Read these details from the same download.
function readLayout(xml: Document, rows: string[][]): Sheet {
  let uncached = 0;
  for (const formula of xml.getElementsByTagNameNS("*", "f")) {
    const cell = formula.parentElement;
    if (
      !cell ||
      cell.localName !== "c" ||
      cell.getElementsByTagNameNS("*", "v")[0]?.textContent
    )
      continue;
    const { row, col } = position(cell.getAttribute("r") ?? "");
    rows[row] ??= [];
    rows[row][col] = formula.textContent
      ? "=" + formula.textContent
      : "รอคำนวณใน Excel";
    uncached++;
  }
  const merges: Merge[] = [];
  for (const merge of xml.getElementsByTagNameNS("*", "mergeCell")) {
    const [start, end] = (merge.getAttribute("ref") ?? "").split(":");
    merges.push({ start: position(start), end: position(end) });
  }
  const width = rows.reduce((max, row) => Math.max(max, row.length), 0);
  return { rows, width, merges, uncached };
}

export async function openWorkbook(blob: Blob) {
  const bytes = await blob.arrayBuffer();
  const files = unzipSync(new Uint8Array(bytes), {
    filter: ({ name }) =>
      name === "xl/workbook.xml" ||
      name === "xl/_rels/workbook.xml.rels" ||
      name.startsWith("xl/worksheets/"),
  });
  const parts = new Map<string, string>();
  for (const rel of readXml(
    files["xl/_rels/workbook.xml.rels"],
  ).getElementsByTagNameNS("*", "Relationship")) {
    const target = rel.getAttribute("Target");
    const id = rel.getAttribute("Id");
    if (target && id && rel.getAttribute("Type")?.endsWith("/worksheet")) {
      parts.set(id, target.startsWith("/") ? target.slice(1) : "xl/" + target);
    }
  }
  const sheets = new Map<string, string>();
  for (const entry of readXml(files["xl/workbook.xml"]).getElementsByTagNameNS(
    "*",
    "sheet",
  )) {
    const name = entry.getAttribute("name");
    const path = parts.get(entry.getAttribute("r:id") ?? "");
    if (!name || !path) throw new Error("Invalid sheet relationship");
    sheets.set(name, path);
  }
  const names = [...sheets.keys()];
  const firstSheet = names[0];
  if (!firstSheet) throw new Error("Missing worksheets");
  return {
    names,
    firstSheet,
    async read(name: string) {
      const path = sheets.get(name);
      if (!path) throw new Error("Missing sheet");
      const data = await readXlsxFile(bytes, { sheet: name, trim: false });
      return readLayout(
        readXml(files[path]),
        data.map((row) =>
          row.map((cell) => (cell == null ? "" : String(cell))),
        ),
      );
    },
  };
}

// Keep original addresses when collapsing spreadsheet print-layout spacers.
// Clip spans to the visible data extent, never synthesize missing values.
export function sheetGrid(sheet: Sheet, compact: boolean) {
  const filled = new Set<number>();
  const rows: number[] = [];
  for (let r = 0; r < sheet.rows.length; r++) {
    const values = sheet.rows[r];
    if (compact && !values?.some(Boolean)) continue;
    rows.push(r);
    values?.forEach((value, c) => {
      if (value) filled.add(c);
    });
  }
  const columns = Array.from({ length: sheet.width }, (_, i) => i).filter(
    (c) => !compact || filled.has(c),
  );
  const spans = new Map<string, { rowSpan: number; colSpan: number } | null>();
  for (const { start, end } of sheet.merges) {
    if (!rows.includes(start.row) || !columns.includes(start.col)) continue;
    const withinRows = rows.filter((r) => r >= start.row && r <= end.row);
    const withinCols = columns.filter((c) => c >= start.col && c <= end.col);
    for (const r of withinRows)
      for (const c of withinCols) {
        spans.set(
          r + "," + c,
          r === start.row && c === start.col
            ? { rowSpan: withinRows.length, colSpan: withinCols.length }
            : null,
        );
      }
  }
  return { rows, columns, spans };
}
