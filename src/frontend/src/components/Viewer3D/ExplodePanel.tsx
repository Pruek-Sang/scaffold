import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type RefObject,
} from "react";
import { useFrame, useThree, type ThreeEvent } from "@react-three/fiber";
import * as THREE from "three";
import { Camera, Shrink } from "lucide-react";
import { views, type View } from "./camera";
import {
  applyExplode,
  buildExploded,
  buildHighlight,
  disposeExploded,
  explodeModes,
  explodedBox,
  findPart,
  groupNames,
  isShown,
  layoutLabels,
  partGroups,
  structureGroups,
  systemGroups,
  type ExplodedModel,
  type ExplodeMode,
  type ExplodeState,
  type Part,
  type PartGroup,
  type PlacedLabel,
} from "./explode";
import { resolvePickedElement, type PickedElement } from "./model";
import {
  groupQuantities,
  partQuantities,
  printQuantities,
  unplacedLines,
} from "./quantities";
import {
  describeFixture,
  describePart,
  describePipe,
  filterSectionHits,
  type Scene,
  type WallMode,
} from "./scene";

export const tones = {
  bright: {
    label: "สว่าง",
    sky: ["#f3f7ff", "#e8d9c7", 1.42] as [string, string, number],
    sun: "#fff1dd",
    power: 2.6,
  },
  warm: {
    label: "อุ่น",
    sky: ["#fff0dc", "#e6cba8", 1.3] as [string, string, number],
    sun: "#ffd39a",
    power: 2.6,
  },
  dark: {
    label: "เข้ม",
    sky: ["#dfe8f2", "#a99c8d", 0.7] as [string, string, number],
    sun: "#fff1dd",
    power: 1.9,
  },
};
export type Tone = keyof typeof tones;

interface LabelRow {
  key: string;
  title: string;
  detail: string;
  group: PartGroup;
  floor: string;
  centres: THREE.Vector3[];
}
export interface ExplodedView {
  model: ExplodedModel;
  state: ExplodeState;
  part?: Part;
  /** The framed box as text, so that an equal box never moves the camera. */
  fit: string;
  labels: LabelRow[] | null;
  svg: RefObject<SVGSVGElement | null>;
  placed: RefObject<PlacedLabel[]>;
}

const defaults = (mode: ExplodeMode) =>
  new Set(
    mode === "systems"
      ? partGroups
      : partGroups.filter((g) => !systemGroups.includes(g)),
  );

/** The printed code of a part, or the start of its ID when no drawing names it. */
function shortName(s: Scene, part: Part) {
  const pipe = s.layers.xyz.find((r) => r.id === part.id);
  return (
    s.layers.fixtures.find((f) => f.id === part.id)?.tag ??
    s.part_marks?.[part.id]?.mark ??
    s.beams?.find((b) => b.id === part.id)?.code ??
    pipe?.mark ??
    [...s.layers.power, ...s.layers.lighting].find((d) => d.id === part.id)
      ?.label ??
    (part.id.length > 24 ? part.id.slice(0, 8) + "…" : part.id)
  );
}

