import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { fetchDesignChecks } from "../services/scaffoldApi";
import "./ProfessionalInputsPanel.css";

const number = new Intl.NumberFormat("th-TH", { maximumFractionDigits: 1 });

/** Measured places of the plan that a person must decide on. Nothing here changes the design. */
export function DesignChecksPanel({ runId }: { runId: string }) {
  const [open, setOpen] = useState(false);
  const { data, error } = useQuery({
    queryKey: ["design-checks", runId],
    enabled: open,
    queryFn: ({ signal }) => fetchDesignChecks(runId, signal),
    retry: false,
  });

  return (
    <details
      className="professional-inputs"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>จุดใช้งานในผังที่ต้องตัดสินใจ</summary>
      <p>
        ระบบวัดจากผังของรุ่นนี้ ไม่แก้แบบให้เอง และไม่ใช่ผลตรวจตามกฎหมาย
        ข้อที่ยังไม่มีเกณฑ์อ้างอิงต้องให้เจ้าของหรือวิศวกรกำหนดก่อน
      </p>
      {open && !data && !error && <p role="status">กำลังวัดผัง…</p>}
      {error && (
        <p role="alert">
          {error instanceof Error ? error.message : "วัดผังไม่สำเร็จ"}
        </p>
      )}
      {data?.checks.map((check) => (
        <section key={check.code} aria-label={check.title}>
          <h3>{check.title}</h3>
          {check.measured === null ? (
            <p>ยังไม่ได้วัด เพราะข้อมูลรุ่นนี้ไม่ครบ</p>
          ) : (
            <p>
              วัด {check.measured} จุด พบ {check.rows.length} จุดที่ต้องดู
            </p>
          )}
          {check.rows.length > 0 && (
            <>
              <ul>
                {check.rows.map((row, index) => (
                  <li key={index}>
                    <strong>
                      ชั้น {row.floor_number} · {row.place}
                    </strong>{" "}
                    {number.format(row.value)} {row.unit}
                    {row.limit === null
                      ? " · ยังไม่มีเกณฑ์"
                      : ` · เกณฑ์ ${number.format(row.limit)} ${row.unit}`}
                    <small>
                      {[
                        row.note,
                        row.at_mm &&
                          `ตำแหน่ง X ${number.format(row.at_mm[0])} Y ${number.format(row.at_mm[1])} มม.`,
                        row.limit_basis && data.limit_bases[row.limit_basis],
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </small>
                  </li>
                ))}
              </ul>
              <p>ทางเลือก: {check.options}</p>
            </>
          )}
        </section>
      ))}
    </details>
  );
}
