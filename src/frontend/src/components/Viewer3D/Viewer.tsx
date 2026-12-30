import {
  Component,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import { Canvas, useThree, type ThreeEvent } from "@react-three/fiber";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { Boxes, Download, PanelBottom, RotateCcw, X } from "lucide-react";
import {
  applyView,
  buildModel,
  clickedHit,
  disposeModel,
  exportModel,
  resolvePickedElement,
  type PickedElement,
  type Options,
} from "./model";
import {
  exteriorBounds,
  fitCamera,
  houseCamera,
  views,
  type View,
} from "./camera";
import {
  ExplodedScene,
  ExplodePanel,
  describeExploded,
  tones,
  useExplode,
  type ExplodedView,
} from "./ExplodePanel";
import { RoutePicker, routeCategory, type ViewerRoute } from "./RoutePicker";
import {
  applyClay,
  buildCatalog,
  clearView,
  disposeCatalog,
  reflect,
  skyLight,
  type CatalogHouse,
} from "./catalog";
import {
  describeFixture,
  describePart,
  describePipe,
  filterSectionHits,
  isProviderLine,
  type Scene,
  type WallMode,
  type XYZ,
} from "./scene";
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

type FrameState = "loading" | "ready" | "lost" | "slow";

// The scene response and the camera settings both arrive before the first
// GPU frame. Only mark the view ready after a model draw and a browser paint.
function FrameSignal({ report }: { report: (state: FrameState) => void }) {
  const { scene, gl, invalidate } = useThree();
  useLayoutEffect(() => {
    const canvas = gl.domElement;
    const previous = scene.onAfterRender;
    let pending = true;
    let paint = 0;
    const lost = () => {
      cancelAnimationFrame(paint);
      paint = 0;
      pending = true;
      report("lost");
    };
    const redraw = () => {
      if (!gl.getContext().isContextLost()) {
        gl.shadowMap.needsUpdate = true;
        invalidate();
      }
    };
    const restored = () => {
      report("loading");
      redraw();
    };
    scene.onAfterRender = function (...args) {
      previous.apply(this, args);
      // What this frame cost, so a view that leaves objects behind can be seen.
      canvas.dataset.draws = String(gl.info.render.calls);
      canvas.dataset.geometries = String(gl.info.memory?.geometries);
      if (
        !pending ||
        paint ||
        gl.info.render.triangles === 0 ||
        !canvas.width ||
        !canvas.height ||
        gl.getContext().isContextLost()
      )
        return;
      paint = requestAnimationFrame(() => {
        paint = 0;
        if (gl.getContext().isContextLost()) return;
        pending = false;
        report("ready");
      });
    };
    canvas.addEventListener("webglcontextlost", lost);
    canvas.addEventListener("webglcontextrestored", restored);
    document.addEventListener("visibilitychange", redraw);
    redraw();
    return () => {
      cancelAnimationFrame(paint);
      scene.onAfterRender = previous;
      canvas.removeEventListener("webglcontextlost", lost);
      canvas.removeEventListener("webglcontextrestored", restored);
      document.removeEventListener("visibilitychange", redraw);
    };
  }, [gl, scene, report, invalidate]);
  return null;
}

function Orbit({
  root,
  box,
  side,
  view,
  opts,
  reset,
  pick,
  catalog,
  presented,
  exploded,
}: {
  root: THREE.Group;
  exploded: ExplodedView | null;
  catalog: CatalogHouse | null;
  presented: boolean;
  box: THREE.Box3;
  side: Scene["parking_side"];
  view: View;
  opts: Options;
  reset: number;
  pick: (element: PickedElement | null) => void;
}) {
  const { camera, gl, invalidate, size } = useThree();
  const held = useRef<{ controls: OrbitControls; redraw: () => void }>(null);
  useLayoutEffect(() => {
    gl.localClippingEnabled = true;
    if (!size.width || !size.height) return;
    // Three rounds the viewport after a resize, but cuts it down to whole pixels
    // like the canvas after drawing a shadow. At 1227.55 px that moved the house
    // by up to a pixel until the next shadow. Always use the size of the canvas.
    gl.setRenderTarget(null);
    const lens = camera as THREE.PerspectiveCamera;
    const aspect = size.width / size.height;
    const photo = view === "cover" ? catalog?.camera : undefined;
    // Same standpoint and field of view as the catalogue photograph. A narrow
    // window steps back instead of stretching the lens.
    const half = photo ? Math.min(0.4, photo.spread / aspect) : 0;
    const fov = photo ? THREE.MathUtils.radToDeg(2 * Math.atan(half)) : 30;
    lens.fov = fov;
    lens.updateProjectionMatrix();
    const { target, position, distance } = photo
      ? {
          target: photo.target,
          position: photo.target
            .clone()
            .addScaledVector(
              photo.eye.clone().sub(photo.target),
              photo.spread / aspect / half,
            ),
          distance: photo.eye.distanceTo(photo.target),
        }
      : houseCamera(box, side, view, aspect, fov, root.userData.archetype);
    camera.up.set(0, 0, 1);
    camera.position.copy(position);
    const controls = new OrbitControls(camera, gl.domElement);
    controls.target.copy(target);
    controls.maxPolarAngle = Math.PI * 0.97;
    controls.minDistance = 0.2;
    controls.maxDistance = distance * 5;
    const redraw = () => {
      if (catalog && clearView(catalog.root, camera.position))
        gl.shadowMap.needsUpdate = true;
      gl.domElement.dataset.camera = JSON.stringify({
        view,
        fov,
        position: camera.position.toArray(),
        target: controls.target.toArray(),
        viewport: [size.width, size.height],
      });
      invalidate();
    };
    controls.addEventListener("change", redraw);
    controls.update();
    held.current = { controls, redraw };
    redraw();
    return () => {
      held.current = null;
      controls.removeEventListener("change", redraw);
      controls.dispose();
    };
  }, [
    root,
    catalog,
    box,
    side,
    view,
    camera,
    gl,
    invalidate,
    size.height,
    size.width,
    reset,
  ]);
  // Parts that move apart need more room. Keep the direction the visitor chose
  // and only step back, after any new preset or window size above.
  const fit = exploded?.fit;
  useLayoutEffect(() => {
    if (!fit || !held.current || !size.width || !size.height) return;
    const { controls, redraw } = held.current;
    const { x, y, z } = camera.position.clone().sub(controls.target);
    // Whole steps of the two angles, so that the same slider position gives
    // the same picture again and small errors never add up.
    const step = (angle: number) => Math.round(angle * 1e6) / 1e6;
    const turn = step(Math.atan2(y, x));
    const rise = step(Math.atan2(z, Math.hypot(x, y)));
    const toward = new THREE.Vector3(
      Math.cos(rise) * Math.cos(turn),
      Math.cos(rise) * Math.sin(turn),
      Math.sin(rise),
    );
    const next = fitCamera(
      new THREE.Box3().setFromArray(JSON.parse(fit) as number[]),
      toward,
      // A wide picture keeps both sides free for the labels.
      (size.width < 600
        ? size.width
        : Math.max(size.width - 456, size.width / 2)) / size.height,
      (camera as THREE.PerspectiveCamera).fov,
    );
    camera.position.copy(next.position);
    controls.target.copy(next.target);
    controls.maxDistance = next.distance * 5;
    controls.update();
    redraw();
  }, [
    fit,
    root,
    catalog,
    box,
    side,
    view,
    camera,
    size.height,
    size.width,
    reset,
  ]);
  // The sun stands still. Draw its shadows again only when the model changes,
  // not for every step of the visitor.
  useLayoutEffect(() => {
    applyView(root, opts);
    gl.shadowMap.autoUpdate = false;
    gl.shadowMap.needsUpdate = true;
    invalidate();
  }, [root, opts, catalog, presented, exploded, gl, invalidate]);
  useLayoutEffect(() => {
    if (!catalog || !presented) return;
    const light = skyLight(gl);
    const before = { tone: gl.toneMapping, exposure: gl.toneMappingExposure };
    reflect(catalog.root, light.texture);
    gl.toneMapping = THREE.NeutralToneMapping;
    gl.toneMappingExposure = 1;
    invalidate();
    return () => {
      reflect(catalog.root, null);
      gl.toneMapping = before.tone;
      gl.toneMappingExposure = before.exposure;
      light.dispose();
      invalidate();
    };
  }, [catalog, presented, gl, invalidate]);
  useLayoutEffect(() => {
    if (catalog) applyClay(catalog.root, !!opts.neutral);
    invalidate();
  }, [catalog, opts.neutral, invalidate]);
  // Stable handlers. A new function on the model would ask for a new picture.
  const pickLook = useCallback(
    (ev: ThreeEvent<MouseEvent>) => {
      if (ev.delta > 4) return;
      ev.stopPropagation();
      pick(
        ev.object.name ? { id: "ภาพตกแต่ง", category: ev.object.name } : null,
      );
    },
    [pick],
  );
  const pickModel = useCallback(
    (ev: ThreeEvent<MouseEvent>) => {
      if (ev.delta > 4) return;
      const hits = ev.intersections.filter(
        (h) =>
          h.object.visible &&
          h.object instanceof THREE.Mesh &&
          filterSectionHits([h], h.object.material.clippingPlanes ?? [])
            .length > 0,
      );
      ev.stopPropagation();
      const hit = clickedHit(hits);
      pick(hit ? resolvePickedElement(hit) : null);
    },
    [pick],
  );
  if (exploded)
    return <ExplodedScene key="parts" view={exploded} pick={pick} />;
  // Separate keys: swapping the object of one primitive leaves clicks on the old model.
  if (catalog && presented)
    return <primitive key="look" object={catalog.root} onClick={pickLook} />;
  return <primitive key="model" object={root} onClick={pickModel} />;
}

const hotNames: Record<string, string> = {
  multipoint: "เครื่องแยกห้อง",
  central: "ถังรวม",
};

function RouteBreakdown({ s, route }: { s: Scene; route: ViewerRoute }) {
  const floor = s.storeys.find((f) => f.id === route.floor_id);
  let horizontal = 0;
  let vertical = 0;
  for (let i = 1; i < route.points.length; i++) {
    const [x, y, z] = route.points[i]!;
    const prev = route.points[i - 1]!;
    horizontal += Math.hypot(x - prev[0], y - prev[1]);
    vertical += Math.abs(z - prev[2]);
  }
  const split = (
    <div>
      ชั้นอ้างอิง {floor?.floor_number} · แนวฉายราบ {horizontal.toFixed(3)} ม.
      {" · "}ขึ้นลงรวม {vertical.toFixed(3)} ม.
    </div>
  );
  if ("circuit_id" in route) {
    const legs = (s.layers.conduits ?? []).filter(
      (leg) => leg.circuit_id === route.circuit_id,
    );
    const total = legs.reduce((sum, leg) => sum + leg.length_m, 0);
    const peak = Math.max(...legs.map((leg) => leg.conductors));
    return (
      <div className="bim-route-review">
        <strong>
          {route.circuit_id} · ท่อรวม {total.toFixed(3)} ม. ({legs.length} ช่วง)
        </strong>
        {split}
        <div>
          ตัวนำสูงสุดในช่วงนี้ {route.conductors} เส้น
          {route.shared === true && " · ช่วงร่วม"}
        </div>
        <div>
          สูงสุดในวงจร {peak} เส้น ·{" "}
          {legs
            .filter((leg) => leg.conductors === peak)
            .map((leg) => leg.id)
            .join(", ")}
        </div>
        <small>ความยาวตามแกนท่อก่อนเผื่อ แยกจากยอดสายไฟใน BOQ</small>
      </div>
    );
  }
  if ("unit_id" in route)
    return (
      <div className="bim-route-review">
        <strong>
          {route.unit_id} · {route.length_m.toFixed(3)} ม.
        </strong>
        {split}
        <div>
          {route.system === "refrigerant"
            ? `ท่อน้ำยา ${route.liquid_mm} / ${route.dn_mm} มม.`
            : `ท่อน้ำทิ้งแอร์ DN ${route.dn_mm}`}
        </div>
        <small>แนวร่าง ยืนยันรุ่นที่ซื้อและจุดเจาะผนังที่หน้างาน</small>
      </div>
    );
  if ("point_id" in route)
    return (
      <div className="bim-route-review">
        <strong>
          {route.point_id} · {route.length_m.toFixed(3)} ม.
        </strong>
        {split}
        <div>
          {isProviderLine(route)
            ? "สายของผู้ให้บริการอินเทอร์เน็ต จากแนวเขตด้านถนน"
            : `${route.cables ? `Cat6 ${route.cables} เส้น` : "ไฟเบอร์"} จาก ${route.from} · ท่อ DN ${route.dn_mm}`}
        </div>
        <small>
          {isProviderLine(route)
            ? "รอผู้ให้บริการยืนยันเสาต้นทางและความสูงสาย"
            : "แนวร่างหลบคาน เสา ท่อน้ำ และบันไดในแบบ ตรวจหน้างานก่อนฝังท่อ"}
        </small>
      </div>
    );
  function anchorOffset(id: string, point: XYZ, outlet: boolean) {
    const node = s.layers.site_nodes?.find((n) => n.id === id);
    if (!node) return null;
    const level = outlet ? (node.level_out_m ?? node.level_m) : node.level_m;
    const xy = Math.hypot(point[0] - node.x_m, point[1] - node.y_m);
    const dz = point[2] - level;
    return (
      <div>
        {id} · ห่างในผัง {(xy * 1000).toFixed(1)} มม. · ΔZ{" "}
        {(dz * 1000).toFixed(1)} มม.
        {outlet && node.level_out_m != null && " (เทียบระดับออก)"}
        {node.segment_id && " · " + node.segment_id}
      </div>
    );
  }
  return (
    <div className="bim-route-review">
      <strong>ปลายท่อเทียบจุดอ้างอิง</strong>
      {split}
      {anchorOffset(route.from, route.points[0]!, true)}
      {anchorOffset(route.to, route.points.at(-1)!, false)}
      <small>
        ΔZ = ระดับปลายท่อ − ระดับอ้างอิง
        ระยะจากจุดกลางถังยังใช้ยืนยันการต่อท่อไม่ได้
      </small>
    </div>
  );
}

function Plan({ s, id }: { s: Scene; id: string }) {
  const paths = [
    ...s.layers.xyz,
    ...s.layers.xy,
    ...(s.layers.site_routes ?? []),
  ].filter((r) => r.floor_id === id && r.points.length > 1);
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
                  : r.system === "storm"
                    ? "#5b6fb5"
                    : "#007965"
            }
            strokeLinecap="round"
            strokeWidth=".095"
            fill="none"
          />
        ))}
        {fixtures.map((f) =>
          f.body_m ? (
            <rect
              key={f.id}
              x={f.body_m[0]}
              y={f.body_m[1]}
              width={f.body_m[3] - f.body_m[0]}
              height={f.body_m[4] - f.body_m[1]}
              stroke="#113d55"
              strokeWidth=".04"
              fill="white"
              fillOpacity=".8"
            >
              <title>{describeFixture(s, f.id)}</title>
            </rect>
          ) : (
            <circle
              key={f.id}
              cx={f.x_m}
              cy={f.y_m}
              r=".155"
              stroke="#113d55"
              strokeWidth=".075"
              fill="white"
            />
          ),
        )}
      </svg>
      <small>สุขภัณฑ์ {fixtures.length} จุด · ผังประสานงาน</small>
    </aside>
  );
}
/**
 * Hands the scene to the canvas without rendering the canvas element again. Each render
 * of that element asks for a picture of its own, so every change was drawn twice.
 */
