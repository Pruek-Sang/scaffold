import { useCallback, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { ApiError } from "../../services/scaffoldApi";
import {
  DEFAULT_LAYERS,
  PIPE_LAYERS,
  fetchPlan,
  floorSystems,
  needsSystems,
  type LayerId,
} from "./planLayers";

function reason(error: unknown): string {
  const status = error instanceof ApiError ? error.status : 0;
  if (status === 401)
    return "ยืนยันการเข้าสู่ระบบไม่ได้ จึงยังไม่แสดงงานระบบที่เลือกบนผัง";
  if (status === 409) return "รุ่นนี้ยังคำนวณไม่เสร็จ จึงยังไม่มีข้อมูลงานระบบ";
  if (status === 422) return "ข้อมูลงานระบบของรุ่นนี้ไม่ครบ จึงแสดงบนผังไม่ได้";
  if (status === 403) return "บัญชีนี้ไม่มีสิทธิ์เปิดข้อมูลงานระบบของรุ่นนี้";
  if (status === 503) return "เซิร์ฟเวอร์กำลังทำงานเต็ม กรุณาลองอีกครั้ง";
  if (status === 404) return "ไม่พบข้อมูลงานระบบของรุ่นนี้";
  if (error instanceof Error && !status && error.name === "Error")
    return error.message;
  return "โหลดงานระบบไม่ได้";
}

/** The layers that are on, and the systems of the open run once a layer needs them. */
export function usePlanLayers(
  projectId: string,
  run: string | undefined,
  floorId: string | undefined,
  initialLayers?: readonly LayerId[],
) {
  const [visible, setVisible] = useState<ReadonlySet<LayerId>>(() =>
    initialLayers ? new Set(initialLayers) : DEFAULT_LAYERS,
  );
  const [blueprint, setBlueprint] = useState(false);
  const [added, setAdded] = useState<LayerId[]>([]);
  const wanted = blueprint || needsSystems(visible);
  const query = useQuery({
    enabled: Boolean(run && wanted),
    // The run is part of the key, so a late answer never lands on another run.
    queryKey: ["bim-plan", projectId, run],
    queryFn: ({ signal }) => fetchPlan(projectId, run!, signal),
    retry: false,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    gcTime: 0,
  });
  const loaded = query.isSuccess && !query.isFetching && wanted;
  const plan = loaded ? query.data : undefined;
  const systems = useMemo(
    () => (plan && floorId ? floorSystems(plan, floorId) : null),
    [plan, floorId],
  );

  let error: string | undefined;
  if (wanted && !run) error = "ยังไม่มีรุ่นแบบที่เปิดดูงานระบบได้";
  else if (wanted && query.isError) error = reason(query.error);
  else if (plan && !systems) error = "ไม่พบชั้นนี้ในข้อมูลงานระบบ";

  const toggleBlueprint = useCallback(() => {
    const next = new Set(visible);
    if (blueprint) {
      // Only take away the pipes that this button switched on.
      for (const id of added) next.delete(id);
      setAdded([]);
    } else {
      const missing = PIPE_LAYERS.filter((id) => !next.has(id));
      for (const id of missing) next.add(id);
      setAdded(missing);
    }
    setVisible(next);
    setBlueprint(!blueprint);
  }, [added, blueprint, visible]);

  const changeLayers = useCallback(
    (next: ReadonlySet<LayerId>) => {
      // A layer that the reader touched is no longer the button's to remove.
      setAdded((ids) => ids.filter((id) => next.has(id)));
      setVisible(next);
    },
    [setVisible],
  );

  return {
    visible,
    changeLayers,
    blueprint: blueprint ? plan : undefined,
    blueprintOn: blueprint,
    toggleBlueprint,
    systems: systems ?? undefined,
    loading: Boolean(run && wanted && query.isFetching),
    error,
    needsLogin:
      wanted && query.error instanceof ApiError && query.error.status === 401,
    missingLevels: blueprint && plan ? plan.layers.missing_z : undefined,
    retry: () => void query.refetch(),
  };
}
