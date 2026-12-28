import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import {
  ApiError,
  fetchEstimateReview,
  type EstimateEntry,
  type EstimateReview,
} from "../services/scaffoldApi";
import { OptionalScopePanel } from "./OptionalScopePanel";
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

const regions: Record<string, string> = {
  central_bkk: "ภาคกลางและกรุงเทพฯ",
  north: "ภาคเหนือ",
  northeast: "ภาคอีสาน",
  east: "ภาคตะวันออก",
  west: "ภาคตะวันตก",
  south: "ภาคใต้",
};

function reviewCost(
  row: EstimateEntry,
  region?: string | null,
  supplements?: EstimateReview["supplemental_references"],
) {
  const added =
    !row.regional_reference &&
    row.status === "UNPRICED" &&
    row.amount == null &&
    row.ref
      ? supplements?.[row.ref]
      : undefined;
  const rate = row.regional_reference ?? added;
  if (
    !rate ||
    !rate.code ||
    !["PRELIMINARY", "REFERENCE_ONLY"].includes(rate.status)
  )
    return null;
  if (added && (!rate.edition || rate.status !== "REFERENCE_ONLY")) return null;
  if (added && rate.amount != null) {
    if (
      rate.unit !== row.unit ||
      rate.totals ||
      !Number.isFinite(rate.amount) ||
      rate.amount <= 0
    )
      return null;
    return {
      rate,
      range: money.format(rate.amount),
      area: "ราคาเทียบเฉพาะพื้นที่",
    };
  }
  const keys = region ? [region] : Object.keys(regions);
  const amounts = keys.map((key) => rate.totals?.[key] ?? Number.NaN);
  if (
    keys.some((key) => !Object.hasOwn(regions, key)) ||
    amounts.some((value) => !Number.isFinite(value) || value <= 0)
  )
    return null;
  const low = Math.min(...amounts);
  const high = Math.max(...amounts);
  const range =
    high === low
      ? money.format(low)
      : money.format(low) + "–" + money.format(high);
  return {
    rate,
    range,
    area: "ราคากลาง " + (region ? regions[region] : "6 ภาค"),
  };
}

type PublicBook = NonNullable<EstimateReview["public_comparison"]>;

function SourceRate({
  code,
  rate,
}: {
  code: string;
  rate: PublicBook["rates"][string] | undefined;
}) {
  if (!rate || !Number.isFinite(rate.price) || rate.price <= 0) return null;
  return (
    <small className="estimate-rate">
      {code} · {rate.name}
      <b>
        {money.format(rate.price)} บาท/{rate.unit} · {rate.vat}
      </b>
      {rate.basis === "PACKAGE"
        ? "ราคาเหมารวมติดตั้ง"
        : [
            rate.material != null && "วัสดุ " + money.format(rate.material),
            rate.labor != null && "แรง " + money.format(rate.labor),
            rate.basis === "MATERIAL_ONLY" && "ไม่มีค่าแรง",
            rate.basis === "LABOR_ONLY" && "ไม่มีค่าวัสดุ",
          ]
            .filter(Boolean)
            .join(" · ")}
      <br />
      {rate.note}
      <br />
      {rate.url?.startsWith("https://") ? (
        <a href={rate.url} target="_blank" rel="noreferrer">
          {rate.source}
        </a>
      ) : (
        rate.source
      )}{" "}
      · {rate.date}
    </small>
  );
}

function PublicRates({ book, count }: { book: PublicBook; count: number }) {
  const [query, setQuery] = useState("");
  const rates = Object.entries(book.rates);
  const visible = rates.filter(([key, item]) =>
    [key, item.name, item.source, item.note]
      .join(" ")
      .toLowerCase()
      .includes(query.trim().toLowerCase()),
  );
  return (
    <details>
      <summary>
        ราคาเทียบภาครัฐ · {rates.length} อัตรา · เทียบได้บางส่วนหรือทั้งหมด{" "}
        {Object.keys(book.matches).length}/{count} รายการ
      </summary>
      <p>
        {book.origin === "database" ? "ฐานข้อมูล" : "สำเนาตรวจแฮช"} ·{" "}
        {book.version}
      </p>
      <p>
        ราคาอ้างอิงต่อหน่วยตามต้นทาง แยกจากยอดโครงการและราคากลางหกภาค
        ห้ามบวกราคาแต่ละตัวเลือกเข้าด้วยกัน
      </p>
      {book.rebar_comparison_thb != null && (
        <p>
          เทียบเหล็กเสริมตามเกรดและขนาด{" "}
          {money.format(book.rebar_comparison_thb)} บาท · ราคาต่อตันหาร 1,000
          คูณน้ำหนักสุทธิเป็นกิโลกรัม ยังไม่เผื่อเศษหรือปรับ VAT
        </p>
      )}
      <label>
        ค้นรหัส วัสดุ หรือหน่วยงาน{" "}
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </label>
      <p role="status">พบ {visible.length} อัตรา</p>
      <div
        className="estimate-scroll"
        tabIndex={0}
        role="region"
        aria-label="รายการราคาเทียบภาครัฐ"
      >
        {visible.map(([key, rate]) => (
          <SourceRate key={key} code={key} rate={rate} />
        ))}
      </div>
    </details>
  );
}

