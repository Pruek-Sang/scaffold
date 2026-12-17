import {
  Component,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { Canvas, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { Download, RotateCcw, X } from "lucide-react";
import {
  applyView,
  buildModel,
  disposeModel,
  exportModel,
  resolvePickedElement,
  type Options,
} from "./model";
import { filterSectionHits, type Scene, type WallMode } from "./scene";
import "./viewer.css";

class RenderGuard extends Component<{ children: ReactNode }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? (
      <p role="alert">
        เปิดภาพ 3 มิติไม่ได้ โปรดตรวจ WebGL หรือกลับไปดูแปลน 2 มิติ
      </p>
    ) : (
      this.props.children
    );
  }
}

function Orbit({
  root,
  opts,
  reset,
  pick,
}: {
  root: THREE.Group;
  opts: Options;
  reset: number;
  pick: (id: string) => void;
}) {
  const { camera, gl, invalidate, size } = useThree();
  useLayoutEffect(() => {
    gl.localClippingEnabled = true;
    const box = new THREE.Box3().setFromObject(root);
    const center = box.getCenter(new THREE.Vector3());
    // Fit the bounding sphere into the smaller field of view, including portrait phones.
    const halfAngle = THREE.MathUtils.degToRad(
      (camera as THREE.PerspectiveCamera).fov / 2,
    );
    const angle = Math.atan(
      Math.tan(halfAngle) * Math.min(1, size.width / size.height),
    );
    const distance =
      (box.getBoundingSphere(new THREE.Sphere()).radius * 1.05) /
      Math.sin(angle);
    camera.up.set(0, 0, 1);
    camera.position
      .copy(center)
      .addScaledVector(
        new THREE.Vector3(0.68, -0.85, 0.67).normalize(),
        distance,
      );
    const controls = new OrbitControls(camera, gl.domElement);
    controls.target.copy(center);
    controls.maxPolarAngle = Math.PI * 0.97;
    controls.minDistance = 0.2;
    controls.maxDistance = distance * 5;
    const redraw = () => invalidate();
    controls.addEventListener("change", redraw);
    controls.update();
    invalidate();
    return () => {
      controls.removeEventListener("change", redraw);
      controls.dispose();
    };
  }, [root, camera, gl, invalidate, size.height, size.width, reset]);
  useLayoutEffect(() => {
    applyView(root, opts);
    invalidate();
  }, [root, opts, invalidate]);
  return (
    <primitive
      object={root}
      onClick={(ev: import("@react-three/fiber").ThreeEvent<MouseEvent>) => {
        if (ev.delta > 4) return;
        const hit = ev.intersections.find(
          (h) =>
            h.object.visible &&
            h.object instanceof THREE.Mesh &&
            filterSectionHits([h], h.object.material.clippingPlanes ?? [])
              .length > 0,
        );
        ev.stopPropagation();
        const picked = hit ? resolvePickedElement(hit) : null;
        pick(picked?.id ?? "");
      }}
    />
  );
}

