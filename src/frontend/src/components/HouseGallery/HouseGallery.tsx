import {
  ArrowLeft,
  ArrowRight,
  Bath,
  BedDouble,
  CarFront,
  Moon,
  SlidersHorizontal,
  Sun,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  Link,
  useLocation,
  useNavigate,
  useSearchParams,
} from "react-router-dom";
import { useAuthStore } from "../../stores/authStore";
import { ProjectPickerPage } from "../ProjectPickerPage";
import { houseDraftKey, storeHouse } from "./draft";
import {
  filters,
  houseView,
  matches,
  roof,
  useHouseCatalog,
  type House,
} from "./catalog";
import { HousePhoto, HousePreview } from "./HousePreview";
import "./houseGallery.css";

const themeKey = "scaffold.gallery.theme";

function savedTheme() {
  try {
    return localStorage.getItem(themeKey) === "night" ? "night" : "day";
  } catch {
    return "day";
  }
}

export default function HouseGallery() {
  const { state } = useLocation();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [preference, setPreference] = useState(savedTheme);
  const requested = params.get("theme");
  const theme =
    requested === "night" || requested === "day" ? requested : preference;
  const day = theme === "day";
  function toggleTheme() {
    const next = day ? "night" : "day";
    setPreference(next);
    try {
      localStorage.setItem(themeKey, next);
    } catch {
      /* Private mode can still use the URL. */
    }
    const url = new URLSearchParams(params);
    url.set("theme", next);
    setParams(url, { replace: true, state, preventScrollReset: true });
  }
  const catalog = useHouseCatalog();
  const session = useAuthStore((state) => state.session);
  return (
    <main className="house-gallery" data-theme={theme}>
      <header>
        <button
          type="button"
          onClick={() => {
            if (state?.fromWorkspace === true) navigate(-1);
            else navigate("/", { replace: true });
          }}
        >
          <ArrowLeft aria-hidden="true" size={18} /> ย้อนกลับ
        </button>
        <b>SCAFFOLD</b>
        <button
          className="house-theme"
          aria-label={day ? "Night CAD" : "Day Light"}
          onClick={toggleTheme}
        >
          {day ? <Moon size={18} /> : <Sun size={18} />}
          <span>{day ? "Night CAD" : "Day Light"}</span>
        </button>
        <Link to="/brief">
          ข้ามไป Brief <ArrowRight aria-hidden="true" size={18} />
        </Link>
      </header>
      <section className="house-collection">
        <h1>คลังแบบบ้าน</h1>
        <p>
          ภาพแนวคิดเท่านั้น · ขนาดและพื้นที่เป็นค่าเบื้องต้น
          ต้องตรวจผังจริงก่อนใช้
        </p>
        {catalog.isPending ? (
          <p role="status">กำลังโหลดคลังแบบบ้าน…</p>
        ) : catalog.isError ? (
          <div role="alert">
            เปิดคลังไม่ได้ กรุณาตรวจรุ่นและการเชื่อมต่อ{" "}
            <button onClick={() => void catalog.refetch()}>ลองใหม่</button>
          </div>
        ) : (
          <Collection key={session} houses={catalog.data.archetypes} />
        )}
      </section>
    </main>
  );
}