function ReviewRows({
  title,
  rows,
  region,
  showRates,
  supplements,
  publicBook,
}: {
  publicBook?: PublicBook;
  title: string;
  rows: EstimateEntry[];
  region?: string | null;
  showRates?: boolean;
  supplements?: EstimateReview["supplemental_references"];
}) {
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
            {rows.map((row, i) => {
              const candidates = publicBook?.matches[row.ref] ?? [];
              const cost = showRates
                ? reviewCost(row, region, supplements)
                : null;
              return (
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
                    {cost && row.status === "UNPRICED"
                      ? "มีราคาเทียบ · รอยืนยันราคาจริง"
                      : (labels[row.status] ?? "รอตรวจที่มา")}
                    {cost && (
                      <small className="estimate-rate">
                        {cost.area} · ไม่รวมในยอด
                        <b>{cost.range} บาท</b>
                        {cost.rate.code} · {cost.rate.note}
                        <br />
                        {cost.rate.source}
                        {cost.rate.edition && (
                          <>
                            <br />
                            ราคาเทียบเพิ่ม · {cost.rate.edition}
                          </>
                        )}
                      </small>
                    )}
                    {publicBook &&
                      row.status === "UNPRICED" &&
                      row.amount == null &&
                      candidates.length > 0 && (
                        <details className="estimate-source">
                          <summary>
                            ดูตัวเทียบภาครัฐต่อหน่วย · ไม่รวมในยอด
                          </summary>
                          {candidates.map((key) => (
                            <SourceRate
                              key={key}
                              code={key}
                              rate={publicBook.rates[key]}
                            />
                          ))}
                        </details>
                      )}
                    {row.reason && (
                      <small>
                        {cost && "เงื่อนไขของยอดเดิม · "}
                        {row.reason}
                      </small>
                    )}
                    {row.comparison && (
                      <details className="estimate-source" open={!cost}>
                        <summary>ดูราคาเทียบย้อนหลัง</summary>
                        <small>
                          ราคาเทียบย้อนหลัง{" "}
                          {money.format(row.comparison.amount)} บาท ·
                          ไม่รวมในยอด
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
                          {row.comparison.catalog_url?.startsWith(
                            "https://",
                          ) && (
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
                      </details>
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
              );
            })}
          </tbody>
        </table>
      </div>
    </details>
  );
}

type BudgetData = NonNullable<EstimateReview["boq_budget"]>;

function Budget({ budget }: { budget: BudgetData }) {
  const missing = budget.unmatched.length;
  const incomplete = missing > 0 || budget.status !== "PROVISIONAL";
  const vat: Record<string, string> = {
    VAT_INCLUDED: "รวม VAT แล้ว",
    VAT_EXCLUDED: "ก่อน VAT",
    ASSUMED_EXCLUDED: "ประมาณเป็นราคาก่อน VAT",
  };
  const units: Record<string, string> = {
    each: "ชิ้น",
    lot: "งาน",
    m2: "ตร.ม.",
    m3: "ลบ.ม.",
    m: "ม.",
    kg: "กก.",
  };
  return (
    <section aria-label="งบประมาณเบื้องต้น">
      <p>
        {incomplete
          ? "ยอดเฉพาะส่วนที่มีอัตรารวมภาษี · INCOMPLETE"
          : "งบประมาณเบื้องต้นรวมภาษี · PROVISIONAL"}
      </p>
      <strong>{money.format(budget.budget_total_thb)} บาท</strong>
      <p>
        ยอดโครงการรวมภาษี {money.format(budget.project_total_thb)} บาท
        บวกงานประมาณเพิ่ม {money.format(budget.subtotal_thb)} บาท และ VAT เพิ่ม{" "}
        {money.format(budget.vat_thb)} บาท
      </p>
      {missing > 0 && (
        <p role="alert">ยังขาดราคา {missing} รายการ · แสดงยอดบางส่วน</p>
      )}
      <ReviewRows
        title="งานประมาณเพิ่มและค่าเผื่อ"
        rows={budget.items.map((item) => ({
          ...item,
          status: "PROVISIONAL",
          unit_label: units[item.unit] ?? item.unit,
          source_unit: units[item.unit] ?? item.unit,
          rate: item.unit_price_thb,
          amount: item.total_price_thb,
          supplier: item.source,
          reason: item.basis,
          book: item.version,
          vat_label: vat[item.vat_basis],
        }))}
      />
      <p>ใช้วางงบเท่านั้น ราคาเทียบด้านล่างไม่ต้องบวกซ้ำ</p>
    </section>
  );
}

/**
 * A lost estimate read, not a refusal. Only these keep the unsent optional-work
 * draft on screen; a 401/403/404 drops it.
 */
function isTransientReadError(error: unknown): boolean {
  if (error instanceof ApiError)
    return error.status >= 500 || [408, 429].includes(error.status);
  // `fetch` reports a lost connection this way.
  return error instanceof TypeError;
}

export function EstimateReviewPanel({
  runId,
  readOnly = false,
  draftsHeld = false,
}: {
  runId: string;
  readOnly?: boolean;
  /** Keep the unsent optional work on screen, locked, while `readOnly` is temporary. */
  draftsHeld?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const { data, error, isError, isLoading, refetch } = useQuery({
    queryKey: ["estimate-review", runId],
    queryFn: () => fetchEstimateReview(runId),
    enabled: open && !!runId,
    retry: false,
  });
  const showRates = data?.status === "PRELIMINARY" && data.run === runId;
  const budget =
    showRates && data.boq_budget?.run === runId && !data.boq_budget.payable
      ? data.boq_budget
      : undefined;
  const publicBook =
    showRates && data.public_comparison?.status === "REFERENCE_ONLY"
      ? data.public_comparison
      : undefined;
  const references = showRates
    ? data.pending.filter((row) =>
        reviewCost(row, data.draft_region, data.supplemental_references),
      ).length
    : 0;
  // A momentary read failure must not unmount OptionalScopePanel, or its unsent
  // edits vanish. Hold the draft for the same run only, locked, until the read
  // succeeds again. `data` is the last good response, so its edition is
  // unchanged here; a new edition only arrives on success and remounts it.
  const estimateDraftHeld =
    isError && isTransientReadError(error) && !!data && data.run === runId;
  const draftLocked = readOnly || estimateDraftHeld;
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
      {(!readOnly || draftsHeld) &&
        (!isError || estimateDraftHeld) &&
        showRates &&
        data.optional_scope?.run_id === runId &&
        data.optional_scope.edition === data.edition && (
          <div hidden={!open}>
            <fieldset
              disabled={draftLocked}
              style={{ border: 0, margin: 0, minWidth: 0, padding: 0 }}
            >
              <OptionalScopePanel
                key={JSON.stringify([
                  data.optional_scope.project_id,
                  data.optional_scope.spec_id,
                  runId,
                  data.edition,
                ])}
                context={data.optional_scope}
                locked={draftLocked}
              />
            </fieldset>
          </div>
        )}
      {open && !isError && data && data.run === runId && (
        <>
          <p>
            ประมาณการเบื้องต้น · รุ่น {data.edition.slice(0, 16).toUpperCase()}
          </p>
          {budget && <Budget budget={budget} />}
          {data.status === "INCOMPLETE" ? (
            <p role="alert">
              ปริมาณและรายการราคาไม่ครบหรือขัดกัน กรุณาตรวจต้นทางก่อนใช้ยอด
            </p>
          ) : (
            <>
              {!budget && (
                <strong>{money.format(data.priced_total_thb)} บาท</strong>
              )}
              <p>
                {budget
                  ? `ในสมุดราคาโครงการ ${data.priced_count} รายการ`
                  : `เฉพาะ ${data.priced_count} รายการที่มีราคา ยังไม่ใช่งบทั้งหลัง`}
              </p>
              <p>
                ต้นทุน {money.format(data.subtotal_thb)} บาท ·
                มียอดที่รวมภาษีแล้ว {money.format(data.included_thb)} บาท ·
                ภาษีเพิ่ม {money.format(data.vat_thb)} บาท
              </p>
            </>
          )}
          {!budget && (
            <p>
              {references > 0
                ? `มีราคาเทียบ ${references} จาก ${data.pending.length} รายการที่ยังไม่รวมในยอด`
                : `รอราคา ${data.pending_count} รายการ`}{" "}
              · จุดที่ต้องตรวจนอกยอด {data.scope_open_count} จุด
            </p>
          )}
          {publicBook && (
            <PublicRates
              key={runId}
              book={publicBook}
              count={data.pending.length}
            />
          )}
          <ReviewRows
            publicBook={publicBook}
            title={
              budget
                ? "งานนอกสมุดราคาโครงการ"
                : references
                  ? "งานที่ยังไม่รวมในยอด"
                  : "งานรอราคา"
            }
            supplements={data.supplemental_references}
            rows={data.pending}
            region={data.draft_region}
            showRates={showRates}
          />
          <ReviewRows
            title="ขอบเขตและข้อยกเว้น"
            rows={data.scope}
            region={data.draft_region}
            showRates={showRates}
          />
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