function createFeed() {
  let content: ReactNode = null;
  const listeners = new Set<() => void>();
  return {
    get: () => content,
    set(next: ReactNode) {
      content = next;
      listeners.forEach((notify) => notify());
    },
    listen(notify: () => void) {
      listeners.add(notify);
      return () => {
        listeners.delete(notify);
      };
    },
  };
}

function Live({ feed }: { feed: ReturnType<typeof createFeed> }) {
  return useSyncExternalStore(feed.listen, feed.get);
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
  const bounds = useMemo(() => exteriorBounds(s), [s]);
  const catalog = useMemo(
    () => buildCatalog(s, bounds.getCenter(new THREE.Vector3())),
    [s, bounds],
  );
  // Views frame the presentation house and the coordination model together, so
  // switching between them never moves the visitor.
  const houseFrame = useMemo(
    () => (catalog ? bounds.clone().union(catalog.box) : bounds),
    [bounds, catalog],
  );
  const sun = useMemo(() => {
    const target = new THREE.Object3D();
    bounds.getCenter(target.position);
    const radius = bounds.getBoundingSphere(new THREE.Sphere()).radius * 1.1;
    const position = target.position
      .clone()
      .addScaledVector(
        new THREE.Vector3(s.parking_side === "right" ? -0.8 : 0.8, -1, 1.35),
        radius * 1.4,
      );
    return { target, radius, position };
  }, [bounds, s.parking_side]);
  const daylight = useMemo(() => {
    if (!catalog) return null;
    const target = new THREE.Object3D();
    catalog.box.getCenter(target.position);
    const radius =
      catalog.box.getBoundingSphere(new THREE.Sphere()).radius * 1.25;
    const position = target.position
      .clone()
      .addScaledVector(catalog.sun, radius * 2);
    return { target, radius, position };
  }, [catalog]);
  const [view, setView] = useState<View>("cover");
  const [floor, setFloor] = useState(s.storeys[0]!);
  const [wall, setWall] = useState<WallMode>("up");
  const [cut, setCut] = useState((bounds.min.x + bounds.max.x) / 2);
  const [section, setSection] = useState(false);
  const [layers, set] = useState({
    roof: true,
    power: false,
    lighting: false,
    sanitary: false,
    site: false,
    conduits: false,
    cooling: false,
    communication: false,
    foundation: false,
    neutral: false,
    look: true,
  });
  const [selected, pick] = useState<PickedElement | null>(null);
  const frame = useMemo(() => {
    if (!layers.site && !layers.cooling) return houseFrame;
    const box = houseFrame.clone();
    for (const r of [
      ...(layers.site ? (s.layers.site_routes ?? []) : []),
      ...(layers.cooling ? (s.layers.cooling_routes ?? []) : []),
    ])
      for (const p of r.points) box.expandByPoint(new THREE.Vector3(...p));
    for (const node of layers.site ? (s.layers.site_nodes ?? []) : [])
      box.expandByPoint(new THREE.Vector3(node.x_m, node.y_m, node.level_m));
    return box;
  }, [houseFrame, layers.site, layers.cooling, s]);
  const routeList = useMemo(
    () => [
      ...(layers.conduits ? (s.layers.conduits ?? []) : []),
      ...(layers.site ? (s.layers.site_routes ?? []) : []),
      ...(layers.cooling ? (s.layers.cooling_routes ?? []) : []),
      ...(layers.communication ? (s.layers.communication_routes ?? []) : []),
    ],
    [s, layers.conduits, layers.site, layers.cooling, layers.communication],
  );
  const selectedRoute = routeList.find(
    (r) => r.id === selected?.id && selected.category === routeCategory(r),
  );
  const selectedNode =
    selected?.category === "site"
      ? s.layers.site_nodes?.find((n) => n.id === selected.id)
      : undefined;
  const housePipes = layers.sanitary ? s.layers.xyz : [];
  const selectedPipe =
    selected?.category === "sanitary"
      ? housePipes.find((r) => r.id === selected.id)
      : undefined;
  const selectedPoint =
    selected?.category === "communication"
      ? s.layers.communication_points?.find((p) => p.id === selected.id)
      : undefined;
  const focusRoute =
    selectedRoute?.id ??
    selectedNode?.id ??
    selectedPipe?.id ??
    selectedPoint?.id;
  const selectedFloor = s.storeys.find((f) => f.id === selected?.floor_id);
  const selectedFixture =
    describeFixture(s, selected?.id) ?? describePart(s, selected);
  const [hot, setHot] = useState("");
  const [reset, setReset] = useState(0);
  const [progress, setProgress] = useState("");
  const stage = useRef<HTMLDivElement>(null);
  // Only a narrow window uses this. There the tools cover part of the picture.
  const [toolsClosed, closeTools] = useState(false);
  const explode = useExplode(
    s,
    root,
    { wall, section, cut, neutral: layers.neutral },
    selected,
  );
  const [feed] = useState(createFeed);
  const [frameState, reportFrame] = useState<FrameState>("loading");
  useEffect(() => {
    if (frameState !== "loading") return;
    const timeout = window.setTimeout(() => reportFrame("slow"), 15000);
    return () => window.clearTimeout(timeout);
  }, [frameState]);
  useEffect(() => {
    const el = dialog.current!;
    el.showModal();
    return () => {
      el.close();
      disposeModel(root);
      if (catalog) disposeCatalog(catalog.root);
    };
  }, [root, catalog]);
  const pending = [...s.layers.power, ...s.layers.lighting].filter(
    (d) => d.z_m == null,
  ).length;
  const opts = useMemo(
    () => ({
      ...layers,
      wall,
      section,
      cut,
      level: floor.elevation_m,
      hot,
      focusRoute,
    }),
    [layers, wall, section, cut, floor, hot, focusRoute],
  );
  // Any technical layer, cut or ghosting returns to the coordination model.
  const presented =
    !!catalog &&
    !explode.open &&
    layers.look &&
    layers.roof &&
    wall === "up" &&
    !section &&
    !layers.power &&
    !layers.lighting &&
    !layers.sanitary &&
    !layers.conduits &&
    !layers.site &&
    !layers.cooling &&
    !layers.communication &&
    !layers.foundation;
  const light = presented && daylight ? daylight : sun;
  const tone = tones[explode.open ? explode.tone : "bright"];
  const content = (
    <>
      {/* Not "args": Fiber can miss a new one after a resize and keep the old light. */}
      <hemisphereLight
        color={presented ? "#fafafa" : tone.sky[0]}
        groundColor={presented ? "#d8d7d2" : tone.sky[1]}
        intensity={presented ? 1 : tone.sky[2]}
        position={[0, 0, 10]}
      />
      {/* A key of its own, as for the light. Else the first picture after a change
          can aim the new sun at the old place. */}
      <primitive
        key={presented ? "daylight-target" : "review-target"}
        object={light.target}
      />
      <directionalLight
        key={presented ? "daylight" : "review"}
        castShadow
        color={presented ? "#fff5e8" : tone.sun}
        position={light.position}
        target={light.target}
        intensity={presented ? 2.3 : tone.power}
        shadow-mapSize={[2048, 2048]}
        shadow-camera-left={-light.radius}
        shadow-camera-right={light.radius}
        shadow-camera-top={light.radius}
        shadow-camera-bottom={-light.radius}
        shadow-camera-far={light.radius * 5}
        shadow-normalBias={0.012}
        shadow-bias={-0.00015}
      />
      {/* Keep one receiver for the lifetime of the viewer. Fiber disposes
          unmounted geometry on idle, after a demand frame can be captured. */}
      <mesh
        name="shadow-receiver"
        visible={
          !presented &&
          !explode.open &&
          !layers.foundation &&
          !section &&
          wall === "up"
        }
        receiveShadow
        position={[
          sun.target.position.x,
          sun.target.position.y,
          bounds.min.z - 0.003,
        ]}
        raycast={() => {}}
      >
        <planeGeometry args={[sun.radius * 5, sun.radius * 5]} />
        <shadowMaterial opacity={0.2} transparent depthWrite={false} />
      </mesh>
      <Orbit
        root={root}
        catalog={catalog}
        presented={presented}
        exploded={explode.view}
        box={frame}
        side={s.parking_side}
        view={view}
        opts={opts}
        reset={reset}
        pick={pick}
      />
    </>
  );
  useLayoutEffect(() => feed.set(content));
  const canvas = useMemo(
    () => (
      <Canvas
        frameloop="demand"
        shadows="soft"
        dpr={[1, 2]}
        // Keep the most recent on-demand frame available between paints,
        // including when an embedded browser captures the WebGL surface.
        gl={{ antialias: true, preserveDrawingBuffer: true }}
        camera={{ fov: 30, near: 0.03, far: 2000 }}
        // The model only hears clicks that meet it. A click on the empty
        // background ends the selection. Dragging the view does not come here.
        onPointerMissed={(event) => {
          if (event.type === "click") pick(null);
        }}
      >
        <Live feed={feed} />
        <FrameSignal report={reportFrame} />
      </Canvas>
    ),
    [feed],
  );
  return (
    <dialog
      className="bim-dialog"
      aria-label="ตรวจแบบ 3 มิติ"
      ref={dialog}
      onCancel={onClose}
    >
      <div className="bim-layout" data-tools={toolsClosed ? "closed" : "open"}>
        <header>
          <strong>แบบประสานงาน 3 มิติ</strong>
          <small>
            RUN · {s.lineage.design_run_id.slice(0, 8).toUpperCase()}
          </small>
          <button
            aria-pressed={explode.open}
            onClick={() => {
              pick(null);
              explode.setOpen(!explode.open);
              // The cover looks up from the street. Parts are read from above.
              if (!explode.open) setView("overview");
              setReset(reset + 1);
            }}
          >
            <Boxes size={16} /> แยกชิ้นงาน
          </button>
          <button
            className="bim-tools-toggle"
            aria-label="แผงเครื่องมือ"
            aria-expanded={!toolsClosed}
            onClick={() => closeTools(!toolsClosed)}
          >
            <PanelBottom size={16} />
          </button>
          <button
            aria-label="กลับมุมเริ่มต้น"
            onClick={() => {
              setReset(reset + 1);
              setView(explode.open ? "overview" : "cover");
              pick(null);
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
        <div
          className="bim-stage"
          ref={stage}
          data-testid="bim-stage"
          data-frame={frameState}
        >
          <RenderGuard>
            {canvas}
            {frameState !== "ready" && (
              <div
                className="bim-frame-status"
                role={frameState === "loading" ? "status" : "alert"}
              >
                {frameState === "lost"
                  ? "WebGL ขัดข้อง กำลังรอการเชื่อมต่อกับการ์ดจออีกครั้ง"
                  : frameState === "slow"
                    ? "ยังแสดงภาพ 3 มิติไม่ได้ โปรดตรวจ WebGL หรือปิดหน้าต่างนี้เพื่อดูแปลน 2 มิติ"
                    : "กำลังวาดแบบ 3 มิติ…"}
              </div>
            )}
          </RenderGuard>
          {explode.view?.labels && (
            <svg className="bim-labels" ref={explode.view.svg} aria-hidden />
          )}
          <div
            className="bim-note"
            data-element={selected?.id}
            hidden={frameState !== "ready"}
          >
            {explode.view?.part
              ? describeExploded(s, explode.view.part)
              : selectedRoute
                ? [
                    selectedRoute.id,
                    selectedRoute.from + " → " + selectedRoute.to,
                    "ขนาดระบุ " + selectedRoute.dn_mm + " มม.",
                    selectedRoute.length_m.toFixed(3) + " ม.",
                    "conductors" in selectedRoute
                      ? "สูงสุดในช่วง " + selectedRoute.conductors + " ตัวนำ"
                      : "รอตรวจ",
                  ].join(" · ")
                : selectedNode
                  ? [
                      selectedNode.id,
                      selectedNode.name,
                      "XYZ " +
                        [
                          selectedNode.x_m,
                          selectedNode.y_m,
                          selectedNode.level_m,
                        ]
                          .map((v) => v.toFixed(3))
                          .join(", ") +
                        " ม.",
                    ].join(" · ")
                  : selectedPipe
                    ? describePipe(s, selectedPipe)
                    : selected
                      ? [
                          selectedFixture ?? selected.category,
                          selectedFloor && "ชั้น " + selectedFloor.floor_number,
                          !selectedFixture && selected.id,
                        ]
                          .filter(Boolean)
                          .join(" · ")
                      : "ลากเพื่อหมุน · เลื่อนเพื่อซูม · คลิกเพื่อดูชิ้นส่วน"}
          </div>
          {layers.sanitary && !explode.open && <Plan s={s} id={floor.id} />}
        </div>
        {explode.open && (
          <aside className="bim-tools" aria-label="แยกชิ้นงาน">
            <h3>แยกชิ้นงาน</h3>
            <ExplodePanel
              s={s}
              control={explode}
              view={view}
              setView={setView}
              wall={wall}
              setWall={setWall}
              section={section}
              setSection={setSection}
              cut={cut}
              setCut={setCut}
              range={[bounds.min.x, bounds.max.x]}
              pick={pick}
              stage={stage}
            />
          </aside>
        )}
        <aside className="bim-tools" hidden={explode.open}>
          <h3>มุมมองบ้าน</h3>
          <select
            aria-label="มุมกล้อง"
            value={view}
            onChange={(event) => setView(event.target.value as View)}
          >
            {Object.entries(views).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <label>
            <input
              type="checkbox"
              data-layer="neutral"
              checked={layers.neutral}
              onChange={() => set({ ...layers, neutral: !layers.neutral })}
            />
            ตรวจรูปทรงด้วยสีพื้น
          </label>
          {catalog && (
            <label>
              <input
                type="checkbox"
                data-layer="look"
                checked={layers.look}
                onChange={() => {
                  pick(null);
                  set({ ...layers, look: !layers.look });
                }}
              />
              บ้านเสมือนจริงตาม Catalog
            </label>
          )}
          {presented && (
            <small className="bim-look">
              ภาพตกแต่งเพื่อดูหน้าตาบ้าน สัดส่วนต่างจากแบบได้
              ใช้วัดระยะหรือถอดปริมาณไม่ได้ ปิดตัวเลือกนี้เพื่อดูแบบประสานงาน
            </small>
          )}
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
          {(
            ["roof", "power", "lighting", "sanitary", "foundation"] as const
          ).map((k, i) => (
            <label key={k}>
              <input
                data-layer={k}
                type="checkbox"
                checked={layers[k]}
                onChange={() => set({ ...layers, [k]: !layers[k] })}
              />
              <i
                style={{
                  background: [
                    "#405e76",
                    "#ed3b41",
                    "#ffcd28",
                    "#00b5d9",
                    "#4e959c",
                  ][i],
                }}
              />
              {
                [
                  "หลังคา",
                  "ไฟฟ้ากำลัง",
                  "แสงสว่าง",
                  "สุขาภิบาล",
                  "ฐานรากและตอม่อ",
                ][i]
              }
            </label>
          ))}
          {(
            [
              [
                "conduits",
                "ท่อร้อยสายไฟ",
                s.layers.conduits,
                "#c33273",
                "#bd7814",
              ],
              [
                "site",
                "ท่อนอกบ้าน",
                s.layers.site_routes,
                "#1179cd",
                "#00866b",
              ],
              [
                "cooling",
                "คอยล์ร้อนและท่อแอร์",
                s.layers.cooling_routes,
                "#7257d6",
                "#3f9dc4",
              ],
              [
                "communication",
                "จุดและท่อสายสื่อสาร",
                s.layers.communication_routes,
                "#0b6e99",
                "#b3261e",
              ],
            ] as const
          ).map(([key, name, rows, first, second]) => {
            const count = rows?.length;
            if (!count) return null;
            return (
              <label key={key}>
                <input
                  type="checkbox"
                  data-layer={key}
                  checked={layers[key]}
                  onChange={() => {
                    pick(null);
                    set({ ...layers, [key]: !layers[key] });
                  }}
                />
                <i
                  style={{
                    background: `linear-gradient(90deg,${first} 50%,${second} 50%)`,
                  }}
                />
                {name} · {count} ช่วง
              </label>
            );
          })}
          {routeList.length > 0 && (
            <div className="bim-route-details">
              <RoutePicker
                key={`${s.lineage.design_run_id}:${reset}:${layers.conduits}:${layers.site}:${layers.cooling}:${layers.communication}`}
                routes={routeList}
                selected={selectedRoute}
                unit={
                  selected?.category === "cooling" && !selectedRoute
                    ? selected.id
                    : undefined
                }
                pick={pick}
              />
              {layers.site && (
                <div>
                  น้ำเงิน · น้ำดี / เขียว · น้ำทิ้ง / ส้ม · ท่ออากาศ{" "}
                  {s.layers.site_status === "PARTIAL" && " (ข้อมูลบางส่วน)"}
                </div>
              )}
              {layers.cooling && (
                <div>ม่วง · คอยล์ร้อนและท่อน้ำยา / ฟ้า · น้ำทิ้งแอร์</div>
              )}
              {layers.communication && (
                <div>
                  น้ำเงิน · เน็ตและทีวี / เขียว · WiFi / แดง · กล้อง / ม่วง ·
                  จุดรับสายเน็ต
                </div>
              )}
              {layers.conduits && <div>ชมพู · ไฟกำลัง / ส้ม · แสงสว่าง</div>}
              {selectedRoute && (
                <div data-testid="route-ends">
                  XYZ (ม.) ·{" "}
                  {selectedRoute.points[0]!.map((v) => v.toFixed(3)).join(", ")}{" "}
                  →{" "}
                  {selectedRoute.points
                    .at(-1)!
                    .map((v) => v.toFixed(3))
                    .join(", ")}
                </div>
              )}
              {selectedRoute && <RouteBreakdown s={s} route={selectedRoute} />}
              <div>
                แนวร่างและจุดอ้างอิง ขนาดระบุใช้แสดงผล ยังไม่ยืนยันระยะหลบ
              </div>
            </div>
          )}
          {housePipes.length > 0 && (
            <div className="bim-route-details">
              <div>
                น้ำเงิน · น้ำดี / เขียว · น้ำทิ้ง / น้ำตาล · น้ำโสโครก / ส้ม ·
                ท่ออากาศ
              </div>
              <select
                aria-label="เลือกท่อในบ้าน"
                value={selectedPipe?.id ?? ""}
                onChange={(e) => {
                  const pipe = housePipes.find((r) => r.id === e.target.value);
                  pick(
                    pipe
                      ? {
                          id: pipe.id,
                          category: "sanitary",
                          floor_id: pipe.floor_id,
                        }
                      : null,
                  );
                }}
              >
                <option value="">ดูท่อในบ้านทุกแนว</option>
                {housePipes.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.mark ?? r.id} · DN {r.dn_mm}
                  </option>
                ))}
              </select>
              {selectedPipe && (
                <div data-testid="pipe-source">
                  {selectedPipe.mark
                    ? `รหัส ${selectedPipe.mark} ตรงกับ PIPE-LAYOUT และแผ่น “รหัสแนวท่อ” ของ BOQ-SAN`
                    : `ค้นรหัส ${selectedPipe.id} ในแผ่น “รหัสแนวท่อ” ของ BOQ-SAN เพื่อดูรหัสที่พิมพ์ใน PIPE-LAYOUT`}
                </div>
              )}
            </div>
          )}
          {layers.sanitary && s.layers.hot_water && (
            <label>
              ท่อน้ำร้อนร่าง
              <select
                aria-label="ท่อน้ำร้อนร่าง"
                value={hot}
                onChange={(e) => setHot(e.target.value)}
              >
                <option value="">ไม่แสดง</option>
                {Object.keys(s.layers.hot_water).map((key) => (
                  <option key={key} value={key}>
                    {hotNames[key] ?? key}
                  </option>
                ))}
              </select>
            </label>
          )}
          <div className="bim-warning">
            <b>แบบร่าง · ยังไม่ใช้ก่อสร้าง</b>
            <div>จุดท่อขาด Z {s.layers.missing_z} จุด</div>
            <div>
              ท่อ XYZ {s.layers.xyz.length} · เฉพาะ XY {s.layers.xy.length} แนว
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
