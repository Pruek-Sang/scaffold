import { useState } from "react";
import { useMutation } from "@tanstack/react-query";

import {
  ApiError,
  commitBoundedLayout,
  previewBoundedLayout,
} from "../../services/scaffoldApi";
import type { RoomLayoutDTO } from "./types";

type SwapRoom = RoomLayoutDTO & { room_code: string };

function explain(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 403)
      return "บัญชีนี้ดูตัวอย่างได้ แต่บันทึกผังไม่ได้ กรุณาให้เจ้าของโครงการหรือวิศวกรบันทึก";
    if (error.status === 409)
      return `ผังนี้ไม่ใช่รุ่นล่าสุดหรือข้อมูลเปลี่ยนไปแล้ว กรุณาเปิดรุ่นล่าสุดแล้วดูตัวอย่างใหม่ (${error.message})`;
    return error.message;
  }
  return "เชื่อมต่อไม่สำเร็จ กรุณาลองอีกครั้ง";
}

/** Swap two rooms of one floor. The server solves, checks and recalculates the whole house. */
export default function RoomSwapPanel({
  projectId,
  runId,
  rooms,
  onCommitted,
}: {
  projectId: string;
  runId: string;
  rooms: RoomLayoutDTO[];
  onCommitted: (runId: string) => void;
}) {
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
    onSuccess: (result) => {
      if (result.run_status === "completed" && result.design_run_id)
        onCommitted(result.design_run_id);
    },
  });
  if (choices.length < 2 || !specId) return null;

  const choose = (set: (code: string) => void) => (code: string) => {
    set(code);
    preview.reset();
    commit.reset();
  };
  const busy = preview.isPending || commit.isPending;
  const draft = preview.data;
  const feasible = draft?.status === "FEASIBLE";
  const failure = preview.error ?? commit.error;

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
            สลับได้ เมื่อบันทึก ระบบจะคำนวณทั้งหลังใหม่เป็นรุ่นใหม่
            รุ่นเดิมยังเปิดดูได้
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
            disabled={busy || commit.isSuccess}
            onClick={() => commit.mutate()}
          >
            {commit.isPending
              ? "กำลังคำนวณทั้งหลัง…"
              : "บันทึกและคำนวณทั้งหลัง"}
          </button>
        </>
      )}
      {failure && <p role="alert">{explain(failure)}</p>}
      {commit.data && commit.data.run_status !== "completed" && (
        <p role="alert">
          บันทึกผังรุ่น {commit.data.version} แล้ว แต่คำนวณไม่สำเร็จ
          กรุณาคำนวณรุ่นนี้อีกครั้งก่อนใช้แบบ
        </p>
      )}
    </div>
  );
}
