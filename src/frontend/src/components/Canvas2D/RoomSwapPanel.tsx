import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import {
  ApiError,
  commitBoundedLayout,
  fetchLayoutPromotion,
  previewBoundedLayout,
} from "../../services/scaffoldApi";
import { layoutDraftsKey } from "../../services/projectQueryKeys";
import { gateNames } from "./layoutGates";
import type { RoomLayoutDTO } from "./types";

type SwapRoom = RoomLayoutDTO & { room_code: string };

function explain(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 403)
      return "บัญชีนี้ดูตัวอย่างได้ แต่บันทึกผังไม่ได้ กรุณาให้เจ้าของโครงการหรือวิศวกรบันทึก";
    if (error.code === "LAYOUT_FRAME_MISMATCH")
      return "แบบนี้สร้างก่อนมีกรอบบ้านสำหรับสลับห้อง กรุณาส่ง Brief และคำนวณใหม่ก่อน";
    if (error.status === 409)
      return "ผังนี้ไม่ใช่รุ่นล่าสุดหรือข้อมูลเปลี่ยนไปแล้ว กรุณาเปิดรุ่นล่าสุดแล้วดูตัวอย่างใหม่";
    return `บันทึกผังไม่สำเร็จ แบบหลักยังเป็นรุ่นเดิม กรุณาดูตัวอย่างใหม่หรือแจ้งผู้ดูแล (รหัส ${error.status})`;
  }
  return "เชื่อมต่อไม่สำเร็จ กรุณาลองอีกครั้ง";
}