export function useExplode(
  s: Scene,
  source: THREE.Group,
  shared: { wall: WallMode; section: boolean; cut: number; neutral: boolean },
  selected: PickedElement | null,
) {
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<ExplodeMode>("floor");
  const [percent, setPercent] = useState(100);
  const [groups, setGroups] = useState<ReadonlySet<PartGroup>>(() =>
    defaults("floor"),
  );
  const [floor, setFloor] = useState("");
  const [named, setNamed] = useState(true);
  const [tone, setTone] = useState<Tone>("bright");
  const svg = useRef<SVGSVGElement>(null);
  const placed = useRef<PlacedLabel[]>([]);
  const model = useMemo(() => {
    if (!open) return null;
    try {
      return buildExploded(s, source);
    } catch {
      return null;
    }
  }, [open, s, source]);
  useEffect(() => {
    if (!model) return;
    return () => disposeExploded(model);
  }, [model]);
  const { wall, section, cut, neutral } = shared;
  const state = useMemo<ExplodeState>(
    () => ({
      mode,
      amount: percent / 100,
      groups,
      floor,
      wall,
      section,
      cut,
      neutral,
    }),
    [mode, percent, groups, floor, wall, section, cut, neutral],
  );
  const part = useMemo(
    () => (model ? findPart(model, selected) : undefined),
    [model, selected],
  );
  const labels = useMemo(() => {
    if (!model || !named) return null;
    const rows: LabelRow[] = [];
    for (const group of partGroups) {
      // Beside pulled systems the house is only the backdrop.
      if (mode === "systems" && !systemGroups.includes(group)) continue;
      const totals = groupQuantities(s, group);
      let first = true;
      for (const f of model.floors) {
        if (!isShown(state, { group, floor: f.id })) continue;
        const parts = model.parts.filter(
          (p) => p.group === group && p.floor === f.id,
        );
        if (!parts.length) continue;
        const known = groupQuantities(s, group, f.id);
        const own = known.filter((q) => q.scope === "floor");
        // A total of the whole house is written once, never on every storey.
        const house = known.filter((q) => q.scope === "house");
        const print = (list: typeof known) =>
          printQuantities(list.slice(0, 1)) +
          (list.length > 1 ? ` +${list.length - 1}` : "");
        let detail = printQuantities(null);
        if (own.length) detail = print(own);
        else if (house.length && first) detail = "ทั้งหลัง: " + print(house);
        else if (totals.length) detail = "รวมในยอดทั้งหลัง";
        first = false;
        rows.push({
          key: group + "|" + f.id,
          title:
            groupNames[group] +
            (model.floors.length > 1 ? " · ชั้น " + f.floor_number : ""),
          detail,
          group,
          floor: f.id,
          centres: parts.map((p) => p.box.getCenter(new THREE.Vector3())),
        });
      }
    }
    return rows;
  }, [model, mode, named, s, state]);
  const fit = useMemo(() => {
    if (!model) return "";
    const { min, max } = explodedBox(model, state);
    return JSON.stringify(
      [...min.toArray(), ...max.toArray()].map((v) => Number(v.toFixed(4))),
    );
  }, [model, state]);
  const view = useMemo<ExplodedView | null>(
    () => (model ? { model, state, part, fit, labels, svg, placed } : null),
    [model, state, part, fit, labels],
  );
  return {
    open,
    view,
    failed: open && !model,
    mode,
    percent,
    groups,
    floor,
    named,
    tone,
    setOpen,
    setMode: (next: ExplodeMode) => {
      setMode(next);
      setGroups(defaults(next));
    },
    setPercent,
    setGroups,
    setFloor,
    setNamed,
    setTone,
  };
}
export type ExplodeControls = ReturnType<typeof useExplode>;

const svgNode = (name: string, attributes: Record<string, string | number>) => {
  const node = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const [key, value] of Object.entries(attributes))
    node.setAttribute(key, String(value));
  return node;
};
function drawLabels(svg: SVGSVGElement, labels: PlacedLabel[], hidden: number) {
  svg.dataset.hidden = String(hidden);
  svg.replaceChildren(
    ...labels.map((l) => {
      const g = svgNode("g", { "data-label": l.key });
      const edge = l.side === "left" ? l.x + l.width : l.x;
      const text = (y: number, size: number, value: string, fill: string) => {
        const node = svgNode("text", {
          x: l.x + 7,
          y: l.y + y,
          "font-size": size,
          fill,
        });
        node.textContent = value;
        return node;
      };
      g.append(
        svgNode("line", {
          x1: edge,
          y1: l.y + l.height / 2,
          x2: l.anchor.x,
          y2: l.anchor.y,
          stroke: "#234858",
          "stroke-width": 1,
        }),
        svgNode("circle", {
          cx: l.anchor.x,
          cy: l.anchor.y,
          r: 2.5,
          fill: "#09695f",
        }),
        svgNode("rect", {
          x: l.x,
          y: l.y,
          width: l.width,
          height: l.height,
          rx: 5,
          fill: "#ffffff",
          "fill-opacity": 0.92,
          stroke: "#b3c9ce",
        }),
        text(l.detail ? 15 : 14, l.detail ? 12 : 10, l.title, "#163744"),
      );
      if (l.detail) g.append(text(29, 11, l.detail, "#426373"));
      return g;
    }),
  );
}

