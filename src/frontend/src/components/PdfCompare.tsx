import { useQuery } from "@tanstack/react-query";
import { lazy, Suspense, useState, type ReactNode } from "react";

import { downloadExportFile } from "../services/scaffoldApi";
import type { DocumentViewModel } from "./documentsCatalog";

const PdfPreviewCanvas = lazy(() => import("./PdfPreviewCanvas"));

/** Open a second sheet of the same design run beside the one being read. */
export default function PdfCompare({
  children,
  current,
  documents,
}: {
  children: ReactNode;
  current: DocumentViewModel;
  documents: DocumentViewModel[];
}) {
  const [code, setCode] = useState("");
  const run = current.sourceContext?.design_run_id ?? undefined;
  const choices = documents.filter(
    (row) =>
      run &&
      row.format === "PDF" &&
      row.status === "live" &&
      row.export &&
      row.code !== current.code &&
      row.sourceContext?.design_run_id === run,
  );
  const other = choices.find((row) => row.code === code);
  const file = useQuery({
    enabled: Boolean(other),
    gcTime: 0,
    // Reading the signal cancels the request once no sheet waits for this file.
    queryFn: ({ signal }) => downloadExportFile(other!.export!.id, signal),
    queryKey: ["compare-export", other?.export?.id],
    retry: false,
    staleTime: Infinity,
  });
  const alone = choices.length === 0;

  // Files may finish while the first one is open. The reader keeps one place in
  // the tree, so the page and zoom stay when the first choice appears.
  return (
    <div
      className="pdf-compare"
      style={alone ? { gridTemplateRows: "minmax(0, 1fr)" } : undefined}
    >
      {alone ? null : (
        <label>
          เทียบกับ{" "}
          <select
            value={code}
            onChange={(event) => setCode(event.target.value)}
          >
            <option value="">ไม่เทียบ</option>
            {choices.map((row) => (
              <option key={row.code} value={row.code}>
                {row.code} · {row.title}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className={other ? "pdf-compare-pair" : "pdf-compare-single"}>
        <div>{children}</div>
        {other && (
          <section aria-label={`เทียบกับ ${other.code}`}>
            {file.isPending && <p role="status">กำลังเปิดเอกสาร…</p>}
            {file.isError && (
              <p role="alert">
                เปิด {other.code} ไม่ได้{" "}
                <button type="button" onClick={() => void file.refetch()}>
                  ลองอีกครั้ง
                </button>
              </p>
            )}
            {file.isSuccess && (
              <Suspense fallback={<p role="status">กำลังเปิดเอกสาร…</p>}>
                <PdfPreviewCanvas
                  key={other.export!.id}
                  blob={file.data.blob}
                  designRunId={run}
                  title={other.title}
                />
              </Suspense>
            )}
          </section>
        )}
      </div>
    </div>
  );
}
