import { Loader2 } from "lucide-react";
import type { FC } from "react";
import { revisionText } from "./revisionLabels";

import {
  iconForFormat,
  statusTone,
  type DocumentViewModel,
} from "./documentsCatalog";

interface DocumentCardProps {
  document: DocumentViewModel;
  disabledReason?: string;
  readOnly?: boolean;
  isGenerating: boolean;
  onGenerate: () => void;
  onPreview: () => void;
}

export const DocumentCard: FC<DocumentCardProps> = ({
  document,
  disabledReason,
  readOnly,
  isGenerating,
  onGenerate,
  onPreview,
}) => {
  const Icon = iconForFormat(document.format);
  const canPreview = document.status === "live" && document.export !== null;
  const generateDisabled = isGenerating || Boolean(disabledReason);
  const exportedAt = document.export?.exported_at ?? null;

  return (
    <article
      className="artifact-card"
      data-format={document.format}
      data-status={document.status}
      data-testid="document-card"
    >
      <div className="artifact-thumb" data-format={document.format}>
        <Icon aria-hidden="true" size={28} />
        <span>{document.format}</span>
      </div>
      <div>
        <h3>{document.title}</h3>
        <p>{document.description}</p>
        <small className="document-code">{document.code}</small>
        {document.export && exportedAt ? (
          <small
            className="document-lineage"
            data-export-id={document.export.id}
          >
            สร้างเมื่อ{" "}
            <time dateTime={exportedAt}>{exportedAt.slice(0, 10)}</time> ·{" "}
            {Math.max(1, Math.round(document.export.file_size_bytes / 1024))} KB
          </small>
        ) : null}
      </div>
      <div className="artifact-footer">
        <span className={`status-badge ${statusTone(document.status)}`}>
          {isGenerating ? "generating" : document.status}
        </span>
        {/* The keys keep these two apart. One reused button would carry the focus, and
            the next key press, from Preview to Generate when the run changes. */}
        {canPreview ? (
          <button key="preview" type="button" onClick={onPreview}>
            Preview
          </button>
        ) : readOnly ? (
          <small>{revisionText.unavailable}</small>
        ) : (
          <button
            key="generate"
            type="button"
            disabled={generateDisabled}
            onClick={onGenerate}
            title={disabledReason}
          >
            {isGenerating ? <Loader2 aria-hidden="true" size={13} /> : null}
            {disabledReason ? "Run model first" : "Generate"}
          </button>
        )}
      </div>
    </article>
  );
};
