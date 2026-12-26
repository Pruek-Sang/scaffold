import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import * as api from "../../services/scaffoldApi";
import { DEFAULT_LAYERS, type LayerId, type PlanModel } from "./planLayers";
import { samplePlan } from "./planLayers.fixture";
import { usePlanLayers } from "./usePlanLayers";

const planOf = (run: string): PlanModel => ({
  ...samplePlan(),
  lineage: { design_run_id: run, spec_id: "s" },
});

function open(run = "r", floor = "f1") {
  const client = new QueryClient();
  return renderHook(
    (props: { run: string; floor: string }) =>
      usePlanLayers("p", props.run, props.floor),
    {
      initialProps: { run, floor },
      wrapper: ({ children }: { children: ReactNode }) => (
        <QueryClientProvider client={client}>{children}</QueryClientProvider>
      ),
    },
  );
}
const withLayers = (...ids: LayerId[]) => new Set([...DEFAULT_LAYERS, ...ids]);

describe("usePlanLayers", () => {
  const request = vi.spyOn(api, "apiRequest");
  beforeEach(() => void request.mockReset());
  afterEach(cleanup);

  it("asks for the open run only when a system is switched on", async () => {
    request.mockImplementation(async () => planOf("r") as never);
    const { result, rerender } = open();
    expect(request).not.toHaveBeenCalled();
    act(() => result.current.changeLayers(withLayers("lights")));
    await waitFor(() => expect(result.current.systems).toBeDefined());
    expect(request.mock.calls.map(([path]) => path)).toEqual([
      "/projects/p/design-runs/r/bim/scene.json?view=plan",
    ]);
    expect(result.current.systems!.devices).toHaveLength(5);
    // Another floor of the same run needs no second request.
    rerender({ run: "r", floor: "f2" });
    expect(result.current.systems!.devices).toHaveLength(0);
    expect(result.current.systems!.beams).toHaveLength(1);
    expect(request).toHaveBeenCalledOnce();
    act(() => result.current.changeLayers(DEFAULT_LAYERS));
    expect(result.current.systems).toBeUndefined();
  });

  it("clears the old run at once and ignores its late answer", async () => {
    const answers = new Map<string, (plan: PlanModel) => void>();
    request.mockImplementation(
      (path) =>
        new Promise((done) =>
          answers.set(path.split("/")[4]!, done as (plan: PlanModel) => void),
        ),
    );
    const { result, rerender } = open("old");
    act(() => result.current.changeLayers(withLayers("beams")));
    await waitFor(() => expect(answers.has("old")).toBe(true));
    rerender({ run: "new", floor: "f1" });
    await waitFor(() => expect(answers.has("new")).toBe(true));
    const fresh = planOf("new");
    fresh.columns[0]!.id = "fresh";
    await act(async () => answers.get("new")!(fresh));
    await waitFor(() => expect(result.current.systems).toBeDefined());
    await act(async () => answers.get("old")!(planOf("old")));
    expect(result.current.systems!.columns[0]!.id).toBe("fresh");
    rerender({ run: "third", floor: "f1" });
    expect(result.current.systems).toBeUndefined();
    expect(result.current.loading).toBe(true);
  });

  it.each([
    [409, "ยังคำนวณไม่เสร็จ"],
    [503, "กำลังทำงานเต็ม"],
    [422, "ไม่ครบ"],
    [403, "ไม่มีสิทธิ์"],
    [404, "ไม่พบ"],
    [500, "โหลดงานระบบไม่ได้"],
  ])("explains a %i answer and keeps the ticks", async (status, text) => {
    request.mockRejectedValueOnce(new api.ApiError("server text", status));
    const { result } = open();
    act(() => result.current.changeLayers(withLayers("lights")));
    await waitFor(() => expect(result.current.error).toContain(text));
    expect(result.current.visible.has("lights")).toBe(true);
    expect(result.current.systems).toBeUndefined();
    request.mockResolvedValue(planOf("r") as never);
    act(() => result.current.retry());
    await waitFor(() => expect(result.current.systems).toBeDefined());
    expect(result.current.error).toBeUndefined();
    // Every request named the open run.
    for (const [path] of request.mock.calls)
      expect(path).toContain("/design-runs/r/");
  });

  it("refuses the answer of another run and an unknown floor", async () => {
    request.mockResolvedValue(planOf("main") as never);
    const { result, rerender } = open();
    act(() => result.current.changeLayers(withLayers("lights")));
    await waitFor(() => expect(result.current.error).toContain("ไม่ตรงกับ"));
    expect(result.current.systems).toBeUndefined();
    rerender({ run: "main", floor: "attic" });
    await waitFor(() => expect(result.current.error).toContain("ไม่พบชั้นนี้"));
  });

  it("lets the blueprint add its pipes and take away only those", async () => {
    request.mockResolvedValue(planOf("r") as never);
    const { result } = open();
    act(() => result.current.changeLayers(withLayers("supply", "lights")));
    act(() => result.current.toggleBlueprint());
    expect([...result.current.visible]).toEqual([
      ...withLayers("supply", "lights", "drain", "soil", "vent"),
    ]);
    await waitFor(() => expect(result.current.blueprint).toBeDefined());
    act(() => result.current.toggleBlueprint());
    expect(result.current.visible).toEqual(withLayers("supply", "lights"));
    expect(result.current.blueprint).toBeUndefined();
  });
});
