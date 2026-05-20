import { FileText, FileType, Table2, type LucideIcon } from "lucide-react";

import type {
  ExportRead,
  ProjectScheduleResponse,
} from "../services/scaffoldApi";

export type DocumentStatus = "live" | "missing" | "preliminary" | "generating";

export interface DocumentDefinition {
  audience: "owner" | "engineer" | "contractor";
  category: string;
  code: string;
  description: string;
  format: "PDF" | "XLSX" | "DXF" | "LSP";
  title: string;
}

export interface DocumentViewModel extends DocumentDefinition {
  export: ExportRead | null;
  status: DocumentStatus;
}

export const DOCUMENTS: DocumentDefinition[] = [
  {
    audience: "owner",
    category: "Owner Pack",
    code: "OWNER-SUMMARY",
    description:
      "Owner-facing concept summary generated from the latest brief/spec.",
    format: "PDF",
    title: "Owner Summary",
  },
  {
    audience: "engineer",
    category: "CAD Set",
    code: "FLR-PLAN-PDF",
    description: "Floor plan PDF from model rooms and current design run.",
    format: "PDF",
    title: "Floor Plan PDF",
  },
  {
    audience: "contractor",
    category: "CAD Set",
    code: "FLR-PLAN-DXF",
    description: "CAD exchange plan with BIM object layers.",
    format: "DXF",
    title: "Floor Plan DXF",
  },
  {
    audience: "engineer",
    category: "Electrical",
    code: "SLD",
    description: "Single line diagram and breaker notes.",
    format: "PDF",
    title: "Electrical SLD",
  },
  {
    audience: "engineer",
    category: "Electrical",
    code: "LOAD-SCHEDULE",
    description: "Panel loads, demand factor, and phase balance.",
    format: "XLSX",
    title: "Load Schedule",
  },
  {
    audience: "contractor",
    category: "Sanitary",
    code: "PIPE-LAYOUT",
    description:
      "Fixture points, pipe runs, wet-area routing, and shaft assumptions.",
    format: "DXF",
    title: "Sanitary Pipe Layout",
  },
  {
    audience: "engineer",
    category: "Sanitary",
    code: "FIXTURE-SCHEDULE",
    description: "Fixture schedule aligned with bathrooms from the brief.",
    format: "XLSX",
    title: "Fixture Schedule",
  },
  {
    audience: "engineer",
    category: "Civil",
    code: "STR-CALC",
    description: "Structural calculation appendix and assumptions.",
    format: "PDF",
    title: "Structural Calculation",
  },
  {
    audience: "contractor",
    category: "Automation",
    code: "AUTOLISP",
    description: "AutoLISP helper script for CAD labeling and drawing setup.",
    format: "LSP",
    title: "AutoLISP Script",
  },
  {
    audience: "engineer",
    category: "BOQ",
    code: "BOQ-ARCH",
    description: "Architecture quantity takeoff generated from model objects.",
    format: "XLSX",
    title: "Architecture BOQ",
  },
];

export const FILTERS = [
  "All",
  "Owner Pack",
  "CAD Set",
  "Electrical",
  "Sanitary",
  "Civil",
  "BOQ",
  "Automation",
];

export function iconForFormat(
  format: DocumentDefinition["format"],
): LucideIcon {
  if (format === "XLSX") {
    return Table2;
  }
  if (format === "DXF" || format === "LSP") {
    return FileType;
  }
  return FileText;
}

export function statusTone(status: DocumentStatus): string {
  if (status === "live") {
    return "tone-pass";
  }
  if (status === "generating") {
    return "tone-info";
  }
  if (status === "preliminary") {
    return "tone-warn";
  }
  return "tone-block";
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.rel = "noopener";
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function buildDocuments(
  exports: ExportRead[],
  schedule: ProjectScheduleResponse | undefined,
): DocumentViewModel[] {
  const exportMap = new Map(exports.map((item) => [item.document_code, item]));
  const readyCodes = new Set(
    schedule?.rows.flatMap((row) => row.export_codes) ?? [],
  );

  return DOCUMENTS.map((definition) => {
    const exportRow = exportMap.get(definition.code) ?? null;
    const hasScheduleReady = readyCodes.has(definition.code);
    return {
      ...definition,
      export: exportRow,
      status: exportRow ? "live" : hasScheduleReady ? "preliminary" : "missing",
    };
  });
}
