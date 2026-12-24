/** One piece of text on a PDF page, measured in points from the top left corner. */
export interface SheetText {
  size: number;
  text: string;
  x: number;
  y: number;
}

export interface SheetInfo {
  /** Title printed at the top of the sheet, empty when the page has none. */
  name: string;
  notToScale: boolean;
  paper: string;
  /** First eight characters of the design run printed on the sheet. */
  run: string | null;
  scales: string[];
}

export type RunMatch = "match" | "mismatch" | "unprinted";

const PAPER_MM: Record<string, [number, number]> = {
  A4: [210, 297],
  A3: [297, 420],
  A2: [420, 594],
  A1: [594, 841],
  A0: [841, 1189],
};
const DRAWING_TITLE_BAND = 0.09;
const REPORT_TITLE_BAND = 0.14;
const REPORT_HEADING_PT = 11;

/** Words of one printed line, joined left to right. */
function printedLines(items: SheetText[]): SheetText[] {
  const rows: SheetText[][] = [];
  for (const item of [...items].sort((a, b) => a.y - b.y || a.x - b.x)) {
    const row = rows.at(-1);
    if (row && Math.abs(row[0]!.y - item.y) <= 1) row.push(item);
    else rows.push([item]);
  }
  return rows.map((row) => {
    row.sort((a, b) => a.x - b.x);
    return {
      ...row[0]!,
      size: Math.max(...row.map((item) => item.size)),
      text: row
        .map((item) => item.text)
        .join(" ")
        .replace(/\s+/g, " ")
        .trim(),
    };
  });
}

export function paperName(width: number, height: number): string {
  const short = (Math.min(width, height) * 25.4) / 72;
  const long = (Math.max(width, height) * 25.4) / 72;
  const match = Object.entries(PAPER_MM).find(
    ([, [a, b]]) => Math.abs(a - short) < 3 && Math.abs(b - long) < 3,
  );
  return match?.[0] ?? `${Math.round(short)} × ${Math.round(long)} มม.`;
}

export function readSheetInfo(
  items: SheetText[],
  width: number,
  height: number,
): SheetInfo {
  const written = items.filter((item) => item.text.trim());
  const report = height > width;
  const band = height * (report ? REPORT_TITLE_BAND : DRAWING_TITLE_BAND);
  // The product name shares the title line on some sheets and is not part of it.
  const title = written.filter(
    (item) => item.y <= band && item.text.trim() !== "SCAFFOLD",
  );
  const largest = Math.max(0, ...title.map((item) => item.size));
  // A report page that opens with a table is named by its running header.
  const named =
    report && largest < REPORT_HEADING_PT
      ? [...title].sort((a, b) => a.y - b.y || a.x - b.x).slice(0, 1)
      : title.filter((item) => item.size >= largest - 0.3);
  const name = printedLines(named)[0]?.text ?? "";
  const lines = printedLines(written).map((line) => line.text);
  const scales = new Set<string>();
  let run: string | null = null;
  for (const line of lines) {
    for (const match of line.matchAll(
      /(?:SCALE|มาตราส่วน)[^\d]{0,20}1\s*:\s*(\d+)/gi,
    ))
      scales.add(`1:${match[1]}`);
    run ??=
      /\b(?:RUN|REF)[:\s]+([0-9A-F]{8})\b/i.exec(line)?.[1]?.toUpperCase() ??
      null;
  }
  return {
    name,
    notToScale: lines.some((line) => /\bNTS\b/.test(line)),
    paper: paperName(width, height),
    run,
    scales: [...scales],
  };
}

export function scaleLabel(info: SheetInfo): string {
  if (info.scales.length) return `มาตราส่วน ${info.scales.join(", ")}`;
  return info.notToScale ? "ไม่ตามมาตราส่วน (NTS)" : "ไม่ระบุมาตราส่วน";
}

/** Sheets of one set share the first half of their title, so the second half tells them apart. */
export function sheetLabel(sheets: SheetInfo[], page: number): string {
  const name = sheets[page - 1]?.name;
  if (!name) return `แผ่นที่ ${page}`;
  const [set, own] = name.split(" | ");
  const varies = sheets.some((sheet) => {
    const [otherSet, other] = sheet.name.split(" | ");
    return own && other && otherSet === set && other !== own;
  });
  return `${page} · ${varies ? own : name}`;
}

/** Compares the run printed inside the file with the run selected on screen. */
export function matchRun(
  sheets: SheetInfo[],
  runId: string | undefined,
): RunMatch {
  const printed = sheets.flatMap((sheet) => (sheet.run ? [sheet.run] : []));
  if (!runId || !printed.length) return "unprinted";
  const selected = runId.slice(0, 8).toUpperCase();
  return printed.every((run) => run === selected) ? "match" : "mismatch";
}