function Collection({ houses }: { houses: House[] }) {
  const [selected, setSelected] = useState<{
    house: House;
    viewId?: string;
  } | null>(null);
  const [ready, setReady] = useState<Set<string>>(() => new Set());
  const owner = useAuthStore((state) => state.user?.id);
  const [choices, setChoices] = useState<Record<string, string>>({});
  const [preview, setPreview] = useState<number | null>(null);
  const [expanded, setExpanded] = useState(false);
  const results = houses.filter((h) => matches(h, choices));
  const count = Object.values(choices).filter(Boolean).length;
  return (
    <>
      <div className="house-row house-summary">
        <button
          aria-expanded={expanded}
          aria-controls="house-filters"
          onClick={() => setExpanded(!expanded)}
        >
          <SlidersHorizontal aria-hidden="true" size={17} /> ตัวกรอง{" "}
          {count ? `(${count})` : ""}
        </button>
        {count > 0 && (
          <button onClick={() => setChoices({})}>ล้างตัวกรอง</button>
        )}
        <span role="status">
          {results.length} จาก {houses.length} แบบ
        </span>
      </div>
      <div id="house-filters" hidden={!expanded}>
        {filters.map(({ label, read }) => (
          <label key={label}>
            {label}
            <select
              value={choices[label] ?? ""}
              onChange={(e) =>
                setChoices({ ...choices, [label]: e.target.value })
              }
            >
              <option value="">ทั้งหมด</option>
              {Array.from(new Set(houses.map((h) => read(h))))
                .sort((a, b) =>
                  String(a).localeCompare(String(b), "th", { numeric: true }),
                )
                .map((v) => (
                  <option key={v} value={v}>
                    {v}
                  </option>
                ))}
            </select>
          </label>
        ))}
        <label>
          งบประมาณ
          <select disabled>
            <option>ยังไม่มีฐานราคา</option>
          </select>
        </label>
      </div>
      {!results.length && (
        <p>ไม่พบแบบบ้านที่ตรงกับตัวกรอง ลองลดเงื่อนไขการค้นหา</p>
      )}
      <div className="house-grid">
        {results.map((house, i) => {
          const specs = house.inferred_engineering_defaults;
          const lot = specs.min_lot_m;
          return (
            <article key={house.archetype_id} data-house={house.archetype_id}>
              <button
                className="house-open"
                aria-label={`ดูภาพ ${house.name_th}`}
                onClick={() => setPreview(i)}
              >
                <HousePhoto
                  house={house}
                  onReady={() =>
                    setReady((prev) => new Set(prev).add(house.archetype_id))
                  }
                />
              </button>
              <div className="house-info">
                <div className="house-row">
                  <small>{house.archetype_id}</small>
                  <span>หลังคา{roof(house)}</span>
                </div>
                <h2>{house.name_th}</h2>
                <div className="house-specs">
                  <span>
                    <BedDouble aria-hidden="true" size={17} />
                    {specs.bedrooms} ห้องนอน
                  </span>
                  <span>
                    <Bath aria-hidden="true" size={17} />
                    {specs.bathrooms} ห้องน้ำ
                  </span>
                  <span>
                    <CarFront aria-hidden="true" size={17} />
                    {specs.parking_count} คัน
                  </span>
                </div>
                <p>
                  ที่ดินขั้นต่ำ {lot.width} × {lot.depth} ม. ({lot.area_sqw}{" "}
                  ตร.ว.)
                </p>
                <p>พื้นที่เป้าหมาย {specs.target_usable_area_m2} ตร.ม.</p>
                {house.views?.length ? (
                  <p className="house-views-note">
                    ชุดภาพอ้างอิง {house.views.length} มุม ·
                    คลิกภาพเพื่อเลือกมุม
                  </p>
                ) : null}
                <small className="house-warning">
                  {house.area_review.status.startsWith("EXCEEDS_")
                    ? "พื้นที่เป้าหมายเกินกรอบเบื้องต้น"
                    : "รอตรวจพื้นที่จากผัง"}
                </small>
                <button
                  className="choose-house"
                  disabled={!owner || !ready.has(house.archetype_id)}
                  onClick={() =>
                    setSelected({ house, viewId: house.default_view_id })
                  }
                >
                  เลือกภาพนี้สำหรับ Brief{" "}
                  <ArrowRight size={16} aria-hidden="true" />
                </button>
              </div>
            </article>
          );
        })}
      </div>
      {selected && owner && (
        <ChooseProject
          owner={owner}
          house={selected.house}
          selectedViewId={selected.viewId}
          onClose={() => setSelected(null)}
        />
      )}
      {preview !== null && (
        <HousePreview
          houses={results}
          initial={preview}
          owner={owner}
          onChoose={(house, viewId) => {
            setPreview(null);
            setSelected({ house, viewId });
          }}
          onClose={() => setPreview(null)}
        />
      )}
    </>
  );
}

function ChooseProject({
  owner,
  house,
  selectedViewId,
  onClose,
}: {
  owner: string;
  house: House;
  selectedViewId?: string;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const session = useAuthStore((state) => state.session);
  const navigate = useNavigate();
  const [unsavedProject, setUnsavedProject] = useState("");
  const activeView = houseView(house, selectedViewId);
  useEffect(() => {
    const el = dialog.current!;
    const opener = document.activeElement;
    el.showModal();
    return () => {
      el.close();
      if (opener instanceof HTMLElement) opener.focus();
    };
  }, []);
  function choose(projectId: string) {
    const current = useAuthStore.getState();
    if (
      !dialog.current?.open ||
      current.session !== session ||
      current.user?.id !== owner
    )
      return;
    try {
      storeHouse(
        houseDraftKey(owner, projectId),
        house,
        activeView?.view_id ?? selectedViewId,
      );
    } catch {
      setUnsavedProject(projectId);
      return;
    }
    navigate(`/projects/${encodeURIComponent(projectId)}/brief`);
  }
  return (
    <dialog
      className="house-choose"
      ref={dialog}
      onCancel={onClose}
      aria-labelledby="selected-house"
    >
      <div className="house-row">
        <strong id="selected-house">
          {house.archetype_id} · ภาพแนวคิดเท่านั้น
        </strong>
        <button onClick={onClose}>กลับไปเลือกภาพ</button>
      </div>
      <p>
        {house.name_th} · <small>{house.visual_reference_status}</small>
      </p>
      {activeView && (
        <p>
          มุมที่เลือก: {activeView.view_id} · {activeView.label_th} (อ้างอิงบ้าน{" "}
          {house.archetype_id} หลังเดียวกัน)
        </p>
      )}
      <p>เลือกโปรเจกต์เพื่อเก็บภาพในร่างของแท็บนี้ ข้อความ Brief จะคงเดิม</p>
      {unsavedProject ? (
        <div>
          <p role="alert">
            บันทึกภาพในแท็บนี้ไม่ได้ โปรเจกต์ยังอยู่และเปิด Brief ได้ตามปกติ
          </p>
          <Link to={`/projects/${encodeURIComponent(unsavedProject)}/brief`}>
            ไป Brief โดยไม่แนบภาพ
          </Link>
        </div>
      ) : (
        <ProjectPickerPage target="brief" accountId={owner} onChoose={choose} />
      )}
    </dialog>
  );
}