/** Swap two rooms of one floor. The server solves, checks and recalculates the whole house. */
export default function RoomSwapPanel({
  projectId,
  runId,
  rooms,
  current = true,
  check,
  onRecheck,
  onOpenCurrent,
  onCommitted,
}: {
  projectId: string;
  runId: string;
  rooms: RoomLayoutDTO[];
  /** False for an earlier version or a draft. The server refuses to swap those. */
  current?: boolean;
  /** The current run is still being looked up, or the lookup failed. */
  check?: "pending" | "error";
  onRecheck?: () => void;
  /** Called with the link to the main design, which may be the open address. */
  onOpenCurrent?: () => void;
  onCommitted: (runId: string) => void;
}) {
  const queryClient = useQueryClient();
  const [first, setFirst] = useState("");
  const [second, setSecond] = useState("");
  const choices = rooms.filter((room): room is SwapRoom =>
    Boolean(room.room_code),
  );
  const specId = rooms[0]?.source_spec_id;
  const request = {
    swap: [first, second] as [string, string],
    source_run_id: runId,
  };
  const preview = useMutation({
    mutationFn: () => previewBoundedLayout(projectId, specId!, request),
  });
  const commit = useMutation({
    mutationFn: () =>
      commitBoundedLayout(projectId, specId!, {
        ...request,
        draft_id: preview.data!.draft_id,
        source_fingerprint: preview.data!.source_fingerprint,
      }),
    onSuccess: () =>
      void queryClient.invalidateQueries({
        queryKey: layoutDraftsKey(projectId),
      }),
  });
  const saved = commit.data;
  // The documents are still being written when the request returns, so follow the draft.
  const progress = useQuery({
    queryKey: ["layout-promotion", projectId, saved?.spec_id, saved?.promotion],
    queryFn: ({ signal }) =>
      fetchLayoutPromotion(projectId, saved!.spec_id, signal),
    enabled: Boolean(saved),
    initialData: saved?.promotion,
    refetchInterval: (query) =>
      query.state.data?.status === "checking" ||
      query.state.data?.status === "calculating"
        ? 3000
        : false,
  });
  const promotion = saved ? progress.data : undefined;
  const opened =
    promotion?.status === "promoted" ? promotion.design_run_id : null;
  const announced = useRef<string | null>(null);
  useEffect(() => {
    // The parent passes a new callback on every render. Open each new run once.
    if (!opened || announced.current === opened) return;
    announced.current = opened;
    onCommitted(opened);
  }, [opened, onCommitted]);
  const working =
    promotion?.status === "checking" || promotion?.status === "calculating";
  const retry = promotion?.status === "held";
  if (choices.length < 2 || !specId) return null;
  // A swap saved here makes its own source an earlier version. Keep following it until the new run opens.
  if (!current && !saved)
    return (
      <div className="canvas-tool-section" data-testid="room-swap-panel">
        <h2>สลับห้องในชั้นนี้</h2>
        {check === "pending" ? (
          <p role="status">กำลังตรวจว่าเป็นแบบหลัก…</p>
        ) : check === "error" ? (
          <p role="note">
            ตรวจไม่ได้ว่าเป็นแบบหลัก จึงดูได้อย่างเดียว{" "}
            <button type="button" onClick={onRecheck}>
              ตรวจอีกครั้ง
            </button>
          </p>
        ) : (
          <p role="note">
            แบบที่เปิดอยู่ไม่ใช่แบบหลัก จึงดูได้อย่างเดียว{" "}
            <Link to={`/projects/${projectId}/canvas`} onClick={onOpenCurrent}>
              เปิดแบบหลักเพื่อสลับห้อง
            </Link>
          </p>
        )}
      </div>
    );

  const choose = (set: (code: string) => void) => (code: string) => {
    set(code);
    preview.reset();
    commit.reset();
  };
  const busy = preview.isPending || commit.isPending || working;
  const draft = preview.data;
  const feasible = draft?.status === "FEASIBLE";
  const failure = preview.error ?? commit.error;
  const outdated =
    promotion?.status === "superseded" ||
    (failure instanceof ApiError &&
      failure.status === 409 &&
      failure.code !== "LAYOUT_FRAME_MISMATCH");

  return (
    <div className="canvas-tool-section" data-testid="room-swap-panel">
      <h2>สลับห้องในชั้นนี้</h2>
      {(
        [
          ["ห้องแรก", first, second, setFirst],
          ["ห้องที่สอง", second, first, setSecond],
        ] as const
      ).map(([label, value, other, set]) => (
        <label key={label}>
          {label}{" "}
          <select
            value={value}
            disabled={busy || commit.isSuccess}
            onChange={(event) => choose(set)(event.target.value)}
          >
            <option value="">เลือกห้อง</option>
            {choices
              .filter((room) => room.room_code !== other)
              .map((room) => (
                <option key={room.room_code} value={room.room_code}>
                  {room.name} ({room.room_code})
                </option>
              ))}
          </select>
        </label>
      ))}
      <button
        type="button"
        className="catalog-item"
        disabled={!first || !second || busy || commit.isSuccess}
        onClick={() => {
          commit.reset();
          preview.mutate();
        }}
      >
        {preview.isPending ? "กำลังตรวจผัง…" : "ดูตัวอย่าง"}
      </button>
      {draft && !feasible && (
        <div role="alert">
          <p>สลับคู่นี้ไม่ได้</p>
          <ul>
            {draft.infeasibility_reasons.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
        </div>
      )}
      {draft && feasible && (
        <>
          <p role="status">
            สลับได้ เมื่อบันทึก ระบบจะคำนวณทั้งหลังเป็นร่าง
            แล้วเปลี่ยนแบบหลักเมื่อผ่านการตรวจเท่านั้น รุ่นเดิมยังเปิดดูได้
          </p>
          {draft.warnings.length > 0 && (
            <ul aria-label="ข้อควรตรวจ">
              {draft.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          )}
          <button
            type="button"
            className="catalog-item"
            disabled={busy || (commit.isSuccess && !retry)}
            onClick={() => commit.mutate()}
          >
            {commit.isPending
              ? "กำลังคำนวณทั้งหลัง…"
              : retry
                ? "คำนวณร่างนี้อีกครั้ง"
                : "บันทึกและคำนวณทั้งหลัง"}
          </button>
        </>
      )}
      {failure && <p role="alert">{explain(failure)}</p>}
      {working && (
        <p role="status">
          คำนวณเสร็จแล้ว กำลังทำเอกสารและตรวจร่างรุ่น {saved?.version}…
          แบบหลักยังเป็นรุ่นเดิม
        </p>
      )}
      {promotion?.status === "held" && (
        <div role="alert">
          <p>ร่างรุ่น {saved?.version} ยังไม่ผ่าน แบบหลักยังเป็นรุ่นเดิม</p>
          <ul>
            {gateNames(promotion, "FAIL").map((name) => (
              <li key={name}>ตรวจไม่ผ่านด้าน{name}</li>
            ))}
            {gateNames(promotion, "OPEN").map((name) => (
              <li key={name}>รอข้อมูลด้าน{name}</li>
            ))}
            {gateNames(promotion, "NOT_REGISTERED").map((name) => (
              <li key={name}>ยังไม่มีผลตรวจด้าน{name}</li>
            ))}
          </ul>
        </div>
      )}
      {promotion?.status === "superseded" && (
        <p role="alert">
          มีรุ่นใหม่กว่าเกิดขึ้นระหว่างคำนวณ ร่างนี้จึงไม่ถูกใช้
          กรุณาเปิดรุ่นล่าสุดแล้วลองใหม่
        </p>
      )}
      {outdated && (
        <Link to={`/projects/${projectId}/canvas`} onClick={onOpenCurrent}>
          เปิดแบบหลักล่าสุด
        </Link>
      )}
      {progress.isError && (
        <p role="alert">อ่านสถานะร่างไม่ได้ กำลังลองอีกครั้ง</p>
      )}
    </div>
  );
}
