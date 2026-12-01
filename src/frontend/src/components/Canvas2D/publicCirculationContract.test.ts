import { describe, expectTypeOf, it } from "vitest";

import type { CanvasDataDTO as ApiCanvasDataDTO } from "../../services/scaffoldApi";
import type { FloorLayoutDTO } from "./types";

type CirculationStatus = "complete" | "incomplete" | "empty" | "needs_data";

describe("public circulation transport contract", () => {
  it("retains unresolved status and exact blocked source IDs", () => {
    expectTypeOf<
      ApiCanvasDataDTO["floors"][number]["circulation_status"]
    >().toEqualTypeOf<CirculationStatus>();
    expectTypeOf<
      FloorLayoutDTO["circulation_status"]
    >().toEqualTypeOf<CirculationStatus>();
    expectTypeOf<
      ApiCanvasDataDTO["floors"][number]["public_access_status"]
    >().toEqualTypeOf<CirculationStatus | undefined>();
    expectTypeOf<FloorLayoutDTO["public_access_status"]>().toEqualTypeOf<
      CirculationStatus | undefined
    >();
    expectTypeOf<
      ApiCanvasDataDTO["floors"][number]["public_access_blocked_room_ids"]
    >().toEqualTypeOf<string[] | undefined>();
    expectTypeOf<
      FloorLayoutDTO["public_access_blocked_room_ids"]
    >().toEqualTypeOf<string[] | undefined>();
  });
});
