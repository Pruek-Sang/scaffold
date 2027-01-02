import { Archive, Box, PackageCheck, Search } from "lucide-react";
import type { FC } from "react";
import { useState } from "react";
import { useIsMutating, useQuery } from "@tanstack/react-query";
import { briefRunKey } from "../services/projectQueryKeys";

import {
  ApiError,
  fetchDesignRunIdentity,
  packageDownloadError,
} from "../services/scaffoldApi";
import { FILTERS, inFilter, STAIR_FILTER } from "./documentsCatalog";
import { DocumentCard } from "./DocumentCard";
import {
  DocumentPreviewModal,
  type PreviewState,
} from "./DocumentPreviewModal";
import { EstimateReviewPanel } from "./EstimateReviewPanel";
import { DesignChecksPanel } from "./DesignChecksPanel";
import { ProfessionalInputsPanel } from "./ProfessionalInputsPanel";
import { StairPanel } from "./StairPanel";
import { DocumentRunSummary } from "./DocumentRunSummary";
import {
  BatchStoppedError,
  NotCurrentRunError,
  useDocumentsQuery,
} from "./useDocumentsQuery";
import { revisionText as t } from "./revisionLabels";

function packageError(error: unknown): string {
  return error instanceof NotCurrentRunError
    ? error.message
    : packageDownloadError(error);
}

/** The saved rows of this run are incomplete. The server's own text names the run. */
const lostSourceRows = (error: unknown) =>
  error instanceof ApiError &&
  error.status === 400 &&
  (error.code === "RUN_SOURCE_ROWS_LOST" ||
    error.message.includes("RUN_SOURCE_ROWS_LOST"));

interface DocumentsPageProps {
  projectId: string;
  designRunId?: string | null;
}

/** The server gave no answer, as opposed to refusing this user or project. */
const noAnswer = (error: unknown) =>
  error instanceof ApiError
    ? error.status >= 500 || [408, 429].includes(error.status)
    : error instanceof TypeError;

export const DocumentsPage: FC<DocumentsPageProps> = (props) => {
  const { projectId, designRunId } = props;
  const running = useIsMutating({ mutationKey: briefRunKey(projectId) });
  const identity = useQuery({
    queryKey: ["document-run", projectId, designRunId],
    enabled: !!designRunId,
    queryFn: ({ signal }) => fetchDesignRunIdentity(designRunId!, signal),
    retry: false,
  });
  // Brief can unmount before its request finishes. Mount the current schedule
  // reader only after it settles, keeping explicit history links independent.
  if (designRunId == null && running > 0)
    return <p role="status">กำลังคำนวณแบบร่าง รอผลที่หน้านี้ได้เลย…</p>;
  if (designRunId != null) {
    if (designRunId && identity.isPending)
      return <p role="status">กำลังตรวจรุ่นแบบ…</p>;
    if (
      identity.isError ||
      !identity.data ||
      (identity.data.status !== undefined &&
        identity.data.status !== "completed") ||
      identity.data.project_id !== projectId ||
      identity.data.id !== designRunId
    )
      return (
        <p role="alert">ไม่พบรุ่นแบบที่เลือกในโครงการนี้ หรือไม่มีสิทธิ์เปิด</p>
      );
  }
  // A late preview or batch callback remains bound to its original session.
  return (
    <DocumentSession
      key={JSON.stringify([projectId, designRunId])}
      {...props}
    />
  );
};

