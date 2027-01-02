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
  format: "PDF" | "XLSX" | "DXF" | "LSP" | "IFC";
  generateAll?: false;
  title: string;
}

export interface DocumentViewModel extends DocumentDefinition {
  export: ExportRead | null;
  sourceContext?: Pick<ProjectScheduleResponse, "project_id" | "design_run_id">;
  status: DocumentStatus;
}

export const MIN_DOWNLOADABLE_EXPORT_BYTES = 100;
const DOWNLOAD_OBJECT_URL_REVOKE_DELAY_MS = 60_000;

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
    category: "Owner Pack",
    code: "X2",
    description:
      "Cross-discipline engineering validation checks and open findings report.",
    format: "PDF",
    title: "Validation Report PDF",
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
    audience: "engineer",
    category: "CAD Set",
    code: "A6",
    description: "Building sections from the current design run.",
    format: "PDF",
    title: "Building Sections PDF",
  },
  {
    audience: "engineer",
    category: "CAD Set",
    code: "A7",
    description:
      "Roof plan, overhang geometry, drainage layout, and preliminary roof framing.",
    format: "PDF",
    title: "Roof Plan PDF",
  },
  {
    audience: "engineer",
    category: "CAD Set",
    code: "A2",
    description: "Four-side exterior building elevations from the design run.",
    format: "PDF",
    title: "Building Elevations PDF",
  },
  {
    audience: "contractor",
    category: "CAD Set",
    code: "A3",
    description:
      "Door types, dimensions, locations, and count schedule workbook.",
    format: "XLSX",
    title: "Door Schedule",
  },
  {
    audience: "contractor",
    category: "CAD Set",
    code: "A4",
    description:
      "Window types, dimensions, sill heights, and count schedule workbook.",
    format: "XLSX",
    title: "Window Schedule",
  },
  {
    audience: "engineer",
    category: "CAD Set",
    code: "X3",
    description:
      "Site boundary, source footprint regions, frontage, and setbacks.",
    format: "PDF",
    title: "Site Plan PDF",
  },
  {
    audience: "contractor",
    category: "CAD Set",
    code: "FLR-PLAN-DXF",
    description:
      "A/E/P discipline DXFs and source-backed structural preliminary sheets. Install fonts/Sarabun-Regular.ttf from the ZIP before opening them in CAD, or labels may overlap.",
    format: "DXF",
    title: "Engineer CAD Package",
  },
  {
    audience: "owner",
    category: "CAD Set",
    code: "A-00",
    description: "Project cover, drawing index, and architectural symbols.",
    format: "PDF",
    title: "Cover & Drawing Index",
  },
  {
    audience: "contractor",
    category: "CAD Set",
    code: "A-11",
    description:
      "Door, window, stair and wall finish details with their place in the house.",
    format: "PDF",
    title: "Doors, Windows & Stairs",
  },
  {
    audience: "owner",
    category: "CAD Set",
    code: "A-12",
    description: "Cutaway floor views and stair layout for the current run.",
    format: "PDF",
    title: "Cutaway Plans & Stair Diagram",
  },
  {
    audience: "engineer",
    category: "CAD Set",
    code: "A-24",
    description: "Standard details for masonry stiffeners and lintels.",
    format: "PDF",
    title: "Stiffener Column & Lintel Details",
  },
  {
    audience: "owner",
    category: "CAD Set",
    code: "ASSUMPTION-REGISTER",
    description:
      "Assumed values, price sources and what the project can replace.",
    format: "PDF",
    title: "Assumptions & Price Sources",
  },
  {
    audience: "owner",
    category: "CAD Set",
    code: "BIM-MODEL",
    description: "Download the building model to open in an IFC viewer.",
    format: "IFC",
    title: "BIM Model (IFC4)",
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
    code: "E3",
    description: "Reflected ceiling plan and lighting fixture layout PDF.",
    format: "PDF",
    title: "Lighting & RCP Plan PDF",
  },
  {
    audience: "engineer",
    category: "Electrical",
    code: "E4",
    description: "Power outlet and receptacle circuit layout plan PDF.",
    format: "PDF",
    title: "Power & Receptacle Plan PDF",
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
    format: "PDF",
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
    code: "REBAR-SCHEDULE",
    description:
      "Rebar sizes, quantities, lengths, and structural takeoff tags.",
    format: "XLSX",
    title: "Rebar Schedule",
  },
  {
    audience: "engineer",
    category: "Civil",
    code: "STR-CALC",
    description:
      "Structural calculation appendix, roof basis, and assumptions.",
    format: "PDF",
    title: "Structural Calculation",
  },
  {
    audience: "engineer",
    category: "Civil",
    code: "C4",
    description:
      "Footing layout, column grid positions, and preliminary sizing notes.",
    format: "PDF",
    title: "Foundation Plan PDF",
  },
  {
    audience: "engineer",
    category: "Civil",
    code: "C3",
    description:
      "Gravity and wind structural load combinations table (EIT / DPT / EN 1991-1-4).",
    format: "PDF",
    title: "Load Combinations PDF",
  },
  {
    audience: "engineer",
    category: "Sanitary",
    code: "PUMP-CALC",
    description:
      "Pump head, demand assumptions, and sanitary equipment sizing.",
    format: "PDF",
    title: "Pump Calculation",
  },
  {
    audience: "engineer",
    category: "BOQ",
    code: "BOQ-ARCH",
    description: "Architecture quantity takeoff generated from model objects.",
    format: "XLSX",
    title: "Architecture BOQ",
  },
  {
    audience: "engineer",
    category: "BOQ",
    code: "BOQ-ELEC",
    description: "Electrical quantity takeoff generated from circuit objects.",
    format: "XLSX",
    title: "Electrical BOQ",
  },
  {
    audience: "engineer",
    category: "BOQ",
    code: "BOQ-SAN",
    description:
      "Sanitary quantity takeoff generated from fixture and pipe objects.",
    format: "XLSX",
    title: "Sanitary BOQ",
  },
  {
    audience: "engineer",
    category: "BOQ",
    code: "BOQ-CONC",
    description:
      "Concrete and structural quantity takeoff generated from model objects.",
    format: "XLSX",
    title: "Concrete BOQ",
  },
  {
    audience: "contractor",
    category: "BOQ",
    code: "BOQ-DW",
    description:
      "Door and window quantity takeoff generated from opening objects.",
    format: "XLSX",
    title: "Door/Window BOQ",
  },
];

