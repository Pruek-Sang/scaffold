import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";

import {
  fetchLayoutDrafts,
  type LayoutDraftSummary,
} from "../../services/scaffoldApi";
import {
  layoutDraftsKey,
  runExportsKey,
  scheduleKey,
} from "../../services/projectQueryKeys";
import { fetchRevisionPage } from "../../services/runHistory";
import LayoutGateNotice from "./LayoutGateNotice";

const STATUS: Record<LayoutDraftSummary["status"], string> = {
  calculating: "กำลังคำนวณ",
  checking: "กำลังทำเอกสารและตรวจ",
  held: "ตรวจยังไม่ผ่าน",
  superseded: "มีรุ่นใหม่กว่าแล้ว",
};

/** Open a layout that never became the active design. Each link names its own run. */
export default function LayoutDraftLinks({
  projectId,
  page,
  openRunId,
  openSpecId,
}: {
  projectId: string;
  page: "canvas" | "documents";
  openRunId?: string | null;
  /** The revision of the open run, when the page already knows it. */
  openSpecId?: string | null;
}) {
  const drafts = useQuery({
    queryKey: layoutDraftsKey(projectId),
    queryFn: ({ signal }) => fetchLayoutDrafts(projectId, signal),
    refetchInterval: (query) =>
      query.state.data?.some(
        ({ status }) => status === "calculating" || status === "checking",
      )
        ? 15_000
        : false,
  });
  const openByRun = openRunId
    ? drafts.data?.find((draft) => draft.design_run_id === openRunId)
    : undefined;
  // A draft names only its last checked run, and the list stops at the newest ones.
  const unlisted = Boolean(openRunId && drafts.data && !openByRun);
  // The canvas reads the revision from its plan and explains it there.
  const lookUp = unlisted && !openSpecId && page === "documents";
  const lookup = useQuery({
    enabled: lookUp,
    queryKey: ["run-spec", projectId, openRunId],
    queryFn: async ({ signal }) => {
      const { runs } = await fetchRevisionPage(projectId, signal, {
        run: openRunId!,
      });
      return runs.find((run) => run.id === openRunId)!;
    },
    retry: false,
  });
  const client = useQueryClient();
  const checking = useRef<{
    projectId: string;
    runId: string;
    specId: string;
  } | null>(null);
  const { refetch } = lookup;
  useEffect(() => {
    const previous = checking.current;
    checking.current = null;
    if (page !== "documents" || !openRunId || drafts.isError) return;
    if (openByRun?.status === "checking") {
      checking.current = {
        projectId,
        runId: openRunId,
        specId: openByRun.spec_id,
      };
      return;
    }
    // Leaving the draft list can also mean falling outside its newest entries.
    if (
      !lookUp ||
      previous?.projectId !== projectId ||
      previous.runId !== openRunId
    )
      return;
    let active = true;
    // Join the history lookup, or refresh it if an earlier visit was cached.
    void refetch({ cancelRefetch: false }).then(({ data: run, isSuccess }) => {
      if (
        !active ||
        !isSuccess ||
        run?.project_id !== projectId ||
        run.id !== openRunId ||
        run.spec_id !== previous.specId ||
        run.status !== "completed" ||
        run.draft_status !== "promoted" ||
        run.is_current !== true
      )
        return;
      // Only a fresh matching schedule can unlock the document session.
      void client.invalidateQueries({
        queryKey: scheduleKey(projectId),
        exact: true,
      });
      void client.invalidateQueries({
        queryKey: runExportsKey(openRunId),
        exact: true,
      });
    });
    return () => {
      active = false;
    };
  }, [
    client,
    drafts.isError,
    lookUp,
    openByRun,
    openRunId,
    page,
    projectId,
    refetch,
  ]);

  if (drafts.isError)
    return <p role="alert">อ่านรายการผังร่างไม่ได้ กรุณาโหลดหน้าใหม่</p>;
  if (!drafts.data) return null;

  const root = `/projects/${projectId}`;
  const found = lookUp ? lookup.data : undefined;
  const specId = openSpecId ?? found?.spec_id;
  const open = unlisted
    ? drafts.data.find((draft) => draft.spec_id === specId)
    : openByRun;
  // Too old for the list, so only the history can say that this run is a draft.
  const older =
    !open && found?.draft_status && found.draft_status !== "promoted"
      ? found
      : undefined;
  const settled =
    older?.draft_status === "held" || older?.draft_status === "superseded";
  const asking = lookUp && !found;
  if (!drafts.data.length && !asking && !older) return null;
  return (
    <section
      className="canvas-tool-section"
      aria-label="ผังร่าง"
      data-testid="layout-draft-links"
    >
      <h2>ผังร่าง</h2>
      {lookUp && lookup.isPending && (
        <p role="status">กำลังตรวจว่าผลคำนวณที่เปิดอยู่เป็นร่างหรือไม่…</p>
      )}
      {lookUp && lookup.isError && (
        <p role="alert">
          ตรวจไม่ได้ว่าผลคำนวณที่เปิดอยู่เป็นร่างหรือไม่ กรุณาโหลดหน้าใหม่
        </p>
      )}
      {open && (
        <p role="note">
          {openByRun ? "กำลังดูร่างรุ่น" : "กำลังดูผลคำนวณอีกชุดของร่างรุ่น"}{" "}
          {open.version} ซึ่งยังไม่ใช่แบบหลัก{" "}
          <Link to={`${root}/${page}`}>กลับไปแบบหลัก</Link>
        </p>
      )}
      {/* The canvas already shows this notice beside its plan. */}
      {page === "documents" && open?.status === "held" && (
        <LayoutGateNotice
          projectId={projectId}
          specId={open.spec_id}
          runId={openRunId}
        />
      )}
      {older && (
        <p role="note">
          {settled
            ? `กำลังดูร่างรุ่น ${older.version} ซึ่งยังไม่ใช่แบบหลัก`
            : `กำลังดูรุ่น ${older.version} จากประวัติ`}{" "}
          <Link to={`${root}/${page}`}>กลับไปแบบหลัก</Link>
        </p>
      )}
      {/* An unfinished check is followed by the notice alone, until it ends. */}
      {older && older.draft_status !== "superseded" && (
        <LayoutGateNotice
          projectId={projectId}
          specId={older.spec_id}
          runId={openRunId}
        />
      )}
      {drafts.data.map((draft) => (
        <p key={draft.spec_id}>
          ร่างรุ่น {draft.version} · {STATUS[draft.status]}{" "}
          {draft.design_run_id && draft.run_status === "completed" ? (
            <>
              <Link
                to={`${root}/canvas?run_id=${draft.design_run_id}`}
                aria-label={`เปิดผังร่างรุ่น ${draft.version}`}
              >
                เปิดผัง
              </Link>{" "}
              <Link
                to={`${root}/documents?run_id=${draft.design_run_id}`}
                aria-label={`เปิดเอกสารร่างรุ่น ${draft.version}`}
              >
                เปิดเอกสาร
              </Link>
            </>
          ) : (
            "· ยังไม่มีผลคำนวณให้เปิด"
          )}
        </p>
      ))}
    </section>
  );
}
