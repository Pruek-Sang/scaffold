import { useEffect, useState } from "react";
import {
  fetchSanitaryProduct,
  type SanitaryProduct,
} from "../../services/scaffoldApi";

const labels: Record<string, string> = {
  width_mm: "กว้าง",
  depth_mm: "ลึก",
  height_mm: "สูง",
  rear_mm: "เว้นหลัง",
  soil_from_finished_wall_mm: "ผนังถึงแกนท่อพื้น",
  supply_above_floor_mm: "น้ำเข้าสูงจากพื้น",
  supply_lateral_mm: "น้ำเข้าเยื้องจากแกน",
  body_below_grate_mm: "ลึกใต้ตะแกรง",
  weight_kg: "น้ำหนัก",
};

/** Sizes, sources and open questions of one product. Loaded only when the owner picks it. */
export function SanitaryProductDetails({ code }: { code: string }) {
  const [product, setProduct] = useState<SanitaryProduct>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    fetchSanitaryProduct(code, controller.signal)
      .then(setProduct)
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [code]);
  if (failed)
    return <p role="alert">โหลดข้อมูลรุ่นนี้ไม่ได้ ยังไม่ควรส่งรุ่นนี้</p>;
  if (!product) return <small>กำลังโหลดข้อมูลรุ่น…</small>;
  const { values, sources, gaps, conflicts, reference_price } = product.data;
  return (
    <details open aria-label={"ข้อมูล " + product.model}>
      <summary>{product.name}</summary>
      <ul>
        {Object.entries(labels)
          .filter(([key]) => values[key])
          .map(([key, label]) => {
            const cell = values[key]!;
            const source = cell.source ? sources[cell.source] : undefined;
            return (
              <li key={key}>
                {label} {String(cell.value)}{" "}
                {cell.unit === "mm" ? "มม." : "กก."}{" "}
                {source ? (
                  <a href={source.url} target="_blank" rel="noreferrer">
                    {source.publisher}
                  </a>
                ) : (
                  "ค่าสมมติ"
                )}
              </li>
            );
          })}
      </ul>
      {reference_price && (
        <p>
          ราคาอ้างอิง {reference_price.amount_thb.toLocaleString("th-TH")} บาท ณ{" "}
          {reference_price.read_from_copy_of} ยังไม่อนุมัติ
          {!product.boq_price_is_for_this_model &&
            " และ BOQ ยังใช้ราคาของรุ่นอ้างอิงเดิม"}
        </p>
      )}
      {conflicts.map((text) => (
        <p key={text}>{text}</p>
      ))}
      <small>ยังขาด {gaps.join(" · ")}</small>
    </details>
  );
}
