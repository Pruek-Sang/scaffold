import type { CanvasProps, GLProps } from "@react-three/fiber";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import * as THREE from "three";
import { afterAll, beforeAll, expect, it, vi } from "vitest";
import { validateScene, type CoolingRoute, type XYZ } from "./scene";
import Viewer from "./Viewer";

const size = { width: 800, height: 600 };
let drawn: { scene: THREE.Scene; camera: THREE.Camera };

/** What Fiber hands to a `gl` function. Fiber does not export its name. */
type GLInput = Parameters<Extract<GLProps, (...args: never[]) => unknown>>[0];

/** Stands in for WebGL alone. Fiber, its events and the raycaster are real. */
function paint({ canvas }: GLInput) {
  return {
    domElement: canvas,
    info: { render: { triangles: 1 } },
    shadowMap: {},
    setRenderTarget: () => {},
    getContext: () => ({ isContextLost: () => false }),
    setPixelRatio() {},
    setSize() {},
    render(scene: THREE.Scene, camera: THREE.Camera) {
      scene.updateMatrixWorld();
      camera.updateMatrixWorld();
      drawn = { scene, camera };
      (scene.onAfterRender as () => void)();
    },
  };
}

// Vitest takes the CommonJS build of Fiber, which loads a second copy of Three.
// This is the ES build that Vite bundles. It shares one Three with the viewer.
vi.mock("@react-three/fiber", async () => {
  const fiber = await vi.importActual<typeof import("@react-three/fiber")>(
    "@react-three/fiber/dist/react-three-fiber.esm.js",
  );
  return {
    ...fiber,
    Canvas: (props: CanvasProps) => <fiber.Canvas {...props} gl={paint} />,
  };
});
// The sky reflection is a WebGL picture of its own.
vi.mock("./catalog", async (load) => ({
  ...(await load<typeof import("./catalog")>()),
  skyLight: () => ({ texture: null, dispose() {} }),
}));

