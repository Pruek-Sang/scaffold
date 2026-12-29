import type { PlanModel } from "./planLayers";

/** A small two-storey run for tests. It holds gaps on purpose. */
export function samplePlan(): PlanModel {
  const pipe = (
    id: string,
    system: string,
    floor_id: string,
    points: [number, number, number][],
  ) => ({ id, system, floor_id, points, dn_mm: 50, mark: `M-${id}` });
  const device = (id: string, type: string, circuit_id: string | null) => ({
    id,
    type,
    circuit_id,
    floor_id: "f1",
    x_m: 1,
    y_m: 2,
    z_m: 1,
    label: id,
  });
  return {
    schema: "scaffold.bim_plan/1",
    units: "m",
    project_id: "p",
    lineage: { design_run_id: "r", spec_id: "s" },
    storeys: [
      { id: "f2", floor_number: 2, elevation_m: 3 },
      { id: "f1", floor_number: 1, elevation_m: 0 },
    ],
    walls: [],
    foundations: [
      {
        id: "pad",
        code: "F1",
        center_m: [0, 0],
        top_z_m: -1,
        depth_m: 0.3,
        width_m: 1,
        length_m: 1,
      },
    ],
    grids: [{ id: "a", axis_label: "A", axis_direction: "X", position_m: 1.5 }],
    columns: [
      {
        id: "c1",
        label: "C1",
        floor_id: "f1",
        x_m: 0,
        y_m: 0,
        width_m: 0.2,
        depth_m: 0.2,
      },
    ],
    beams: [
      {
        id: "b1",
        code: "B1",
        floor_id: "f2",
        start_m: [0, 0],
        end_m: [4, 0],
        width_m: 0.2,
      },
    ],
    layers: {
      lighting: [device("l1", "light", "C-01"), device("s1", "switch", "C-01")],
      power: [
        device("o1", "receptacle", "C-02"),
        device("db", "distribution_panel", null),
        device("p1", "pump", null),
      ],
      fixtures: [],
      missing_z: 1,
      schematic_ids: ["RISER-X"],
      conduits: [
        {
          id: "C-01:1",
          circuit_id: "C-01",
          layer: "lighting",
          conductors: 3,
          floor_id: "f1",
          from: "LP-1",
          to: "l1",
          dn_mm: 20,
          length_m: 2,
          points: [
            [0, 0, 1],
            [2, 0, 1],
          ],
        },
      ],
      cooling_units: [
        {
          id: "CU-01",
          model: "RKM09",
          room_id: "bed",
          floor_id: "f1",
          x_m: 5,
          y_m: 1,
          z_m: 0.1,
          height_m: 0.55,
          footprint_m: [
            [4.8, 0.6],
            [5.2, 0.6],
            [5.2, 1.4],
            [4.8, 1.4],
          ],
        },
      ],
      cooling_routes: [
        {
          id: "CU-01:RF",
          unit_id: "CU-01",
          system: "refrigerant",
          floor_id: "f2",
          from: "AC CU-01",
          to: "CU-01",
          dn_mm: 9.52,
          liquid_mm: 6.35,
          length_m: 8,
          points: [
            [0, 1, 5],
            [4, 1, 5],
            [4, 1, 1],
          ],
        },
      ],
      communication_points: [
        {
          id: "RK-01",
          kind: "rack",
          room_id: "bed",
          floor_id: "f1",
          x_m: 0,
          y_m: 2,
          z_m: 1.8,
        },
        {
          id: "DT-01",
          kind: "data_tv",
          room_id: "bed",
          floor_id: "f1",
          x_m: 3,
          y_m: 2,
          z_m: 1.8,
        },
      ],
      communication_routes: [
        {
          id: "DT-01:CD",
          point_id: "DT-01",
          system: "data_tv",
          cables: 2,
          floor_id: "f1",
          from: "RK-01",
          to: "DT-01",
          dn_mm: 20,
          length_m: 3,
          points: [
            [0, 2, 1.8],
            [3, 2, 1.8],
          ],
        },
      ],
      xyz: [
        pipe("cold", "supply", "f1", [
          [1, 1, 0.5],
          [1, 1, 3],
          [1, 1, 3.6],
          [2, 1, 3.6],
        ]),
        pipe("soil", "soil", "f1", [
          [4, 1, 2.8],
          [4, 1, -0.8],
        ]),
        pipe("odd", "gas", "f1", [
          [0, 0, 1],
          [1, 0, 1],
        ]),
      ],
      xy: [
        {
          id: "flat",
          system: "drain",
          floor_id: "f1",
          dn_mm: 50,
          points: [
            [0, 0, null],
            [2, 0, 0.1],
          ],
        },
      ],
    },
  };
}