const DocumentSession: FC<DocumentsPageProps> = ({
  projectId,
  designRunId: explicitRunId,
}) => {
  const [preview, setPreview] = useState<PreviewState | null>(null);

  const {
    activeCategoryCodes,
    activeFilter,
    designRunId,
    documents,
    draftsHeld,
    readOnly,
    exportsQuery,
    filteredDocuments,
    generateAllMutation,
    generateAllProgress,
    generateCategoryMutation,
    generateOneMutation,
    isBackgroundBatch,
    lapin3dMutation,
    packageMutation,
    scheduleQuery,
    search,
    setActiveFilter,
    setSearch,
  } = useDocumentsQuery(projectId, explicitRunId);

  // Without a run in the address, the schedule may move this page to another run.
  // Drop the open file in the same render, so it never stands under the new run.
  if (preview && preview.document.sourceContext?.design_run_id !== designRunId)
    setPreview(null);

  // Saving inputs makes a version without a run, so the schedule names no run until
  // it is calculated. The panel that saved it stays open for that. Nothing else does.
  const [savedFrom, setSavedFrom] = useState<string | null>(null);
  const ownVersion =
    savedFrom !== null &&
    scheduleQuery.data?.design_run_id === null &&
    (designRunId ?? savedFrom) === savedFrom &&
    (!scheduleQuery.isError || noAnswer(scheduleQuery.error));
  const inputsRun = ownVersion
    ? savedFrom
    : !readOnly || draftsHeld
      ? designRunId
      : null;
  const calculating = scheduleQuery.data?.run_in_progress === true;
  const inputsHeld = ownVersion
    ? scheduleQuery.isError || calculating
    : readOnly;
  // Another run or a refusal ends this for good, even when no run follows later.
  if (savedFrom !== null && inputsRun !== savedFrom) setSavedFrom(null);

  if (!projectId) {
    return (
      <section className="panel data-state">
        No project is available. Open a project before generating documents.
      </section>
    );
  }

  // An unanswered schedule does not mean the project needs another calculation.
  const noResult = calculating
    ? "กำลังคำนวณแบบร่าง รอผลที่หน้านี้ได้เลย…"
    : "ยังไม่มีผลคำนวณแบบจำลอง กรุณากลับไปหน้า Brief Mode เพื่อยืนยันข้อมูลและกด Run design model ก่อนสร้างเอกสาร";
  const missingRunReason = designRunId
    ? undefined
    : scheduleQuery.isError
      ? "โหลดข้อมูลรุ่นแบบไม่สำเร็จ กรุณาลองเปิดหน้าเอกสารอีกครั้ง"
      : scheduleQuery.isPending || !scheduleQuery.isFetchedAfterMount
        ? "กำลังตรวจสอบรุ่นแบบของโครงการ…"
        : noResult;
  const fileCount =
    designRunId && exportsQuery.isSuccess
      ? `${documents.filter((doc) => doc.status === "live").length}/${documents.length} รายการ`
      : null;
  const statusText =
    missingRunReason ??
    (fileCount
      ? `พร้อมดาวน์โหลดแล้ว ${fileCount}`
      : exportsQuery.isError
        ? "โหลดรายการเอกสารไม่สำเร็จ"
        : "กำลังโหลดรายการเอกสาร…");

  const issuedFilesHint = documents.some(
    (doc) => doc.status === "live" && doc.export !== null,
  ) ? (
    <span>ไฟล์ที่ออกไว้แล้วยังเปิดได้จากปุ่ม Preview ในรายการเอกสาร</span>
  ) : null;

  return (
    <>
      <DocumentRunSummary
        designRunId={designRunId}
        statusText={statusText}
        schedule={scheduleQuery.data ?? null}
        readOnly={readOnly}
      />
      <div className="documents-browser" data-testid="documents-browser">
        <aside className="documents-rail" aria-label="Document filters">
          <label className="docs-search">
            <Search aria-hidden="true" size={14} />
            <span className="sr-only">Search documents</span>
            <input
              type="search"
              placeholder="Search documents"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </label>
          {FILTERS.map((filter) => (
            <button
              className={
                filter === activeFilter ? "rail-filter active" : "rail-filter"
              }
              type="button"
              key={filter}
              aria-pressed={activeFilter === filter}
              onClick={() => setActiveFilter(filter)}
            >
              {filter}
              <span aria-hidden="true" className="filter-tally">
                {documents.filter((d) => inFilter(d, filter)).length}
              </span>
            </button>
          ))}
          <div className="documents-package-actions">
            <button
              type="button"
              disabled={
                readOnly || !designRunId || generateAllMutation.isPending
              }
              onClick={() => generateAllMutation.mutate()}
            >
              <PackageCheck aria-hidden="true" size={14} />
              Generate all
            </button>
            {generateAllMutation.isPending ? (
              <p
                className="documents-generation-status"
                data-testid="documents-generation-status"
                role="status"
              >
                {generateAllProgress
                  ? `กำลังสร้างเอกสาร ${generateAllProgress.done}/${generateAllProgress.total} รายการ — เปิดดูไฟล์ที่เสร็จแล้วได้ทันที`
                  : "กำลังสร้างเอกสารจากรุ่นแบบที่เลือก..."}
              </p>
            ) : null}
            {generateAllMutation.isError ? (
              <p className="documents-generation-error" role="alert">
                {generateAllMutation.error instanceof Error
                  ? generateAllMutation.error.message
                  : "Document generation did not complete. Try again or inspect the design run."}{" "}
                {generateAllMutation.error instanceof BatchStoppedError
                  ? issuedFilesHint
                  : null}
              </p>
            ) : null}
            <div className="documents-preview-pack">
              <button
                type="button"
                disabled={!designRunId || packageMutation.isPending}
                aria-describedby="preview-pack-notice"
                onClick={() => packageMutation.mutate("preview")}
              >
                <Archive aria-hidden="true" size={14} />
                {packageMutation.isPending &&
                packageMutation.variables === "preview"
                  ? "กำลังจัดชุดตัวอย่าง…"
                  : "ดาวน์โหลดแบบตัวอย่าง (ZIP)"}
              </button>
              <p id="preview-pack-notice">
                รวมเฉพาะไฟล์ที่พร้อมในรอบนี้{fileCount && ` ${fileCount}`} รวม
                PDF, Excel, CAD และ IFC เมื่อสร้างครบ
                <strong>ห้ามใช้ยื่นขออนุญาตก่อสร้างหรือใช้ก่อสร้าง</strong>
              </p>
            </div>
            {(["owner", "engineer", "contractor"] as const).map((audience) => (
              <button
                key={audience}
                type="button"
                disabled={readOnly || !designRunId || packageMutation.isPending}
                title={missingRunReason}
                onClick={() => {
                  packageMutation.mutate(audience);
                }}
              >
                <Archive aria-hidden="true" size={14} />
                {audience} zip
              </button>
            ))}
            {packageMutation.isError && (
              <p
                className="documents-generation-error"
                role="alert"
                data-testid="package-download-error"
              >
                {packageError(packageMutation.error)}
              </p>
            )}
            <button
              type="button"
              data-testid="export-lapin-3d-button"
              disabled={readOnly || !designRunId || lapin3dMutation.isPending}
              title={
                designRunId
                  ? "Download IFC4 3D model + Lapin parametric intent package"
                  : missingRunReason
              }
              onClick={() => lapin3dMutation.mutate()}
            >
              <Box aria-hidden="true" size={14} />
              Export 3D for Lapin (.zip)
            </button>
            {lapin3dMutation.isError && (
              <p
                className="documents-generation-error"
                role="alert"
                data-testid="lapin-download-error"
              >
                Lapin · {packageError(lapin3dMutation.error)}
              </p>
            )}
          </div>
        </aside>

        <section className="documents-content" aria-label="Generated documents">
          {(draftsHeld || (ownVersion && scheduleQuery.isError)) && (
            <p role="status">
              อ่านรุ่นปัจจุบันไม่ได้ชั่วคราว ค่าที่กรอกยังอยู่
              แต่แก้หรือส่งไม่ได้จนกว่าจะยืนยันรุ่นนี้ได้{" "}
              <button
                type="button"
                disabled={scheduleQuery.isFetching}
                onClick={() => void scheduleQuery.refetch()}
              >
                {t.retry}
              </button>
            </p>
          )}
          {designRunId && (
            <EstimateReviewPanel
              key={designRunId}
              runId={designRunId}
              {...{ draftsHeld, readOnly }}
            />
          )}
          {designRunId && (
            <DesignChecksPanel
              key={`checks-${designRunId}`}
              runId={designRunId}
            />
          )}
          {inputsRun && (
            <fieldset
              key={`inputs-${inputsRun}`}
              disabled={inputsHeld}
              style={{ border: 0, margin: 0, minWidth: 0, padding: 0 }}
            >
              <ProfessionalInputsPanel
                projectId={projectId}
                runId={inputsRun}
                onOwnSave={(own) =>
                  setSavedFrom((run) =>
                    own ? inputsRun : run === inputsRun ? null : run,
                  )
                }
              />
            </fieldset>
          )}
          {scheduleQuery.isError ? (
            <div className="documents-inline-error">
              Could not load project schedule. Documents need the latest project
              design run.
            </div>
          ) : null}
          {exportsQuery.isError && (
            <p role="alert">
              {t.exportError}{" "}
              <button type="button" onClick={() => void exportsQuery.refetch()}>
                {t.retry}
              </button>
            </p>
          )}
          {activeFilter === STAIR_FILTER && designRunId && (
            <StairPanel
              documents={documents.filter((d) => inFilter(d, STAIR_FILTER))}
              onOpen={(document, page) =>
                setPreview({ document, page, state: "loading" })
              }
            />
          )}
          {filteredDocuments.length === 0 && <p role="status">{t.noMatch}</p>}
          {[
            ...new Set(filteredDocuments.map((document) => document.category)),
          ].map((category) => {
            const categoryDocs = filteredDocuments.filter(
              (document) => document.category === category,
            );
            const pendingCodes = categoryDocs
              .filter((document) => document.status !== "live")
              .map((document) => document.code);
            const categoryCodes =
              pendingCodes.length > 0
                ? pendingCodes
                : categoryDocs.map((document) => document.code);
            const isCategoryRunning =
              generateCategoryMutation.isPending &&
              categoryDocs.some((doc) =>
                activeCategoryCodes.includes(doc.code),
              );
            const refusedCodes = [
              ...(lostSourceRows(generateOneMutation.error)
                ? [generateOneMutation.variables]
                : []),
              ...(lostSourceRows(generateCategoryMutation.error)
                ? (generateCategoryMutation.variables ?? [])
                : []),
            ];
            return (
              <section
                className="document-category"
                aria-label={category}
                key={category}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 12,
                    marginBottom: 8,
                  }}
                >
                  <h2>{category}</h2>
                  {designRunId && !readOnly ? (
                    <button
                      type="button"
                      className="rail-filter"
                      data-testid={`generate-category-${category}`}
                      disabled={
                        (generateAllMutation.isPending && !isBackgroundBatch) ||
                        generateCategoryMutation.isPending ||
                        generateOneMutation.isPending
                      }
                      onClick={() =>
                        generateCategoryMutation.mutate(categoryCodes)
                      }
                    >
                      {isCategoryRunning
                        ? `กำลังสร้างหมวด ${category}...`
                        : pendingCodes.length > 0
                          ? `สร้างหมวดนี้ (${pendingCodes.length})`
                          : `สร้างซ้ำทั้งหมวด (${categoryDocs.length})`}
                    </button>
                  ) : null}
                </div>
                {categoryDocs.some((doc) => refusedCodes.includes(doc.code)) ? (
                  <p className="documents-generation-error" role="alert">
                    ข้อมูลที่บันทึกไว้ของรุ่นนี้ไม่ครบ{" "}
                    <span>จึงสร้างไฟล์ใหม่ไม่ได้</span> {issuedFilesHint}
                  </p>
                ) : null}
                <div className="artifact-grid">
                  {categoryDocs.map((document) => (
                    <DocumentCard
                      key={document.code}
                      readOnly={readOnly}
                      document={document}
                      isGenerating={
                        (generateAllMutation.isPending &&
                          !isBackgroundBatch &&
                          document.status !== "live" &&
                          document.generateAll !== false) ||
                        (generateCategoryMutation.isPending &&
                          activeCategoryCodes.includes(document.code) &&
                          document.status !== "live") ||
                        (generateOneMutation.isPending &&
                          generateOneMutation.variables === document.code)
                      }
                      disabledReason={missingRunReason}
                      onGenerate={() =>
                        generateOneMutation.mutate(document.code)
                      }
                      onPreview={() =>
                        setPreview({ document, state: "loading" })
                      }
                    />
                  ))}
                </div>
              </section>
            );
          })}
        </section>

        {preview ? (
          <DocumentPreviewModal
            documents={documents}
            preview={preview}
            onClose={() => setPreview(null)}
            onPreviewChange={setPreview}
          />
        ) : null}
      </div>
    </>
  );
};

export default DocumentsPage;