// jsdom has no layout, pointer capture or modal dialog.
beforeAll(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(private measure: () => void) {}
      observe() {
        this.measure();
      }
      disconnect() {}
    },
  );
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockReturnValue({
    ...size,
    x: 0,
    y: 0,
    left: 0,
    top: 0,
    right: size.width,
    bottom: size.height,
    toJSON() {},
  });
  Object.assign(Element.prototype, {
    setPointerCapture() {},
    releasePointerCapture() {},
  });
  Object.assign(HTMLDialogElement.prototype, {
    showModal(this: HTMLDialogElement) {
      this.open = true;
    },
    close(this: HTMLDialogElement) {
      this.open = false;
    },
  });
});
afterAll(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const run = "76b04529-00cc-588a-8c82-1fec9e710f05";
const ground = "32f35931-ff7e-4a96-9a3c-927a63dcd82c";
const upper = "e0301b93-5a75-4e4c-a9d2-072b2f670845";

function refrigerant(
  unit: string,
  floor: string,
  length: number,
  points: XYZ[],
): CoolingRoute {
  return {
    id: unit + ":RF",
    unit_id: unit,
    system: "refrigerant",
    floor_id: floor,
    from: unit.replace("CU", "AC"),
    to: unit,
    dn_mm: 9.52,
    liquid_mm: 6.35,
    length_m: length,
    points,
  };
}

function condensate(
  unit: string,
  floor: string,
  length: number,
  points: XYZ[],
): CoolingRoute {
  return {
    id: unit + ":CD",
    unit_id: unit,
    system: "condensate",
    floor_id: floor,
    from: unit.replace("CU", "AC"),
    to: "จุดระบายน้ำทิ้งแอร์",
    dn_mm: 20,
    length_m: length,
    points,
  };
}

/**
 * CU-01, CU-04 and C-01:1 as BIM-MODEL.ifc of the HIP-LEFT-V1 run has them (W252).
 * One plain triangle stands in for the building.
 */
function house() {
  return validateScene(
    {
      schema: "scaffold.bim_3d_scene/1",
      units: "m",
      project_id: "p",
      archetype_id: "SC-2F-HIP",
      parking_side: "left",
      lineage: {
        design_run_id: run,
        spec_id: "8e0ee58f-e577-4d57-a767-3a89551c22f6",
      },
      storeys: [
        { id: ground, floor_number: 1, elevation_m: 0 },
        { id: upper, floor_number: 2, elevation_m: 3.2 },
      ],
      walls: [],
      foundations: [],
      pedestals: [],
      surfaces: { wall_ext: [2, 2, 0, 12, 2, 0, 12, 15, 6] },
      layers: {
        lighting: [],
        power: [],
        fixtures: [],
        missing_z: 0,
        schematic_ids: [],
        xyz: [],
        xy: [],
        conduits: [
          {
            id: "C-01:1",
            circuit_id: "C-01",
            floor_id: ground,
            layer: "lighting",
            conductors: 3,
            shared: true,
            from: "LP-1",
            to: "JB-01-14",
            dn_mm: 20,
            length_m: 6.2235,
            points: [
              [12.26, 4.4075, 1.5],
              [12.26, 4.4075, 3],
              [10.519, 4.4075, 3],
              [10.519, 7.166, 3],
              [10.519, 7.166, 2.776],
            ],
          },
        ],
        cooling_units: [
          {
            id: "CU-01",
            model: "RKQ12YV2S",
            room_id: "d56e7c24-f03d-4507-afd7-73de6454e810",
            floor_id: ground,
            x_m: 12.742,
            y_m: 10.9,
            z_m: 0.1,
            height_m: 0.55,
            footprint_m: [
              [12.6, 11.2375],
              [12.6, 10.5625],
              [12.884, 10.5625],
              [12.884, 11.2375],
            ],
          },
          {
            id: "CU-04",
            model: "RKQ09YV2S",
            room_id: "f5c62143-fae1-4cfe-8940-79dcc7d26a9c",
            floor_id: ground,
            x_m: 12.722,
            y_m: 7,
            z_m: 0.1,
            height_m: 0.418,
            footprint_m: [
              [12.6, 7.3475],
              [12.6, 6.6525],
              [12.844, 6.6525],
              [12.844, 7.3475],
            ],
          },
        ],
        cooling_routes: [
          refrigerant("CU-01", ground, 4.774, [
            [10.15, 10.925, 2.407],
            [12.5, 10.925, 2.407],
            [12.5, 10.9, 2.407],
            [12.5, 10.9, 0.25],
            [12.742, 10.9, 0.25],
          ]),
          condensate("CU-01", ground, 4.514, [
            [10.15, 10.925, 2.287],
            [12.5, 10.925, 2.2635],
            [12.5, 10.925, 0.1],
          ]),
          refrigerant("CU-04", upper, 8.999, [
            [10.845, 8.765, 5.607],
            [12.5, 8.765, 5.607],
            [12.5, 7, 5.607],
            [12.5, 7, 0.25],
            [12.722, 7, 0.25],
          ]),
          condensate("CU-04", upper, 7.026, [
            [10.845, 8.765, 5.487],
            [12.5, 8.765, 5.4705],
            [12.5, 8.765, 0.1],
          ]),
        ],
      },
    },
    "p",
    run,
  );
}

it("pulls the house apart, picks a moved part and puts everything back", async () => {
  const slow = { timeout: 10_000 };
  render(<Viewer scene={house()} onClose={vi.fn()} />);
  await waitFor(
    () =>
      expect(screen.getByTestId("bim-stage")).toHaveAttribute(
        "data-frame",
        "ready",
      ),
    slow,
  );
  const receiver = () =>
    drawn.scene.getObjectByName("shadow-receiver") as THREE.Mesh;
  const plane = receiver().geometry;
  const wasVisible = receiver().visible;
  const toggle = screen.getByRole("button", { name: "แยกชิ้นงาน" });
  fireEvent.click(toggle);
  const parts = () => drawn.scene.getObjectByName("exploded");
  await waitFor(() => expect(parts()).toBeDefined(), slow);
  expect(receiver().visible).toBe(false);
  expect(receiver().geometry).toBe(plane);
  // The wall would cover the unit, and systems start switched off by storey.
  for (const group of ["wall", "cooling"])
    fireEvent.click(document.querySelector(`[data-part-group="${group}"]`)!);
  fireEvent.click(screen.getByRole("button", { name: "ตามองค์ประกอบ" }));
  for (const group of ["wall", "cooling"])
    fireEvent.click(document.querySelector(`[data-part-group="${group}"]`)!);
  fireEvent.change(
    screen.getByRole("combobox", { name: "มุมกล้องของภาพแยกชิ้น" }),
    { target: { value: "right" } },
  );
  const cooling = () =>
    parts()!.children.find(
      (m) => m.userData.group === "cooling" && m.userData.floor === ground,
    )!;
  const slider = screen.getByRole("slider", { name: "ระยะแยก" });
  const codes = () => screen.getByRole("combobox", { name: "รหัสชิ้นงาน" });
  for (const percent of [100, 0]) {
    fireEvent.change(slider, { target: { value: String(percent) } });
    await waitFor(() => {
      expect(cooling().visible).toBe(true);
      expect(cooling().position.length() > 0).toBe(percent > 0);
      expect(
        JSON.parse(document.querySelector("canvas")!.dataset.camera!).view,
      ).toBe("right");
    }, slow);
    const { x, y, z } = cooling().position;
    press([unit[0] + x, unit[1] + y, unit[2] + z]);
    expect(badge()).toHaveAttribute("data-element", "CU-04");
    expect(codes()).toHaveValue("CU-04");
    // From the list to the model, then an empty click ends the selection.
    fireEvent.change(codes(), { target: { value: "CU-01" } });
    expect(badge()).toHaveAttribute("data-element", "CU-01");
    await waitFor(
      () => expect(drawn.scene.getObjectByName("highlight")).toBeDefined(),
      slow,
    );
    press(null);
    expect(badge()).not.toHaveAttribute("data-element");
  }
  fireEvent.click(toggle);
  await waitFor(() => expect(parts()).toBeUndefined(), slow);
  expect(receiver().visible).toBe(wasVisible);
  expect(receiver().geometry).toBe(plane);
  expect(document.querySelector(".bim-labels")).toBeNull();
}, 30_000);

const unit: XYZ = [12.722, 7, 0.309];
const riser: XYZ = [12.5, 7, 3];

/** Click where the camera shows a point of the model, or on the empty corner. */
function press(point: XYZ | null) {
  const { camera } = drawn;
  camera.updateMatrixWorld();
  const seen = point
    ? new THREE.Vector3(...point).project(camera)
    : new THREE.Vector3(-0.99, 0.99, 0);
  const canvas = document.querySelector("canvas")!;
  for (const type of ["pointerdown", "pointerup", "click"]) {
    const event = new MouseEvent(type, { bubbles: true });
    Object.defineProperties(event, {
      offsetX: { value: ((seen.x + 1) / 2) * size.width },
      offsetY: { value: ((1 - seen.y) / 2) * size.height },
    });
    fireEvent(canvas, event);
  }
}

const groups = () =>
  screen.getByRole("combobox", { name: "กรองช่วงท่อตามวงจร" });
const segments = () =>
  screen.getByRole<HTMLSelectElement>("combobox", { name: "เลือกช่วงท่อ" });
const listed = () => Array.from(segments().options, (option) => option.value);
const badge = () => document.querySelector(".bim-note");

it.each<[string, string[]]>([
  ["beside the conduits, as in W252", ["conduits", "cooling"]],
  ["with only its own layer on", ["cooling"]],
])(
  "follows CU-04 from the model to its pipes and back to all, %s",
  async (_, layers) => {
    const slow = { timeout: 10_000 };
    const { container } = render(<Viewer scene={house()} onClose={vi.fn()} />);
    await waitFor(
      () =>
        expect(screen.getByTestId("bim-stage")).toHaveAttribute(
          "data-frame",
          "ready",
        ),
      slow,
    );
    for (const layer of layers)
      fireEvent.click(container.querySelector(`[data-layer="${layer}"]`)!);
    fireEvent.change(screen.getByRole("combobox", { name: "มุมกล้อง" }), {
      target: { value: "right" },
    });
    await waitFor(
      () =>
        expect(drawn.scene.getObjectByName("CU-04")).toHaveProperty(
          "visible",
          true,
        ),
      slow,
    );

    const all = [
      "",
      ...(layers.includes("conduits") ? ["C-01:1"] : []),
      "CU-01:RF",
      "CU-01:CD",
      "CU-04:RF",
      "CU-04:CD",
    ];
    const expectAll = () => {
      expect(groups()).toHaveValue("");
      expect(segments()).toHaveValue("");
      expect(listed()).toEqual(all);
      expect(badge()).not.toHaveAttribute("data-element");
    };
    const expectUnit = (id: string, segment: string) => {
      expect(badge()).toHaveAttribute("data-element", id);
      expect(groups()).toHaveValue("cooling:CU-04");
      expect(segments()).toHaveValue(segment);
      expect(listed()).toEqual(["", "CU-04:RF", "CU-04:CD"]);
    };
    expectAll();

    press(unit);
    expectUnit("CU-04", "");
    fireEvent.change(groups(), { target: { value: "" } });
    expectAll();

    press(riser);
    expectUnit("CU-04:RF", "CU-04:RF");
    press(null);
    expectAll();

    press(unit);
    fireEvent.change(segments(), { target: { value: "CU-04:CD" } });
    expectUnit("CU-04:CD", "CU-04:CD");
    fireEvent.click(screen.getByRole("button", { name: "กลับมุมเริ่มต้น" }));
    expectAll();
  },
  30_000, // Sculpts the catalogue house too.
);
