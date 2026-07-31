import { describe, expect, it } from "vitest";

import {
  canRenderRoomPlanDetail,
  getRoomPlanDetailKind,
} from "./roomPlanDetailKind";

describe("room plan detail classifier", () => {
  it.each([
    ["master_bedroom", "bedroom"],
    ["bathroom", "bathroom"],
    ["kitchen", "kitchen"],
    ["living_room", "living"],
    ["dining_room", "dining"],
    ["parking", "parking"],
    ["utility", "utility"],
    ["hallway", "circulation"],
  ] as const)(
    "maps %s from Brief intent to %s detail",
    (roomType, expected) => {
      expect(getRoomPlanDetailKind(roomType)).toBe(expected);
    },
  );

  it("does not invent a symbol for an unknown room type", () => {
    expect(getRoomPlanDetailKind("special_user_room")).toBe("none");
  });

  it("reserves separate label and detail zones by suppressing detail in compact rooms", () => {
    expect(canRenderRoomPlanDetail("bathroom", 56, 52)).toBe(false);
    expect(canRenderRoomPlanDetail("bathroom", 140, 112)).toBe(true);
    expect(canRenderRoomPlanDetail("special_user_room", 140, 112)).toBe(false);
  });
});
