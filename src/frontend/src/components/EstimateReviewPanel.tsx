import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import {
  fetchEstimateReview,
  type EstimateEntry,
} from "../services/scaffoldApi";
import "./EstimateReviewPanel.css";

const money = new Intl.NumberFormat("th-TH", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const labels: Record<string, string> = {
  PROVISIONAL: "ราคาอ้างอิง",
  VERIFIED: "ราคาตรวจแล้ว",
  UNPRICED: "รอราคา",
  NOT_APPLICABLE: "นอกขอบเขต",
  EXCLUDED: "ยกเว้น",
  MISSING: "ไม่มีแถวราคา",
  INCLUDED: "รวมในแถวราคาแล้ว",
  UNMEASURED: "ยังวัดไม่ได้",
  REVIEW: "รอตรวจวิธีวัด",
};

function ReviewRows({ title, rows }: { title: string; rows: EstimateEntry[] }) {
  if (!rows.length) return null;
  return (
    <details>
      <summary>
        {title} · {rows.length}
      </summary>
      <div className="estimate-scroll">
        <table aria-label={title}>
          <thead>
            <tr>
              <th>รายการ</th>
              <th>ปริมาณ</th>
              <th>สถานะและที่มา</th>
              <th>รวม (บาท)</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={row.ref + "-" + i}>
                <th scope="row">
                  {row.name}
                  {row.code && <small>{row.code}</small>}
                </th>
                <td>
                  {row.quantity == null
                    ? "—"
                    : [row.quantity, row.unit_label ?? row.unit].join(" ")}
                </td>
                <td>
                  {labels[row.status] ?? "รอตรวจที่มา"}
                  {row.reason && <small>{row.reason}</small>}
                  {row.comparison && (
                    <small>
                      ราคาเทียบย้อนหลัง {money.format(row.comparison.amount)}{" "}
                      บาท · ไม่รวมในยอด
                      <br />
                      {row.comparison.quantity != null &&
                        row.comparison.unit === "แผ่น" &&
                        `${row.comparison.quantity} แผ่น · `}
                      วัสดุ {money.format(row.comparison.material)}
                      {row.comparison.labour == null
                        ? " บาท/"
                        : ` + ค่าแรง ${money.format(row.comparison.labour)} บาท/`}
                      {row.comparison.unit}
                      {row.comparison.labour == null && " · ไม่รวมค่าแรง"}
                      <br />
                      {row.comparison.url?.startsWith("https://") ? (
                        <a
                          href={row.comparison.url}
                          target="_blank"
                          rel="noreferrer"
                        >
                          {row.comparison.source}
                        </a>
                      ) : (
                        row.comparison.source
                      )}{" "}
                      · {row.comparison.edition}
                      <br />
                      {row.comparison.limit}
                      {row.comparison.catalog_url?.startsWith("https://") && (
                        <a
                          href={row.comparison.catalog_url}
                          target="_blank"
                          rel="noreferrer"
                        >
                          {" "}
                          ดูสเปกผู้ผลิต
                        </a>
                      )}
                    </small>
                  )}
                  {row.rate != null && (
                    <small>
                      {money.format(row.rate)} บาท /{" "}
                      {row.unit_label ?? row.unit} ·{" "}
                      {row.supplier ?? "รอแหล่งราคา"}
                    </small>
                  )}
                  {row.rate != null && (
                    <small>
                      {[
                        row.region_label ?? row.region,
                        row.date,
                        row.source_unit
                          ? "หน่วยต้นทาง " +
                            (row.source_unit_label ?? row.source_unit)
                          : "รอยืนยันหน่วยต้นทาง",
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </small>
                  )}
                  {row.vat_label && <small>{row.vat_label}</small>}
                </td>
                <td>{row.amount == null ? "—" : money.format(row.amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

export function EstimateReviewPanel({ runId }: { runId: string }) {
  const [open, setOpen] = useState(false);
  const { data, isError, isLoading, refetch } = useQuery({
    queryKey: ["estimate-review", runId],
    queryFn: () => fetchEstimateReview(runId),
    enabled: open && !!runId,
    retry: false,
  });
  return (
    <section className="estimate-review" aria-label="ประมาณการของแบบ">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? "ซ่อนประมาณการ" : "ดูราคาและงานที่ยังไม่รวม"}
      </button>
      {open && isLoading && <p role="status">กำลังตรวจรายการของแบบรอบนี้…</p>}
      {open && isError && (
        <p role="alert">
          อ่านข้อมูลราคาไม่ได้{" "}
          <button type="button" onClick={() => void refetch()}>
            ลองอีกครั้ง
          </button>
        </p>
      )}
      {open && !isError && data && data.run !== runId && (
        <p role="alert">ข้อมูลเป็นคนละรอบ กรุณาโหลดใหม่</p>
      )}
      {open && !isError && data && data.run === runId && (
        <>
          <p>
            ประมาณการเบื้องต้น · รุ่น {data.edition.slice(0, 16).toUpperCase()}
          </p>
          {data.status === "INCOMPLETE" ? (
            <p role="alert">
              ปริมาณและรายการราคาไม่ครบหรือขัดกัน กรุณาตรวจต้นทางก่อนใช้ยอด
            </p>
          ) : (
            <>
              <strong>{money.format(data.priced_total_thb)} บาท</strong>
              <p>
                เฉพาะ {data.priced_count} รายการที่มีราคา ยังไม่ใช่งบทั้งหลัง
              </p>
              <p>
                ต้นทุน {money.format(data.subtotal_thb)} บาท ·
                มียอดที่รวมภาษีแล้ว {money.format(data.included_thb)} บาท ·
                ภาษีเพิ่ม {money.format(data.vat_thb)} บาท
              </p>
            </>
          )}
          <p>
            รอราคา {data.pending_count} รายการ · จุดที่ต้องตรวจนอกยอด{" "}
            {data.scope_open_count} จุด
          </p>
          <ReviewRows title="งานรอราคา" rows={data.pending} />
          <ReviewRows title="ขอบเขตและข้อยกเว้น" rows={data.scope} />
          <ReviewRows title="รายการที่มีราคา" rows={data.prices} />
          <p>
            ตรวจรุ่นเดียวกันทุกเล่ม การแก้ Excel แยกเล่มไม่ปรับยอดในระบบ
            เมื่อเปลี่ยนราคาให้คำนวณรอบใหม่แล้วออกเอกสารทั้งชุด
          </p>
        </>
      )}
    </section>
  );
}