/** The moved parts inside the canvas. The measured model stays untouched beside it. */
export function ExplodedScene({
  view,
  pick,
}: {
  view: ExplodedView;
  pick: (element: PickedElement | null) => void;
}) {
  const { gl, invalidate } = useThree();
  const { model, state, part } = view;
  useLayoutEffect(() => {
    applyExplode(model, state);
    // A click may come before the next frame.
    model.root.updateMatrixWorld(true);
    const mark =
      part && isShown(state, part) ? buildHighlight(part) : undefined;
    if (mark) model.root.add(mark);
    const canvas = gl.domElement;
    canvas.dataset.explode = `${state.mode}:${Math.round(state.amount * 100)}`;
    // Nothing here casts a shadow. Clear the ones of the assembled house.
    gl.shadowMap.needsUpdate = true;
    invalidate();
    return () => {
      delete canvas.dataset.explode;
      if (!mark) return;
      model.root.remove(mark);
      mark.geometry.dispose();
      mark.material.dispose();
    };
  }, [model, state, part, gl, invalidate]);
  useLayoutEffect(() => {
    invalidate();
  }, [view.labels, invalidate]);
  useFrame(({ camera, size }) => {
    const svg = view.svg.current;
    if (!svg || !view.labels) {
      view.placed.current = [];
      return;
    }
    camera.updateMatrixWorld();
    const { labels, hidden } = layoutLabels(
      view.labels.map((row) => {
        const shift = model.meshes.find(
          (m) =>
            m.userData.group === row.group && m.userData.floor === row.floor,
        )!.position;
        return {
          key: row.key,
          title: row.title,
          detail: row.detail,
          points: row.centres.map((c) => {
            const p = c.clone().add(shift).project(camera);
            return {
              x: ((1 + p.x) * size.width) / 2,
              y: ((1 - p.y) * size.height) / 2,
            };
          }),
        };
      }),
      size.width,
      size.height,
    );
    view.placed.current = labels;
    drawLabels(svg, labels, hidden);
  });
  const pickPart = useCallback(
    (ev: ThreeEvent<MouseEvent>) => {
      if (ev.delta > 4) return;
      ev.stopPropagation();
      const hit = ev.intersections.find(
        (h) =>
          h.object.visible &&
          h.object instanceof THREE.Mesh &&
          filterSectionHits([h], h.object.material.clippingPlanes ?? [])
            .length > 0,
      );
      pick(hit ? resolvePickedElement(hit) : null);
    },
    [pick],
  );
  return <primitive object={model.root} onClick={pickPart} />;
}

/** What the note says about the picked part, with its own quantity when the takeoff has one. */
export function describeExploded(s: Scene, part: Part) {
  const pipe = s.layers.xyz.find((r) => r.id === part.id);
  const storey = s.storeys.find((f) => f.id === part.floor);
  return [
    describeFixture(s, part.id) ??
      describePart(s, part) ??
      (pipe && describePipe(s, pipe)) ??
      groupNames[part.group] + " " + shortName(s, part),
    storey && "ชั้น " + storey.floor_number,
    !pipe && printQuantities(partQuantities(s, part)),
  ]
    .filter(Boolean)
    .join(" · ");
}

async function saveView(
  stage: HTMLElement,
  labels: PlacedLabel[],
  footer: string,
  name: string,
) {
  const source = stage.querySelector("canvas")!;
  const scale = source.width / source.clientWidth;
  const band = 30 * scale;
  const sheet = document.createElement("canvas");
  sheet.width = source.width;
  sheet.height = source.height + band;
  const ctx = sheet.getContext("2d")!;
  const sky = ctx.createLinearGradient(0, 0, 0, source.height);
  sky.addColorStop(0, "#c5dcef");
  sky.addColorStop(0.55, "#f3f6f5");
  sky.addColorStop(1, "#e1e1d9");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, source.width, source.height);
  ctx.drawImage(source, 0, 0);
  ctx.scale(scale, scale);
  const font = getComputedStyle(stage).fontFamily;
  for (const l of labels) {
    ctx.strokeStyle = "#234858";
    ctx.beginPath();
    ctx.moveTo(l.side === "left" ? l.x + l.width : l.x, l.y + l.height / 2);
    ctx.lineTo(l.anchor.x, l.anchor.y);
    ctx.stroke();
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(l.x, l.y, l.width, l.height);
    ctx.strokeStyle = "#b3c9ce";
    ctx.strokeRect(l.x, l.y, l.width, l.height);
    ctx.fillStyle = "#163744";
    ctx.font = `${l.detail ? 12 : 10}px ${font}`;
    ctx.fillText(l.title, l.x + 7, l.y + (l.detail ? 15 : 14), l.width - 12);
    if (!l.detail) continue;
    ctx.fillStyle = "#426373";
    ctx.font = `11px ${font}`;
    ctx.fillText(l.detail, l.x + 7, l.y + 29, l.width - 12);
  }
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, source.height / scale, source.width / scale, 30);
  ctx.fillStyle = "#785010";
  ctx.font = `12px ${font}`;
  ctx.fillText(
    footer,
    8,
    source.height / scale + 19,
    source.width / scale - 16,
  );
  const blob = await new Promise<Blob | null>((done) =>
    sheet.toBlob(done, "image/png"),
  );
  if (!blob) throw new Error("PNG");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}