export const GENERATE_ALL_CODES = DOCUMENTS.filter(
  (doc) => doc.generateAll !== false,
).map((doc) => doc.code);

export const STAIR_FILTER = "บันได";

/** The files that draw, reinforce, price or explain a stair. */
const STAIR_CODES = new Set([
  "A-11",
  "A6",
  "A-12",
  "C4",
  "REBAR-SCHEDULE",
  "BOQ-CONC",
  "ASSUMPTION-REGISTER",
]);

export function inFilter(document: DocumentDefinition, filter: string) {
  if (filter === STAIR_FILTER) return STAIR_CODES.has(document.code);
  return filter === "All" || document.category === filter;
}

export const FILTERS = [
  "All",
  "Owner Pack",
  "CAD Set",
  "Electrical",
  "Sanitary",
  "Civil",
  "BOQ",
  STAIR_FILTER,
];

export function iconForFormat(
  format: DocumentDefinition["format"],
): LucideIcon {
  if (format === "XLSX") {
    return Table2;
  }
  if (format === "DXF" || format === "LSP" || format === "IFC") {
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
  try {
    anchor.click();
  } finally {
    anchor.remove();
    // A browser may resolve the blob after the click handler returns.
    window.setTimeout(
      () => URL.revokeObjectURL(url),
      DOWNLOAD_OBJECT_URL_REVOKE_DELAY_MS,
    );
  }
}

export function hasDownloadableExport(exportRow: ExportRead | null): boolean {
  return (
    exportRow !== null &&
    Number.isFinite(exportRow.file_size_bytes) &&
    exportRow.file_size_bytes > MIN_DOWNLOADABLE_EXPORT_BYTES
  );
}

export function buildDocuments(
  exports: ExportRead[],
  schedule: ProjectScheduleResponse | undefined,
): DocumentViewModel[] {
  const exportMap = new Map(
    exports
      .filter((item) => hasDownloadableExport(item))
      .map((item) => [item.document_code, item]),
  );
  const readyCodes = new Set(
    schedule?.rows.flatMap((row) => row.export_codes) ?? [],
  );

  return DOCUMENTS.map((definition) => {
    const exportRow = exportMap.get(definition.code) ?? null;
    const hasScheduleReady = readyCodes.has(definition.code);
    return {
      ...definition,
      export: exportRow,
      sourceContext: schedule
        ? {
            project_id: schedule.project_id,
            design_run_id: schedule.design_run_id,
          }
        : undefined,
      status: exportRow ? "live" : hasScheduleReady ? "preliminary" : "missing",
    };
  });
}
