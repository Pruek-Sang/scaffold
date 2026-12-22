import { useEffect, useMemo, useState } from "react";
import {
  columnName,
  openWorkbook,
  sheetGrid,
  type Sheet,
} from "./xlsxWorkbook";

type Workbook = Awaited<ReturnType<typeof openWorkbook>>;
type WorkbookProps = { blob: Blob; code: string };

export default function XlsxPreview({ blob, code }: WorkbookProps) {
  const [book, setBook] = useState<Workbook | null>();
  const [choice, setChoice] = useState("");
  const [compact, setCompact] = useState(true);

  useEffect(() => {
    let current = true;
    void openWorkbook(blob).then(
      (result) => {
        if (current) setBook(result);
      },
      () => {
        if (current) setBook(null);
      },
    );
    return () => {
      current = false;
    };
  }, [blob]);

  if (book === undefined) return <div role="status">กำลังเปิดสมุดงาน…</div>;
  if (!book)
    return (
      <div role="alert" className="documents-inline-error">
        อ่านสมุดงานไม่ได้ โปรดดาวน์โหลดไฟล์เพื่อเปิดใน Excel
      </div>
    );

  const sheet =
    choice ||
    (code.startsWith("BOQ-") && book.names.includes("แบบ ปร.4")
      ? "แบบ ปร.4"
      : book.firstSheet);
  return (
    <div className="xlsx-preview">
      <div className="xlsx-toolbar">
        <label>
          ชีต
          <select value={sheet} onChange={(e) => setChoice(e.target.value)}>
            {book.names.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <span>
          {book.names.indexOf(sheet) + 1} / {book.names.length} ชีต
        </span>
        <label>
          <input
            type="checkbox"
            checked={compact}
            onChange={(e) => setCompact(e.target.checked)}
          />
          ซ่อนแถวและคอลัมน์ว่าง
        </label>
      </div>
      <SheetContent key={sheet} book={book} name={sheet} compact={compact} />
    </div>
  );
}

function SheetContent({
  book,
  name,
  compact,
}: {
  book: Workbook;
  name: string;
  compact: boolean;
}) {
  const [sheet, setSheet] = useState<Sheet | null>();
  useEffect(() => {
    let current = true;
    void book.read(name).then(
      (value) => {
        if (current) setSheet(value);
      },
      () => {
        if (current) setSheet(null);
      },
    );
    return () => {
      current = false;
    };
  }, [book, name]);
  const grid = useMemo(
    () => sheet && sheetGrid(sheet, compact),
    [sheet, compact],
  );

  if (sheet === undefined) return <div role="status">กำลังเปิดชีต…</div>;
  if (!grid || !sheet)
    return (
      <div role="alert" className="documents-inline-error">
        แสดงชีตนี้ไม่ได้ เลือกชีตอื่นหรือดาวน์โหลดไฟล์เพื่อเปิดใน Excel
      </div>
    );
  if (!grid.rows.length || !grid.columns.length)
    return <div role="status">ชีตนี้ไม่มีข้อมูล</div>;

  return (
    <>
      <div className="xlsx-info" role="status">
        ช่วงข้อมูล A1–{columnName(sheet.width - 1)}
        {sheet.rows.length} · แสดง {grid.rows.length} แถว ×{" "}
        {grid.columns.length} คอลัมน์
        {sheet.uncached > 0 && (
          <span>
            {" "}
            · {sheet.uncached} เซลล์ไม่มีผลคำนวณที่บันทึกไว้ แสดงสูตรแทน
            กรุณาเปิดใน Excel เพื่อคำนวณ
          </span>
        )}
      </div>
      <div
        className="xlsx-preview-table"
        tabIndex={0}
        role="region"
        aria-label="เลื่อนดูตาราง"
      >
        <table aria-label={name}>
          <thead>
            <tr>
              <th scope="col" aria-label="แถว">
                #
              </th>
              {grid.columns.map((c) => (
                <th key={c} scope="col">
                  {columnName(c)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {grid.rows.map((r) => (
              <tr key={r}>
                <th scope="row">{r + 1}</th>
                {grid.columns.map((c) => {
                  const span = grid.spans.get(r + "," + c);
                  if (span === null) return null;
                  return (
                    <td key={c} title={columnName(c) + (r + 1)} {...span}>
                      {sheet.rows[r]?.[c]}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