const wallNames: [WallMode, string][] = [
  ["up", "เต็ม"],
  ["cutaway", "ตัดชั้น"],
  ["down", "ซ่อน"],
  ["translucent", "X-Ray"],
];

export function ExplodePanel({
  s,
  control,
  view,
  setView,
  wall,
  setWall,
  section,
  setSection,
  cut,
  setCut,
  range,
  pick,
  stage,
}: {
  s: Scene;
  control: ExplodeControls;
  view: View;
  setView: (view: View) => void;
  wall: WallMode;
  setWall: (wall: WallMode) => void;
  section: boolean;
  setSection: (on: boolean) => void;
  cut: number;
  setCut: (cut: number) => void;
  range: [number, number];
  pick: (element: PickedElement | null) => void;
  stage: RefObject<HTMLDivElement | null>;
}) {
  const { mode, percent, groups, floor, named, tone } = control;
  const model = control.view?.model;
  const part = control.view?.part;
  const [listed, setListed] = useState<PartGroup | "">("");
  const [saving, setSaving] = useState("");
  const present = useMemo(
    () => new Set(model?.parts.map((p) => p.group)),
    [model],
  );
  if (!model)
    return (
      <p role="alert">
        แยกชิ้นงานของแบบนี้ไม่ได้ ปิดโหมดนี้เพื่อดูแบบประสานงานตามเดิม
      </p>
    );
  const group = part?.group ?? listed;
  const choices = model.parts.filter(
    (p) => p.group === group && (!floor || p.floor === floor),
  );
  const storey = s.storeys.find((f) => f.id === floor);
  const rows = partGroups.filter((g) => present.has(g) && groups.has(g));
  const other = unplacedLines(s);
  const run = s.lineage.design_run_id;
  return (
    <>
      <label>
        ระยะแยก <small>{percent}%</small>
      </label>
      <input
        aria-label="ระยะแยก"
        type="range"
        min={0}
        max={100}
        step={1}
        value={percent}
        onChange={(e) => control.setPercent(Number(e.target.value))}
      />
      <div className="wall-buttons">
        <button onClick={() => control.setPercent(0)}>
          <Shrink size={14} /> ประกอบกลับ
        </button>
        <button
          disabled={saving === "กำลังบันทึก"}
          onClick={async () => {
            setSaving("กำลังบันทึก");
            try {
              await saveView(
                stage.current!,
                control.view!.placed.current,
                [
                  "RUN " + run,
                  explodeModes[mode] + " " + percent + "%",
                  "PRELIMINARY / NOT FOR CONSTRUCTION",
                  "Engineering HOLD",
                ].join(" · "),
                `SCAFFOLD-${run}-3D-${mode}-${percent}.png`,
              );
              setSaving("");
            } catch {
              setSaving("บันทึกภาพไม่สำเร็จ");
            }
          }}
        >
          <Camera size={14} /> บันทึกภาพ
        </button>
        {(Object.keys(explodeModes) as ExplodeMode[]).map((key) => (
          <button
            key={key}
            data-explode-mode={key}
            aria-pressed={mode === key}
            onClick={() => control.setMode(key)}
          >
            {explodeModes[key]}
          </button>
        ))}
        <button onClick={() => control.setGroups(new Set(structureGroups))}>
          เฉพาะโครงสร้าง
        </button>
      </div>
      <div role="status">{saving}</div>
      <select
        aria-label="ชั้นที่แสดง"
        value={floor}
        onChange={(e) => {
          pick(null);
          control.setFloor(e.target.value);
        }}
      >
        <option value="">ทุกชั้น</option>
        {model.floors.map((f) => (
          <option key={f.id} value={f.id}>
            ชั้น {f.floor_number}
          </option>
        ))}
      </select>
      <h3>องค์ประกอบ</h3>
      {partGroups.map((g) => (
        <label key={g}>
          <input
            type="checkbox"
            data-part-group={g}
            checked={groups.has(g) && present.has(g)}
            disabled={!present.has(g)}
            onChange={() => {
              const next = new Set(groups);
              if (!next.delete(g)) next.add(g);
              control.setGroups(next);
            }}
          />
          {groupNames[g]}
          {!present.has(g) && <small>ไม่มีในข้อมูล 3D</small>}
        </label>
      ))}
      <h3>เลือกชิ้น</h3>
      <select
        aria-label="หมวดของชิ้นงาน"
        value={group}
        onChange={(e) => {
          pick(null);
          setListed(e.target.value as PartGroup | "");
        }}
      >
        <option value="">เลือกหมวด</option>
        {partGroups
          .filter((g) => present.has(g))
          .map((g) => (
            <option key={g} value={g}>
              {groupNames[g]}
            </option>
          ))}
      </select>
      <select
        aria-label="รหัสชิ้นงาน"
        value={part?.id ?? ""}
        disabled={!group}
        onChange={(e) => {
          const next = choices.find((p) => p.id === e.target.value);
          if (next && !groups.has(next.group))
            control.setGroups(new Set([...groups, next.group]));
          pick(
            next
              ? { id: next.id, category: next.category, floor_id: next.floor }
              : null,
          );
        }}
      >
        <option value="">{group ? `${choices.length} ชิ้นในภาพ` : "-"}</option>
        {choices.map((p) => (
          <option key={p.floor + p.id} value={p.id}>
            {shortName(s, p)}
          </option>
        ))}
      </select>
      <h3>ปริมาณ{storey ? "ชั้น " + storey.floor_number : "ทั้งหลัง"}</h3>
      <dl className="bim-quantities" data-testid="explode-quantities">
        {part && (
          <div data-part={part.id}>
            <dt>ชิ้นที่เลือก {shortName(s, part)}</dt>
            <dd>{printQuantities(partQuantities(s, part))}</dd>
          </div>
        )}
        {rows.map((g) => {
          const all = groupQuantities(s, g, floor || undefined);
          const own = all.filter((q) => !floor || q.scope === "floor");
          const house = all.filter((q) => floor && q.scope === "house");
          return (
            <div key={g} data-quantity-group={g}>
              <dt>{groupNames[g]}</dt>
              {(own.length > 0 || !house.length) && (
                <dd>{printQuantities(own)}</dd>
              )}
              {house.length > 0 && (
                <dd>ทั้งหลัง ไม่แยกชั้น: {printQuantities(house)}</dd>
              )}
            </div>
          );
        })}
      </dl>
      <small className="bim-look">
        ตัวเลขมาจากรายการถอดปริมาณและความยาวแนวท่อของ Run นี้ ไม่ได้นับจากภาพ ·
        ผนังและหลังคาที่ระบุว่าถอดจากแบบ ไม่ใช่แถวใน BOQ ที่บันทึกใน Run นี้
        {other > 0 && ` · รายการ BOQ ที่ยังไม่ผูกกับภาพ ${other} รายการ`}
        {" · "}ยังไม่มีแนวเหล็กเสริมในภาพ และคานรัดหัวเสาใต้หลังคาไม่ได้แสดง
      </small>
      <h3>มุมมองและแสง</h3>
      <select
        aria-label="มุมกล้องของภาพแยกชิ้น"
        value={view}
        onChange={(e) => setView(e.target.value as View)}
      >
        {Object.entries(views).map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
      <select
        aria-label="แสง"
        value={tone}
        onChange={(e) => control.setTone(e.target.value as Tone)}
      >
        {Object.entries(tones).map(([value, { label }]) => (
          <option key={value} value={value}>
            แสง{label}
          </option>
        ))}
      </select>
      <label>
        <input
          type="checkbox"
          data-explode-labels
          checked={named}
          onChange={() => control.setNamed(!named)}
        />
        ชื่อและปริมาณงาน
      </label>
      <div className="wall-buttons">
        {wallNames.map(([key, label]) => (
          <button
            key={key}
            aria-label={"ผนัง " + label}
            aria-pressed={wall === key}
            onClick={() => setWall(key)}
          >
            {label}
          </button>
        ))}
      </div>
      <label>
        <input
          type="checkbox"
          checked={section}
          onChange={() => setSection(!section)}
        />
        ตัดแนว X <small>{cut.toFixed(2)} ม.</small>
      </label>
      <input
        aria-label="ตำแหน่งตัดของภาพแยกชิ้น"
        type="range"
        min={range[0]}
        max={range[1]}
        step=".01"
        value={cut}
        disabled={!section}
        onChange={(e) => setCut(Number(e.target.value))}
      />
      <div className="bim-warning">
        <b>แบบร่าง · ยังไม่ใช้ก่อสร้าง</b>
        <div>
          การแยกชิ้นขยับเฉพาะภาพ พิกัด ระยะ ปริมาณ และไฟล์ส่งออกใช้ตำแหน่งจริง
        </div>
      </div>
    </>
  );
}