function Plan({ s, id }: { s: Scene; id: string }) {
  const paths = s.layers.xy.filter((r) => r.floor_id === id);
  const fixtures = s.layers.fixtures.filter((f) => f.floor_id === id);
  const walls = s.walls.filter((w) => w.floor_id === id);
  const pts = [
    ...walls.flatMap((w) => [w.start_m, w.end_m]),
    ...paths.flatMap((r) => r.points),
    ...fixtures.map((f) => [f.x_m, f.y_m] as const),
  ];
  if (!pts.length) return null;
  const xs = pts.map((p) => p[0]),
    ys = pts.map((p) => p[1]);
  const x = Math.min(...xs) - 0.6,
    y = Math.min(...ys) - 0.6;
  return (
    <aside className="coord-plan" data-testid="bim-inset">
      <b>แนวท่อ XY · {paths.length} แนว</b>
      <svg
        aria-label="แปลนสุขาภิบาล"
        viewBox={[
          x,
          y,
          Math.max(...xs) - x + 0.6,
          Math.max(...ys) - y + 0.6,
        ].join(" ")}
      >
        {walls.map((w) => (
          <line
            key={w.id}
            x1={w.start_m[0]}
            y1={w.start_m[1]}
            x2={w.end_m[0]}
            y2={w.end_m[1]}
            stroke="#bbcdd3"
            strokeWidth={w.thickness_m}
          />
        ))}
        {paths.map((r) => (
          <polyline
            key={r.id}
            points={r.points.map(([a, b]) => a + "," + b).join(" ")}
            stroke={
              r.system === "supply"
                ? "#1469bd"
                : r.system === "vent"
                  ? "#b46128"
                  : "#007965"
            }
            strokeWidth=".095"
            fill="none"
          />
        ))}
        {fixtures.map((f) => (
          <circle
            key={f.id}
            cx={f.x_m}
            cy={f.y_m}
            r=".155"
            stroke="#113d55"
            strokeWidth=".075"
            fill="white"
          />
        ))}
      </svg>
      <small>สุขภัณฑ์ {fixtures.length} จุด · ผังประสานงาน</small>
    </aside>
  );
}
const walls: [WallMode, string][] = [
  ["up", "เต็ม"],
  ["cutaway", "ตัดชั้น"],
  ["down", "ซ่อน"],
  ["translucent", "โปร่ง"],
];
export default function Viewer({
  scene: s,
  onClose,
}: {
  scene: Scene;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const root = useMemo(() => buildModel(s), [s]);
  const bounds = useMemo(() => new THREE.Box3().setFromObject(root), [root]);
  const [floor, setFloor] = useState(s.storeys[0]!);
  const [wall, setWall] = useState<WallMode>("up");
  const [cut, setCut] = useState((bounds.min.x + bounds.max.x) / 2);
  const [section, setSection] = useState(false);
  const [layers, set] = useState({
    roof: true,
    power: false,
    lighting: false,
    sanitary: false,
  });
  const [selected, pick] = useState("");
  const [reset, setReset] = useState(0);
  const [progress, setProgress] = useState("");
  useEffect(() => {
    const el = dialog.current!;
    el.showModal();
    return () => {
      el.close();
      disposeModel(root);
    };
  }, [root]);
  const pending = [...s.layers.power, ...s.layers.lighting].filter(
    (d) => d.z_m == null,
  ).length;
  const opts = useMemo(
    () => ({ ...layers, wall, section, cut, level: floor.elevation_m }),
    [layers, wall, section, cut, floor],
  );
  return (
    <dialog
      className="bim-dialog"
      aria-label="ตรวจแบบ 3 มิติ"
      ref={dialog}
      onCancel={onClose}
    >
      <div className="bim-layout">
        <header>
          <strong>แบบประสานงาน 3 มิติ</strong>
          <small>
            RUN · {s.lineage.design_run_id.slice(0, 8).toUpperCase()}
          </small>
          <button
            aria-label="กลับมุมเริ่มต้น"
            onClick={() => {
              setReset(reset + 1);
              pick("");
            }}
          >
            <RotateCcw size={16} />
          </button>
          <button
            className="bim-export"
            disabled={progress === "กำลังส่งออก"}
            onClick={async () => {
              setProgress("กำลังส่งออก");
              try {
                await exportModel(s);
                setProgress("");
              } catch {
                setProgress("ส่งออกไม่สำเร็จ");
              }
            }}
          >
            <Download size={16} /> ส่งออก GLB เต็มแบบ
          </button>
          <button aria-label="ปิดภาพ 3 มิติ" onClick={onClose}>
            <X size={18} />
          </button>
        </header>
        <div className="bim-stage" data-testid="bim-stage">
          <RenderGuard>
            <Canvas
              frameloop="demand"
              dpr={[1, 2]}
              gl={{ antialias: true }}
              camera={{ fov: 40, near: 0.03, far: 2000 }}
            >
              <hemisphereLight
                args={["#ffffff", "#b6c6d6", 1.95]}
                position={[0, 0, 10]}
              />
              <directionalLight position={[10, -12, 18]} intensity={2.1} />
              <Orbit root={root} opts={opts} reset={reset} pick={pick} />
            </Canvas>
          </RenderGuard>
          <div className="bim-note">
            {selected || "ลากเพื่อหมุน · เลื่อนเพื่อซูม · คลิกเพื่อดูชิ้นส่วน"}
          </div>
          {layers.sanitary && <Plan s={s} id={floor.id} />}
        </div>
        <aside className="bim-tools">
          <h3>ผนังและชั้น</h3>
          <div className="wall-buttons">
            {walls.map(([v, label]) => (
              <button
                key={v}
                data-mode={v}
                aria-pressed={wall === v}
                onClick={() => {
                  setWall(v);
                  set({ ...layers, roof: v === "up" });
                }}
              >
                {label}
              </button>
            ))}
          </div>
          <select
            aria-label="ชั้นสำหรับตัดและแปลน"
            value={floor.id}
            onChange={(e) =>
              setFloor(s.storeys.find((f) => f.id === e.target.value)!)
            }
          >
            {s.storeys.map((f) => (
              <option key={f.id} value={f.id}>
                ชั้น {f.floor_number} · {f.elevation_m.toFixed(2)} ม.
              </option>
            ))}
          </select>
          <label>
            <input
              type="checkbox"
              checked={section}
              onChange={() => setSection(!section)}
            />
            ตัดแนว X <small>{cut.toFixed(2)} ม.</small>
          </label>
          <input
            aria-label="ตำแหน่งตัด"
            type="range"
            min={bounds.min.x}
            max={bounds.max.x}
            step=".01"
            value={cut}
            disabled={!section}
            onChange={(e) => setCut(Number(e.target.value))}
          />
          <h3>ชั้นข้อมูล · X-Ray</h3>
          {(["roof", "power", "lighting", "sanitary"] as const).map((k, i) => (
            <label key={k}>
              <input
                data-layer={k}
                type="checkbox"
                checked={layers[k]}
                onChange={() => set({ ...layers, [k]: !layers[k] })}
              />
              <i
                style={{
                  background: ["#405e76", "#ed3b41", "#ffcd28", "#00b5d9"][i],
                }}
              />
              {["หลังคา", "ไฟฟ้ากำลัง", "แสงสว่าง", "สุขาภิบาล"][i]}
            </label>
          ))}
          <div className="bim-warning">
            <b>แบบร่าง · ยังไม่ใช้ก่อสร้าง</b>
            <div>จุดท่อขาด Z {s.layers.missing_z} จุด</div>
            <div>
              ท่อ XYZ {s.layers.xyz.length} · ผัง XY {s.layers.xy.length} แนว
            </div>
            <div>แนวดิ่งเชิงผัง {s.layers.schematic_ids.length} แนว</div>
            <div>ไฟฟ้ารอระดับ {pending} จุด</div>
            <small>
              แสดงตำแหน่งไฟฟ้าเป็นสัญลักษณ์
              ท่อที่ขาดระดับแสดงเฉพาะในผังและไม่รวมใน GLB
            </small>
          </div>
          <div role="status">{progress}</div>
        </aside>
      </div>
    </dialog>
  );
}
