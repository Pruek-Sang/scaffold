import { useId, useState } from "react";
import { ChevronDown, ChevronRight, RotateCcw } from "lucide-react";

import {
  DEFAULT_LAYERS,
  LAYER_DASH,
  LAYER_GROUPS,
  LAYER_INK,
  SYSTEM_LAYERS,
  floorStatus,
  needsSystems,
  type FloorSystems,
  type LayerId,
} from "./planLayers";
import type { FloorLayoutDTO } from "./types";

const systemLayers = new Set<LayerId>(SYSTEM_LAYERS);
/** Labels print beside other items, so they need one of those layers. */
const labelNeeds: Partial<Record<LayerId, [LayerId[], string]>> = {
  circuits: [
    ["lights", "switches", "outlets", "equipment"],
    "เปิดชั้นอุปกรณ์ไฟฟ้าเพื่อดูป้าย",
  ],
  pipeMarks: [
    ["supply", "drain", "soil", "vent", "site", "cooling", "communication"],
    "เปิดชั้นท่อเพื่อดูรหัส",
  ],
};

export interface LayerMenuProps {
  floor: FloorLayoutDTO;
  visible: ReadonlySet<LayerId>;
  onChange: (next: ReadonlySet<LayerId>) => void;
  /** Present once the systems of this run and floor are loaded. */
  systems?: FloorSystems;
  loading: boolean;
  /** Why the systems did not load. */
  error?: string;
  onSignIn?: () => void;
  onRetry: () => void;
}

function describe(
  id: LayerId,
  { floor, visible, systems, loading, error }: LayerMenuProps,
): { text: string; state: string } | null {
  if (!visible.has(id)) return null;
  const system = systemLayers.has(id);
  if (system && !systems) {
    if (loading) return { text: "กำลังโหลด", state: "loading" };
    return error ? { text: "โหลดไม่ได้", state: "error" } : null;
  }
  const status = system ? systems?.status[id] : floorStatus(floor, id);
  if (!status) return null;
  const { count, total, note } = status;
  const need = labelNeeds[id];
  const hint =
    count && need && !need[0].some((layer) => visible.has(layer))
      ? need[1]
      : undefined;
  let text = `${count} รายการ`;
  if (!count) text = total ? "ไม่มีบนชั้นนี้" : "ไม่พบข้อมูลในรุ่นนี้";
  if (!count && note) text = "";
  return {
    text: [text, note, hint].filter(Boolean).join(" · "),
    state: note ? "partial" : count ? "ready" : "none",
  };
}

function Swatch({ id }: { id: LayerId }) {
  return (
    <svg width="20" height="10" aria-hidden="true">
      {LAYER_INK[id] && (
        <line
          x1="1"
          x2="19"
          y1="5"
          y2="5"
          stroke={LAYER_INK[id]}
          strokeWidth="3"
          strokeDasharray={LAYER_DASH[id]?.map((v) => v / 2).join(" ")}
        />
      )}
    </svg>
  );
}

/** One menu for every layer of the plan. Each tick switches only its own layer. */
export default function LayerMenu(props: LayerMenuProps) {
  const { visible, onChange, systems, loading, error, onRetry } = props;
  const [search, setSearch] = useState("");
  const [closed, setClosed] = useState<ReadonlySet<string>>(
    new Set(["architecture", "aids"]),
  );
  const id = useId();
  const query = search.trim().toLowerCase();
  const wanted = needsSystems(visible);

  const switchLayers = (layers: LayerId[], on: boolean) => {
    const next = new Set(visible);
    for (const layer of layers) {
      if (on) next.add(layer);
      else next.delete(layer);
    }
    onChange(next);
  };

  const groups = LAYER_GROUPS.map((group) => ({
    ...group,
    shown: group.label.toLowerCase().includes(query)
      ? group.layers
      : group.layers.filter((row) => row.label.toLowerCase().includes(query)),
  })).filter((group) => group.shown.length);

  return (
    <section className="layer-menu" aria-label="ชั้นงานบนผัง">
      <header>
        <h2>ชั้นงานบนผัง</h2>
        <button
          type="button"
          onClick={() => onChange(DEFAULT_LAYERS)}
          title="กลับเป็นค่าเริ่มต้น"
        >
          <RotateCcw size={14} aria-hidden="true" /> ค่าเริ่มต้น
        </button>
      </header>
      <input
        type="search"
        aria-label="ค้นหาชั้นงาน"
        placeholder="ค้นหาชั้นงาน"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
      />
      {wanted && loading && <p role="status">กำลังโหลดงานระบบของรุ่นนี้…</p>}
      {wanted && !loading && error && (
        <p role="alert">
          {error}{" "}
          <button type="button" onClick={props.onSignIn ?? onRetry}>
            {props.onSignIn ? "เข้าสู่ระบบใหม่และกลับมาที่ผัง" : "ลองอีกครั้ง"}
          </button>
        </p>
      )}
      {!groups.length && <p>ไม่พบชั้นงานที่ค้นหา</p>}
      {groups.map((group) => {
        const ids = group.layers.map((row) => row.id);
        const on = ids.filter((layer) => visible.has(layer)).length;
        // A search opens the groups that match. Closing one never hides its layers on the plan.
        const open = Boolean(query) || !closed.has(group.id);
        const panel = `${id}-${group.id}`;
        return (
          <div key={group.id} role="group" aria-label={group.label}>
            <div className="layer-group">
              <input
                type="checkbox"
                aria-label={`${group.label} ทั้งกลุ่ม`}
                checked={on === ids.length}
                ref={(node) => {
                  if (node) node.indeterminate = on > 0 && on < ids.length;
                }}
                onChange={() => switchLayers(ids, on < ids.length)}
              />
              <button
                type="button"
                aria-expanded={open}
                aria-controls={panel}
                disabled={Boolean(query)}
                onClick={() => {
                  const next = new Set(closed);
                  if (!next.delete(group.id)) next.add(group.id);
                  setClosed(next);
                }}
              >
                <strong>{group.label}</strong>
                <small>
                  {error &&
                  ids.some((key) => systemLayers.has(key) && visible.has(key))
                    ? "เลือก"
                    : "เปิด"}{" "}
                  {on} จาก {ids.length}
                </small>
                {open ? (
                  <ChevronDown size={14} aria-hidden="true" />
                ) : (
                  <ChevronRight size={14} aria-hidden="true" />
                )}
              </button>
            </div>
            <ul id={panel} hidden={!open}>
              {group.shown.map((row) => {
                const status = describe(row.id, props);
                const note = `${id}-${row.id}`;
                return (
                  <li key={row.id}>
                    <label>
                      <input
                        type="checkbox"
                        data-layer={row.id}
                        checked={visible.has(row.id)}
                        aria-describedby={status?.text ? note : undefined}
                        onChange={(event) =>
                          switchLayers([row.id], event.target.checked)
                        }
                      />
                      <Swatch id={row.id} />
                      <span>{row.label}</span>
                    </label>
                    {status?.text && (
                      <small id={note} data-state={status.state}>
                        {status.text}
                      </small>
                    )}
                  </li>
                );
              })}
            </ul>
            {open &&
              group.id === "sanitary" &&
              wanted &&
              systems?.unplaced.map((text) => (
                <p key={text} className="layer-gap">
                  ทั้งรุ่น: {text}
                </p>
              ))}
          </div>
        );
      })}
    </section>
  );
}
