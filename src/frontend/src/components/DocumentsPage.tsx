import { Archive, Box, PackageCheck, Search } from "lucide-react";
import type { FC } from "react";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";

import {
  fetchDesignRunIdentity,
  packageDownloadError,
} from "../services/scaffoldApi";
import { FILTERS } from "./documentsCatalog";
import { DocumentCard } from "./DocumentCard";
import {
  DocumentPreviewModal,
  type PreviewState,
} from "./DocumentPreviewModal";
import { EstimateReviewPanel } from "./EstimateReviewPanel";
import { DesignChecksPanel } from "./DesignChecksPanel";
import { ProfessionalInputsPanel } from "./ProfessionalInputsPanel";
import { DocumentRunSummary } from "./DocumentRunSummary";
import { useDocumentsQuery } from "./useDocumentsQuery";

interface DocumentsPageProps {
  projectId: string;
  designRunId?: string | null;
}

export const DocumentsPage: FC<DocumentsPageProps> = (props) => {
  const { projectId, designRunId } = props;
  const identity = useQuery({
    queryKey: ["document-run", projectId, designRunId],
    enabled: !!designRunId,
    queryFn: ({ signal }) => fetchDesignRunIdentity(designRunId!, signal),
    retry: false,
  });
  if (designRunId != null) {
    if (designRunId && identity.isPending)
      return <p role="status">กำลังตรวจรุ่นแบบ…</p>;
    if (
      identity.isError ||
      !identity.data ||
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
    filteredDocuments,
    generateAllMutation,
    generateAllProgress,
    generateCategoryMutation,
    generateOneMutation,
    lapin3dMutation,
    packageMutation,
    scheduleQuery,
    search,
    setActiveFilter,
    setSearch,
  } = useDocumentsQuery(projectId, explicitRunId);

  if (!projectId) {
    return (
      <section className="panel data-state">
        No project is available. Open a project before generating documents.
      </section>
    );
  }

  return (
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
            onClick={() => setActiveFilter(filter)}
          >
            {filter}
          </button>
        ))}
        <div className="documents-package-actions">
          <button
            type="button"
            disabled={!designRunId || generateAllMutation.isPending}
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
                : "Document generation did not complete. Try again or inspect the design run."}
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
              รวมเฉพาะไฟล์ที่พร้อมในรอบนี้{" "}
              {documents.filter((doc) => doc.status === "live").length}/
              {documents.length} รายการ รวม PDF, Excel, CAD, IFC และ AutoLISP
              เมื่อสร้างครบ
              <strong>ห้ามใช้ยื่นขออนุญาตก่อสร้างหรือใช้ก่อสร้าง</strong>
            </p>
          </div>
          {(["owner", "engineer", "contractor"] as const).map((audience) => (
            <button
              key={audience}
              type="button"
              disabled={!designRunId || packageMutation.isPending}
              title={
                designRunId
                  ? undefined
                  : "Run the design model before package download"
              }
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
              {packageDownloadError(packageMutation.error)}
            </p>
          )}
          <button
            type="button"
            data-testid="export-lapin-3d-button"
            disabled={!designRunId || lapin3dMutation.isPending}
            title={
              designRunId
                ? "Download IFC4 3D model + Lapin parametric intent package"
                : "Run the design model before 3D Lapin export"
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
              Lapin · {packageDownloadError(lapin3dMutation.error)}
            </p>
          )}
        </div>
      </aside>

      <section className="documents-content" aria-label="Generated documents">
        <DocumentRunSummary
          designRunId={designRunId}
          documents={documents}
          schedule={scheduleQuery.data ?? null}
        />
        {designRunId && (
          <EstimateReviewPanel key={designRunId} runId={designRunId} />
        )}
        {designRunId && (
          <DesignChecksPanel
            key={`checks-${designRunId}`}
            runId={designRunId}
          />
        )}
        {designRunId && (
          <ProfessionalInputsPanel
            key={`inputs-${designRunId}`}
            projectId={projectId}
            runId={designRunId}
          />
        )}
        {scheduleQuery.isError ? (
          <div className="documents-inline-error">
            Could not load project schedule. Documents need the latest project
            design run.
          </div>
        ) : null}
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
            categoryDocs.some((doc) => activeCategoryCodes.includes(doc.code));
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
                {designRunId ? (
                  <button
                    type="button"
                    className="rail-filter"
                    data-testid={`generate-category-${category}`}
                    disabled={
                      generateAllMutation.isPending ||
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
              <div className="artifact-grid">
                {categoryDocs.map((document) => (
                  <DocumentCard
                    key={document.code}
                    document={document}
                    isGenerating={
                      (generateAllMutation.isPending &&
                        document.status !== "live" &&
                        document.generateAll !== false) ||
                      (generateCategoryMutation.isPending &&
                        activeCategoryCodes.includes(document.code) &&
                        document.status !== "live") ||
                      (generateOneMutation.isPending &&
                        generateOneMutation.variables === document.code)
                    }
                    disabledReason={
                      designRunId
                        ? undefined
                        : "Run the design model before generating documents"
                    }
                    onGenerate={() => generateOneMutation.mutate(document.code)}
                    onPreview={() => setPreview({ document, state: "loading" })}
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
  );
};

export default DocumentsPage;
