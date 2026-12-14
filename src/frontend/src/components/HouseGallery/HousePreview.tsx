import {
  ChevronLeft,
  ChevronRight,
  Expand,
  ImageOff,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { House } from "./catalog";

export function HousePhoto({
  house,
  full = false,
  onReady,
}: {
  house: House;
  full?: boolean;
  onReady?: () => void;
}) {
  const [state, setState] = useState<"loading" | "loaded" | "broken">(
    "loading",
  );
  return (
    <span className="house-photo">
      {state !== "broken" && (
        <img
          alt={house.name_th}
          loading={full ? "eager" : "lazy"}
          src={house.image_public_url}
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
  onClose,
}: {
  houses: House[];
  initial: number;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const start = useRef<{ x: number; y: number } | null>(null);
  const [index, setIndex] = useState(initial);
  const [zoom, setZoom] = useState(false);
  const house = houses[index]!;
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
    setIndex((i) => (i + delta + houses.length) % houses.length);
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
        </strong>
        <button aria-label="ปิดภาพ" onClick={onClose}>
          <X />
        </button>
      </div>
      <div
        key={house.archetype_id}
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
        <HousePhoto house={house} full />
      </div>
      <div className="house-row">
        <button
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
          aria-label={zoom ? "ย่อภาพ" : "ขยายภาพ"}
          onClick={() => setZoom(!zoom)}
        >
          {zoom ? <ZoomOut /> : <ZoomIn />}
        </button>
        <button
          aria-label="ภาพถัดไป"
          disabled={houses.length < 2}
          onClick={() => step(1)}
        >
          <ChevronRight />
        </button>
      </div>
      <small>ภาพแนวคิดเท่านั้น · {house.archetype_id}</small>
    </dialog>
  );
}
