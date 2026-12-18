import { useState } from "react";
import { useAuthStore } from "../../stores/authStore";
import { useHouseCatalog } from "./catalog";
import { houseDraftKey, resolveHouseDraft, storeHouse } from "./draft";
import "./houseDraft.css";

export function HouseDraft({ projectId }: { projectId: string }) {
  const user = useAuthStore((state) => state.user?.id);
  if (!user) return null;
  const draftKey = houseDraftKey(user, projectId);
  return <SavedHouse key={draftKey} draftKey={draftKey} />;
}

function SavedHouse({ draftKey }: { draftKey: string }) {
  const [raw, setRaw] = useState(() => {
    try {
      return sessionStorage.getItem(draftKey);
    } catch {
      return null;
    }
  });
  if (raw === null) return null;
  return <Reference draftKey={draftKey} raw={raw} onChange={setRaw} />;
}

function Reference({
  draftKey,
  raw,
  onChange,
}: {
  draftKey: string;
  raw: string;
  onChange: (value: string | null) => void;
}) {
  const catalog = useHouseCatalog();
  const [error, setError] = useState("");
  const [broken, setBroken] = useState("");
  const resolved =
    catalog.data && !catalog.isError
      ? resolveHouseDraft(raw, catalog.data)
      : undefined;
  const house = resolved?.house;
  const view = resolved?.view;
  const imageKey = house
    ? `${house.archetype_id}:${view?.view_id ?? "cover"}`
    : "";
  const imageSrc = view?.image_public_url ?? house?.image_public_url ?? "";
  const imageAlt =
    house && view
      ? `${house.name_th} · มุม ${view.view_id} ${view.label_th}`
      : (house?.name_th ?? "");
  function change(id: string) {
    const next = catalog.data?.archetypes.find(
      (item) => item.archetype_id === id,
    );
    if (id && !next) return;
    try {
      onChange(storeHouse(draftKey, next ?? null, next?.default_view_id));
      setBroken("");
      setError("");
    } catch {
      setError("บันทึกภาพในแท็บนี้ไม่ได้");
    }
  }
  function changeView(viewId: string) {
    if (!house) return;
    try {
      onChange(storeHouse(draftKey, house, viewId));
      setBroken("");
      setError("");
    } catch {
      setError("บันทึกมุมภาพในแท็บนี้ไม่ได้");
    }
  }
  return (
    <div className="house-draft" aria-label="ภาพแนวคิดในร่าง" role="group">
      {house && broken !== imageKey && (
        <img
          key={imageKey}
          src={imageSrc}
          alt={imageAlt}
          onError={() => setBroken(imageKey)}
        />
      )}
      <div>
        <strong>
          ภาพแนวคิดเท่านั้น{" "}
          {house &&
            `· ${house.archetype_id} · v${house.version}${
              view ? ` · มุม ${view.view_id} ${view.label_th}` : ""
            }`}
        </strong>
        {house && <small>{house.visual_reference_status}</small>}
        {catalog.isPending ? (
          <span role="status">กำลังตรวจรุ่นภาพ…</span>
        ) : !house ? (
          <span role="alert">ไม่พบภาพหรือรุ่นคลังไม่ตรงกับร่าง</span>
        ) : (
          broken === imageKey && <span role="alert">ภาพไม่พร้อมใช้งาน</span>
        )}
        {catalog.data && !catalog.isError && (
          <select
            aria-label="เปลี่ยนภาพแนวคิด"
            value={house?.archetype_id ?? ""}
            onChange={(e) => change(e.target.value)}
          >
            <option disabled value="">
              เลือกภาพใหม่
            </option>
            {catalog.data.archetypes.map((item) => (
              <option key={item.archetype_id} value={item.archetype_id}>
                {item.name_th}
              </option>
            ))}
          </select>
        )}
        {house?.views?.length ? (
          <select
            aria-label="เปลี่ยนมุมภาพอ้างอิง"
            value={view?.view_id ?? house.default_view_id ?? ""}
            onChange={(e) => changeView(e.target.value)}
          >
            {[...house.views]
              .sort((a, b) => a.order_number - b.order_number)
              .map((item) => (
                <option key={item.view_id} value={item.view_id}>
                  มุม {item.view_id} · {item.label_th}
                </option>
              ))}
          </select>
        ) : null}
        {error && <span role="alert">{error}</span>}
      </div>
      <button type="button" onClick={() => change("")}>
        ล้างภาพ
      </button>
    </div>
  );
}
