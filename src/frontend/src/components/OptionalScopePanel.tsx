import { useMutation } from "@tanstack/react-query";
import { useLayoutEffect, useRef, useState } from "react";
import {
  downloadOptionalBoq,
  type OptionalContext,
} from "../services/scaffoldApi";
import {
  importOptions,
  newOption,
  reviewOptions,
  scenario,
  type OptionRow,
  type ScopeReview,
} from "../services/optionalScope";
import { downloadBlob } from "./documentsCatalog";
import "./OptionalScopePanel.css";

const money = new Intl.NumberFormat("th-TH", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const solarLabels: Record<string, string> = {
  ready: "เตรียมระบบ",
  installed: "ติดตั้ง",
  none: "ไม่มี",
};
const evLabels: Record<string, string> = { yes: "มีในแบบแล้ว", no: "ไม่มี" };

function Summary({ result }: { result: ScopeReview }) {
  const gaps = result.rows.filter(
    (x) => x.status === "UNPRICED" || x.status === "REVIEW",
  );
  return (
    <section role="status" className="scope-total">
      <p>
        ฐานเดิมรวมภาษี {money.format(result.base_total_thb)} บาท · เพิ่มก่อน VAT{" "}
        {money.format(result.additional_before_vat_thb)} บาท · VAT เพิ่ม{" "}
        {money.format(result.additional_vat_thb)} บาท
      </p>
      <p>
        {result.status === "INCOMPLETE"
          ? "ยอดบางส่วนรวมภาษี"
          : "งบประมาณรวมภาษี"}
        <strong>{money.format(result.combined_total_thb)} บาท</strong>
      </p>
      {gaps.length > 0 && (
        <p>
          ยังไม่รวม {gaps.map((r) => r.label).join(" · ")}{" "}
          ตรวจเหตุผลรายหมวดด้านบน
        </p>
      )}
      <p>ใช้วางงบเบื้องต้นเท่านั้น · รอวิศวกรตรวจแบบ</p>
    </section>
  );
}

function ScopeFields({
  row,
  scope,
  change,
}: {
  row: OptionRow;
  scope: OptionalContext["scopes"][number];
  change: (next: OptionRow) => void;
}) {
  function update(next: Partial<OptionRow>) {
    change({ ...row, checked: false, ...next });
  }
  const whole = scope.unit !== "ม." && scope.unit !== "ตร.ม.";
  return (
    <div className="scope-fields">
      <p>{scope.hint}</p>
      {row.code === "PV" && (
        <label>
          ขอบเขตโซลาร์
          <select
            value={row.pv_stage ?? ""}
            onChange={(e) =>
              update({
                pv_stage: (e.target.value as OptionRow["pv_stage"]) || null,
              })
            }
          >
            <option value="">เลือกขอบเขต</option>
            <option value="ready">เตรียมท่อและพื้นที่ตู้</option>
            <option value="installed">ติดตั้งเฉพาะส่วนที่เพิ่ม</option>
          </select>
        </label>
      )}
      <label>
        รหัสงานหรือตำแหน่ง
        <input
          maxLength={512}
          value={row.refs}
          placeholder="เช่น R1, R2"
          onChange={(e) => update({ refs: e.target.value })}
        />
      </label>
      <label>
        รายละเอียดงานที่เพิ่ม
        <input
          maxLength={280}
          value={row.detail}
          onChange={(e) => update({ detail: e.target.value })}
        />
      </label>
      <label>
        ปริมาณสุทธิ ({scope.unit})
        <input
          type="number"
          min={whole ? 1 : 0.001}
          max="999999"
          step={whole ? 1 : 0.001}
          value={row.quantity ?? ""}
          onChange={(e) => update({ quantity: e.target.value || null })}
        />
      </label>
      <label>
        บาทต่อ{scope.unit} ก่อน VAT
        <input
          type="number"
          min="0.01"
          max="99999999.99"
          step="0.01"
          placeholder="รอราคา"
          value={row.rate ?? ""}
          onChange={(e) => update({ rate: e.target.value || null })}
        />
      </label>
      <label>
        ที่มาและวันที่ของราคา
        <input
          maxLength={200}
          value={row.source}
          onChange={(e) => update({ source: e.target.value })}
        />
      </label>
      <label className="scope-check">
        <input
          type="checkbox"
          checked={row.checked}
          onChange={(e) => update({ checked: e.target.checked })}
        />
        หักงานเดิมและงานที่คิดในหมวดอื่นแล้ว
      </label>
    </div>
  );
}

export function OptionalScopePanel({
  context,
  locked,
}: {
  context: OptionalContext;
  locked: boolean;
}) {
  const [rows, setRows] = useState<OptionRow[]>(() =>
    context.scopes.map((s) => newOption(s.code)),
  );
  const [fileNotice, setFileNotice] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const calculate = useMutation({
    mutationFn: (draft: OptionRow[]) => reviewOptions(context, draft),
  });
  const download = useMutation({
    mutationFn: (draft: OptionRow[]) =>
      downloadOptionalBoq(context.run_id, scenario(context, draft)),
  });
  const load = useMutation({
    mutationFn: async (file: File) => {
      if (file.size > 100000) throw new Error("size");
      return importOptions(await file.text(), context);
    },
  });
  // A temporary read failure locks the form without unmounting it. Detach
  // outstanding requests and their per-call callbacks before the next paint.
  // Even if the same edition returns, only the user's draft should survive.
  const resetReview = calculate.reset;
  const resetDownload = download.reset;
  const resetImport = load.reset;
  useLayoutEffect(() => {
    if (locked) return;
    return () => {
      resetReview();
      resetDownload();
      resetImport();
    };
  }, [locked, resetReview, resetDownload, resetImport]);
  const busy = calculate.isPending || download.isPending || load.isPending;
  const selected = rows.filter((r) => r.decision === "ADD").length;
  function change(next: OptionRow) {
    calculate.reset();
    download.reset();
    load.reset();
    setFileNotice("");
    setRows((prev) => prev.map((row) => (row.code === next.code ? next : row)));
  }
  return (
    <details className="scope-editor">
      <summary>
        งานเพิ่มและงานนอกบ้าน · เลือก {selected}/{rows.length} หมวด
      </summary>
      <p>
        เทียบกับ BOQ รุ่น {context.edition.slice(0, 12).toUpperCase()} · โซลาร์{" "}
        {solarLabels[context.solar] ?? "รอตรวจ"} · EV{" "}
        {evLabels[context.ev] ?? "รอตรวจ"}
      </p>
      <p>
        กรอกเฉพาะส่วนเพิ่ม ใช้รหัสเดียวกันเมื่อเป็นงานร่วม
        คั่นหลายรหัสด้วยจุลภาค บันทึก JSON ก่อนเปลี่ยนรุ่นหรือปิดหน้า
        ยอดจำลองแยกจากแบบเดิม
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!busy) calculate.mutate(rows);
        }}
        aria-busy={busy}
      >
        {context.scopes.map((scope, i) => {
          const row = rows[i];
          if (!row) return null;
          const result = calculate.data?.rows[i];
          return (
            <fieldset key={scope.code} aria-label={scope.label} disabled={busy}>
              <div className="scope-line">
                <label>
                  {scope.label}
                  <select
                    value={row.decision}
                    onChange={(e) =>
                      change({
                        ...newOption(row.code),
                        decision: e.target.value as OptionRow["decision"],
                      })
                    }
                  >
                    <option value="PENDING">รอตัดสินใจ</option>
                    <option value="SKIP">ไม่เพิ่ม</option>
                    <option value="ADD">เลือกเพิ่ม</option>
                  </select>
                </label>
                {result && row.decision === "ADD" && (
                  <span>
                    {result.amount_thb !== null && (
                      <b>{money.format(result.amount_thb)} บาท · </b>
                    )}
                    {result.reason}
                  </span>
                )}
              </div>
              {row.decision === "ADD" && (
                <ScopeFields row={row} scope={scope} change={change} />
              )}
            </fieldset>
          );
        })}
        {calculate.data && <Summary result={calculate.data} />}
        <div className="scope-actions">
          <button disabled={busy} type="submit">
            {calculate.isPending ? "กำลังตรวจ BOQ…" : "เทียบยอดกับ BOQ"}
          </button>
          <button
            type="button"
            disabled={busy || !calculate.data}
            onClick={() =>
              download.mutate(rows, {
                onSuccess: (f) => downloadBlob(f.blob, f.filename),
              })
            }
          >
            ดาวน์โหลด Excel
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              downloadBlob(
                new Blob([JSON.stringify(scenario(context, rows), null, 2)], {
                  type: "application/json",
                }),
                `งานเพิ่ม-${context.run_id}.json`,
              )
            }
          >
            บันทึก JSON
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => input.current?.click()}
          >
            เปิด JSON รุ่นนี้
          </button>
          <input
            hidden
            type="file"
            accept=".json,application/json"
            ref={input}
            onChange={(event) => {
              const file = event.target.files?.[0];
              event.target.value = "";
              if (!file || locked || busy) return;
              setFileNotice("");
              load.mutate(file, {
                onSuccess: (next) => {
                  calculate.reset();
                  download.reset();
                  setRows(next);
                  setFileNotice(
                    "เปิดข้อมูลแล้ว กรุณาตรวจงานซ้ำรายหมวดก่อนเทียบยอด",
                  );
                },
              });
            }}
          />
        </div>
        {fileNotice && <p role="status">{fileNotice}</p>}
        {calculate.isError && (
          <p role="alert">
            เทียบยอดไม่ได้ ตรวจปริมาณและราคา หรือโหลด BOQ รุ่นนี้ใหม่
          </p>
        )}
        {download.isError && (
          <p role="alert">ดาวน์โหลดไม่สำเร็จ กรุณาตรวจรุ่นแล้วลองอีกครั้ง</p>
        )}
        {load.isError && (
          <p role="alert">
            เปิดไม่ได้ กรุณาเลือกไฟล์งานเพิ่มที่บันทึกจาก BOQ รุ่นนี้
          </p>
        )}
      </form>
    </details>
  );
}
