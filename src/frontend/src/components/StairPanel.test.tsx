import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import * as api from "../services/scaffoldApi";
import {
  DOCUMENTS,
  inFilter,
  STAIR_FILTER,
  type DocumentViewModel,
} from "./documentsCatalog";
import { StairPanel } from "./StairPanel";

vi.mock("./StairPageThumb", () => ({
  default: ({ page }: { page: number }) => <i data-testid={`thumb-${page}`} />,
}));

function documents(live: string[]): DocumentViewModel[] {
  return DOCUMENTS.filter((row) => inFilter(row, STAIR_FILTER)).map((row) => ({
    ...row,
    export: live.includes(row.code)
      ? ({ id: `export-${row.code}` } as api.ExportRead)
      : null,
    status: live.includes(row.code) ? "live" : "missing",
  }));
}

function show(live: string[], metadata: Record<string, unknown> = {}) {
  vi.spyOn(api, "fetchExportMetadata").mockResolvedValue({ metadata });
  const download = vi.spyOn(api, "downloadExportFile").mockResolvedValue({
    blob: new Blob(["%PDF"]),
    contentType: "application/pdf",
    filename: "A-11.pdf",
  });
  const onOpen = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <StairPanel documents={documents(live)} onOpen={onOpen} />
    </QueryClientProvider>,
  );
  return { download, onOpen };
}

afterEach(() => vi.restoreAllMocks());

describe("StairPanel", () => {
  it("opens the page of the chosen stair and says why another has none", async () => {
    const { onOpen } = show(["A-11", "C4"], {
      stairs: [
        {
          code: "ST1",
          floors: [1, 2],
          kind: "internal",
          page: 5,
          riser_count: 18,
        },
        { code: "EN1", kind: "entry", page: null, riser_count: 1 },
      ],
    });
    fireEvent.click(
      await screen.findByRole("button", { name: "เปิดแบบ ST1 หน้า 5" }),
    );
    expect(onOpen).toHaveBeenCalledWith(
      expect.objectContaining({ code: "A-11" }),
      5,
    );
    expect(await screen.findByTestId("thumb-5")).toBeInTheDocument();
    expect(screen.getByTestId("stair-ST1")).toHaveTextContent(
      "ชั้น 1 ถึง 2 · 18 ลูกตั้ง",
    );
    expect(screen.getByTestId("stair-EN1")).toHaveTextContent("ไม่มีแผ่นขยาย");
    expect(screen.getByRole("status")).toHaveTextContent("พร้อม 2 จาก 7 ไฟล์");
  });

  it("does not read a file that has not been issued", () => {
    const { download } = show([]);
    expect(screen.getByText(/ยังไม่มี A-11 ของรุ่นนี้/)).toBeInTheDocument();
    expect(api.fetchExportMetadata).not.toHaveBeenCalled();
    expect(download).not.toHaveBeenCalled();
  });

  it.each([
    [{}, /ออกก่อนมีรายการบันได/],
    [{ stairs: [] }, /ไม่มีบันไดและไม่มีขั้นทางเข้า/],
  ])(
    "tells an older file from a house without stairs",
    async (metadata, text) => {
      show(["A-11"], metadata);
      expect(await screen.findByText(text)).toBeInTheDocument();
    },
  );
});
