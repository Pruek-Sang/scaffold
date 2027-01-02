import { useQuery } from "@tanstack/react-query";
import type { FC } from "react";
import { lazy, Suspense } from "react";

import {
  downloadExportFile,
  fetchExportMetadata,
} from "../services/scaffoldApi";
import type { DocumentViewModel } from "./documentsCatalog";

const StairPageThumb = lazy(() => import("./StairPageThumb"));

interface StairRow {
  code: string;
  floors?: number[];
  kind: "entry" | "internal";
  page: number | null;
  riser_count: number;
}

interface StairPanelProps {
  documents: DocumentViewModel[];
  onOpen: (document: DocumentViewModel, page: number) => void;
}

function stairRows(value: unknown): StairRow[] | null {
  if (!Array.isArray(value)) return null;
  return value.filter(
    (row): row is StairRow =>
      typeof row === "object" &&
      row !== null &&
      typeof (row as StairRow).code === "string" &&
      typeof (row as StairRow).riser_count === "number",
  );
}

function place(row: StairRow): string {
  if (row.kind === "entry") return "บันไดทางเข้า";
  return row.floors?.length === 2
    ? `บันไดในบ้าน ชั้น ${row.floors[0]} ถึง ${row.floors[1]}`
    : "บันไดในบ้าน";
}

function size(row: StairRow): string {
  if (row.riser_count === 0) return "เสมอระดับ ไม่มีขั้น";
  if (row.riser_count === 1) return "ต่างระดับ 1 ลูกตั้ง";
  return `${row.riser_count} ลูกตั้ง`;
}

/** Each stair of the house, with the page that shows it. The list comes from the issued A-11. */
export const StairPanel: FC<StairPanelProps> = ({ documents, onOpen }) => {
  const sheet = documents.find((document) => document.code === "A-11");
  const issued = sheet?.status === "live" ? sheet.export : null;
  const metadata = useQuery({
    enabled: Boolean(issued),
    queryFn: ({ signal }) => fetchExportMetadata(issued!.id, signal),
    queryKey: ["export-metadata", issued?.id],
    staleTime: Infinity,
  });
  const rows = stairRows(metadata.data?.metadata.stairs);
  const file = useQuery({
    enabled: Boolean(issued && rows?.some((row) => row.page)),
    queryFn: ({ signal }) => downloadExportFile(issued!.id, signal),
    queryKey: ["stair-sheet-file", issued?.id],
    staleTime: Infinity,
  });
  const ready = documents.filter((document) => document.status === "live");
  const making = documents.filter(
    (document) => document.status === "generating",
  );

  let message: string | null = null;
  if (!issued) {
    message =
      sheet?.status === "generating"
        ? "กำลังสร้าง A-11 รายการบันไดจะขึ้นเมื่อไฟล์เสร็จ"
        : "ยังไม่มี A-11 ของรุ่นนี้ สร้างไฟล์แล้วรายการบันไดจะขึ้นที่นี่";
  } else if (metadata.isPending) {
    message = "กำลังอ่านรายการบันได…";
  } else if (!metadata.isError && rows === null) {
    message =
      "A-11 ฉบับนี้ออกก่อนมีรายการบันได สร้าง A-11 ใหม่เพื่อดูตำแหน่งและหน้า";
  } else if (rows?.length === 0) {
    message = "บ้านนี้ไม่มีบันไดและไม่มีขั้นทางเข้า";
  }

  return (
    <section
      className="document-category stair-panel"
      aria-label="รายการบันได"
      data-testid="stair-panel"
    >
      <h2>บันไดของบ้านนี้</h2>
      <p role="status">
        ไฟล์ที่เกี่ยวข้องพร้อม {ready.length} จาก {documents.length} ไฟล์
        {making.length > 0 ? ` กำลังสร้าง ${making.length} ไฟล์` : ""}
      </p>
      {message && <p>{message}</p>}
      {issued && metadata.isError && (
        <p role="alert">
          อ่านรายการบันไดไม่ได้{" "}
          <button type="button" onClick={() => void metadata.refetch()}>
            ลองใหม่
          </button>
        </p>
      )}
      {rows && rows.length > 0 && (
        <ul className="stair-list">
          {rows.map((row) => (
            <li key={row.code} data-testid={`stair-${row.code}`}>
              {row.page && file.data ? (
                <Suspense fallback={null}>
                  <StairPageThumb blob={file.data.blob} page={row.page} />
                </Suspense>
              ) : null}
              <strong>{row.code}</strong>
              <span>
                {place(row)} · {size(row)}
              </span>
              {row.page && sheet ? (
                <button
                  type="button"
                  aria-label={`เปิดแบบ ${row.code} หน้า ${row.page}`}
                  onClick={() => onOpen(sheet, row.page!)}
                >
                  เปิด A-11 หน้า {row.page}
                </button>
              ) : (
                <small>ไม่มีแผ่นขยาย เพราะไม่มีขั้นบันไดแยก</small>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};
