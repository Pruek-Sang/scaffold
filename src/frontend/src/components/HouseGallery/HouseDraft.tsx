import { useState } from "react";
import { useAuthStore } from "../../stores/authStore";
import { useHouseCatalog } from "./catalog";
import { houseDraftKey, resolveHouse, storeHouse } from "./draft";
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
  const house =
    catalog.data && !catalog.isError
      ? resolveHouse(raw, catalog.data)
      : undefined;
  function change(id: string) {
    const next = catalog.data?.archetypes.find(
      (item) => item.archetype_id === id,
    );
    if (id && !next) return;
    try {
      onChange(storeHouse(draftKey, next ?? null));
      setBroken("");
      setError("");
    } catch {
      setError("บันทึกภาพในแท็บนี้ไม่ได้");
    }
  }
  return (
    <div className="house-draft" aria-label="ภาพแนวคิดในร่าง" role="group">
      {house && broken !== house.archetype_id && (
        <img
          key={house.archetype_id}
          src={house.image_public_url}
          alt={house.name_th}
          onError={() => setBroken(house.archetype_id)}
        />
      )}
      <div>
        <strong>
          ภาพแนวคิดเท่านั้น{" "}
          {house && `· ${house.archetype_id} · v${house.version}`}
        </strong>
        {house && <small>{house.visual_reference_status}</small>}
        {catalog.isPending ? (
          <span role="status">กำลังตรวจรุ่นภาพ…</span>
        ) : !house ? (
          <span role="alert">ไม่พบภาพหรือรุ่นคลังไม่ตรงกับร่าง</span>
        ) : (
          broken === house.archetype_id && (
            <span role="alert">ภาพไม่พร้อมใช้งาน</span>
          )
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
        {error && <span role="alert">{error}</span>}
      </div>
      <button type="button" onClick={() => change("")}>
        ล้างภาพ
      </button>
    </div>
  );
}
