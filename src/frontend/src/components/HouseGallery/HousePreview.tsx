import {
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Expand,
  ImageOff,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { houseView, orderedViews, type House } from "./catalog";

export function HousePhoto({
  house,
  src,
  alt,
  full = false,
  onReady,
}: {
  house: House;
  src?: string;
  alt?: string;
  full?: boolean;
  onReady?: () => void;
}) {
  const [state, setState] = useState<"loading" | "loaded" | "broken">(
    "loading",
  );
  const imageSrc = src ?? house.image_public_url;
  const imageAlt = alt ?? house.name_th;
  return (
    <span className="house-photo">
      {state !== "broken" && (
        <img
          alt={imageAlt}
          loading={full ? "eager" : "lazy"}
          src={imageSrc}
          onLoad={() => {
            setState("loaded");
            onReady?.();
          }}
          onError={() => setState("broken")}
        />
      )}
      {state === "loading" && <span>กำลังโหลดภาพ…</span>}
      {state === "broken" && (
        <span role="status">
          <ImageOff aria-hidden="true" /> ภาพไม่พร้อมใช้งาน
        </span>
      )}
      {!full && state === "loaded" && (
        <Expand className="house-expand" aria-hidden="true" size={18} />
      )}
    </span>
  );
}

export function HousePreview({
  houses,
  initial,
  owner,
  onChoose,
  onClose,
}: {
  houses: House[];
  initial: number;
  owner?: string;
  onChoose?: (house: House, viewId?: string) => void;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const start = useRef<{ x: number; y: number } | null>(null);
  const [index, setIndex] = useState(initial);
  const [zoom, setZoom] = useState(false);
  const [selectedViewId, setSelectedViewId] = useState<string | undefined>(
    () => houses[initial]?.default_view_id,
  );
  const house = houses[index]!;
  const views = orderedViews(house);
  const activeView = houseView(house, selectedViewId);
  const photoSrc = activeView?.image_public_url ?? house.image_public_url;
  const photoAlt = activeView
    ? `${house.name_th} · มุม ${activeView.view_id} ${activeView.label_th}`
    : house.name_th;
  useEffect(() => {
    const dialog = ref.current!;
    const opener = document.activeElement;
    dialog.showModal();
    return () => {
      dialog.close();
      if (opener instanceof HTMLElement) opener.focus();
    };
  }, []);
  function step(delta: number) {
    setZoom(false);
    setIndex((i) => {
      const next = (i + delta + houses.length) % houses.length;
      setSelectedViewId(houses[next]?.default_view_id);
      return next;
    });
  }
  return (
    <dialog
      ref={ref}
      className="house-preview"
      aria-labelledby="preview-name"
      onCancel={onClose}
      onKeyDown={(e) => {
        if (zoom) return;
        if (e.key === "ArrowRight") step(1);
        if (e.key === "ArrowLeft") step(-1);
      }}
    >
      <div className="house-row">
        <strong id="preview-name" aria-live="polite">
          {house.name_th}
          {activeView
            ? ` · มุม ${activeView.view_id} ${activeView.label_th}`
            : ""}
        </strong>
        <button type="button" aria-label="ปิดภาพ" onClick={onClose}>
          <X />
        </button>
      </div>
      <div
        key={`${house.archetype_id}:${activeView?.view_id ?? "cover"}`}
        className={zoom ? "house-zoom enlarged" : "house-zoom"}
        onTouchStart={(e) => {
          const t = e.touches[0];
          start.current =
            t && e.touches.length === 1 ? { x: t.clientX, y: t.clientY } : null;
        }}
        onTouchEnd={(e) => {
          const t = e.changedTouches[0],
            from = start.current;
          start.current = null;
          if (!t || !from || zoom) return;
          const dx = t.clientX - from.x;
          if (Math.abs(dx) > Math.max(45, Math.abs(t.clientY - from.y)))
            step(dx < 0 ? 1 : -1);
        }}
      >
        <HousePhoto house={house} src={photoSrc} alt={photoAlt} full />
      </div>
      {views.length > 0 && (
        <div
          className="house-views-grid"
          role="group"
          aria-label="มุมภาพทั้งหมดของแบบบ้าน"
        >
          {views.map((view) => {
            const isActive = activeView?.view_id === view.view_id;
            return (
              <button
                key={view.view_id}
                type="button"
                className={
                  isActive ? "house-view-thumb active" : "house-view-thumb"
                }
                data-view-id={view.view_id}
                aria-pressed={isActive}
                onClick={() => {
                  setZoom(false);
                  setSelectedViewId(view.view_id);
                }}
              >
                <img
                  src={view.image_public_url}
                  alt={`มุม ${view.view_id} ${view.label_th}`}
                  loading="lazy"
                />
                <span>
                  {view.view_id} · {view.label_th}
                </span>
              </button>
            );
          })}
        </div>
      )}
      <div className="house-row">
        <button
          type="button"
          aria-label="ภาพก่อนหน้า"
          disabled={houses.length < 2}
          onClick={() => step(-1)}
        >
          <ChevronLeft />
        </button>
        <span>
          {index + 1} / {houses.length}
        </span>
        <button
          type="button"
          aria-label={zoom ? "ย่อภาพ" : "ขยายภาพ"}
          onClick={() => setZoom(!zoom)}
        >
          {zoom ? <ZoomOut /> : <ZoomIn />}
        </button>
        <button
          type="button"
          aria-label="ภาพถัดไป"
          disabled={houses.length < 2}
          onClick={() => step(1)}
        >
          <ChevronRight />
        </button>
        {onChoose && (
          <button
            type="button"
            className="choose-house preview-choose"
            disabled={!owner}
            onClick={() => onChoose(house, activeView?.view_id)}
          >
            เลือกภาพนี้สำหรับ Brief <ArrowRight size={16} aria-hidden="true" />
          </button>
        )}
      </div>
      <small>
        ภาพแนวคิดเท่านั้น · {house.archetype_id}
        {activeView
          ? ` · มุม ${activeView.view_id} (${activeView.label_th}) · ทุกมุมอ้างอิงบ้านหลังเดียวกัน`
          : ""}
      </small>
    </dialog>
  );
}
