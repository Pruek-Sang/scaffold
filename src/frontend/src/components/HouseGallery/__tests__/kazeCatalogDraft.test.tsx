import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { readFileSync } from "node:fs";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../services/scaffoldApi";
import { useAuthStore } from "../../../stores/authStore";
import BriefChat from "../../BriefMode/BriefChat";
import { HousePreview } from "../HousePreview";
import {
  orderedViews,
  parseCatalog,
  roof,
  type HouseCatalog,
} from "../catalog";
import {
  houseDraftKey,
  resolveHouseDraft,
  selectedReference,
  storeHouse,
} from "../draft";

function loadManifest(path: string): unknown {
  return JSON.parse(readFileSync(path, "utf8"));
}

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>{children}</MemoryRouter>
    </QueryClientProvider>
  );
}

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("KAZE-01 K1 multi-view catalog, draft and Brief intake", () => {
  it("parses both v1 (12) and v2 (13 with 9-view SC-2F-KAZE) manifests and rejects tampered data", () => {
    const v1 = parseCatalog(loadManifest("public/archetypes/v1/manifest.json"));
    expect(v1.catalog_version).toBe("1.0.1");
    expect(v1.archetypes).toHaveLength(12);

    const v2Raw = loadManifest(
      "public/archetypes/v2/manifest.json",
    ) as HouseCatalog;
    const v2 = parseCatalog(v2Raw);
    expect(v2.catalog_version).toBe("2.0.0");
    expect(v2.archetypes).toHaveLength(13);

    const kaze = v2.archetypes.find((h) => h.archetype_id === "SC-2F-KAZE");
    expect(kaze).toBeDefined();
    expect(kaze!.version).toBe("2.0.0");
    expect(kaze!.default_view_id).toBe("07");
    expect(roof(kaze!)).toBe("พับเฉียงและดาดฟ้า");
    expect(orderedViews(kaze!).map((v) => v.view_id)).toEqual([
      "01",
      "02",
      "03",
      "06",
      "05",
      "04",
      "07",
      "08",
      "09",
    ]);

    // Negative manifest guards
    expect(() =>
      parseCatalog({ ...v2Raw, catalog_version: "0.0.1" }),
    ).toThrow();
    expect(() =>
      parseCatalog({ ...v2Raw, expected_archetype_count: 12 }),
    ).toThrow();
    const badViewSha = structuredClone(v2Raw);
    const badKaze = badViewSha.archetypes.find(
      (h) => h.archetype_id === "SC-2F-KAZE",
    )!;
    badKaze.views![0]!.image_sha256 = "invalid";
    expect(() => parseCatalog(badViewSha)).toThrow();

    const badGrid = structuredClone(v2Raw);
    const gridKaze = badGrid.archetypes.find(
      (h) => h.archetype_id === "SC-2F-KAZE",
    )!;
    gridKaze.view_grid_order = [
      [1, 2, 3],
      [6, 5, 4],
      [7, 8, 8],
    ];
    expect(() => parseCatalog(badGrid)).toThrow();
  });

  it("scopes view 01..09 selections to one house, rejects invalid drafts and isolates projects", () => {
    const v2 = parseCatalog(loadManifest("public/archetypes/v2/manifest.json"));
    const kaze = v2.archetypes.find((h) => h.archetype_id === "SC-2F-KAZE")!;
    const muji = v2.archetypes.find((h) => h.archetype_id === "SC-1F-MUJI")!;
    const keyA = houseDraftKey("user-a", "proj-a");

    for (let i = 1; i <= 9; i++) {
      const vid = String(i).padStart(2, "0");
      const raw = storeHouse(keyA, kaze, vid)!;
      expect(selectedReference("user-a", "proj-a")).toEqual({
        archetype_id: "SC-2F-KAZE",
        catalog_version: "2.0.0",
        selected_view_id: vid,
      });
      const resolved = resolveHouseDraft(raw, v2);
      expect(resolved?.house.archetype_id).toBe("SC-2F-KAZE");
      expect(resolved?.view?.view_id).toBe(vid);
    }

    // Cross-project and cross-account isolation
    expect(selectedReference("user-a", "proj-b")).toBeNull();
    expect(selectedReference("user-b", "proj-a")).toBeNull();

    // Switching to v1 house omits selected_view_id; clearing removes key
    storeHouse(keyA, muji);
    expect(selectedReference("user-a", "proj-a")).toEqual({
      archetype_id: "SC-1F-MUJI",
      catalog_version: "1.0.1",
    });
    expect(() => storeHouse(keyA, muji, "09")).toThrow();
    expect(() => storeHouse(keyA, kaze, "99")).toThrow();
    storeHouse(keyA, null);
    expect(selectedReference("user-a", "proj-a")).toBeNull();

    // Tampered draft with raw image data or invalid view rejected
    sessionStorage.setItem(
      keyA,
      JSON.stringify({
        archetype_id: "SC-2F-KAZE",
        catalog_version: "2.0.0",
        visual_reference_status: "CONCEPT_REFERENCE_ONLY",
        selected_view_id: "09",
        image_base64: "AAAA",
      }),
    );
    expect(() => selectedReference("user-a", "proj-a")).toThrow();
    expect(
      resolveHouseDraft(sessionStorage.getItem(keyA)!, v2),
    ).toBeUndefined();
  });

  it("renders all 9 KAZE views in 123/654/789 order and lets the user choose view 09 for Brief", () => {
    const originalShow = Object.getOwnPropertyDescriptor(
      HTMLDialogElement.prototype,
      "showModal",
    );
    const originalClose = Object.getOwnPropertyDescriptor(
      HTMLDialogElement.prototype,
      "close",
    );
    Object.defineProperty(HTMLDialogElement.prototype, "showModal", {
      configurable: true,
      value: function (this: HTMLDialogElement) {
        this.open = true;
      },
    });
    Object.defineProperty(HTMLDialogElement.prototype, "close", {
      configurable: true,
      value: function (this: HTMLDialogElement) {
        this.open = false;
      },
    });
    try {
      const v2 = parseCatalog(
        loadManifest("public/archetypes/v2/manifest.json"),
      );
      const kazeIndex = v2.archetypes.findIndex(
        (h) => h.archetype_id === "SC-2F-KAZE",
      );
      const onChoose = vi.fn();
      render(
        <HousePreview
          houses={v2.archetypes}
          initial={kazeIndex}
          owner="owner-k1"
          onChoose={onChoose}
          onClose={vi.fn()}
        />,
      );
      const grid = screen.getByRole("group", {
        name: "มุมภาพทั้งหมดของแบบบ้าน",
      });
      const buttons = within(grid).getAllByRole("button");
      expect(buttons.map((b) => b.getAttribute("data-view-id"))).toEqual([
        "01",
        "02",
        "03",
        "06",
        "05",
        "04",
        "07",
        "08",
        "09",
      ]);
      const view09 = buttons.find(
        (b) => b.getAttribute("data-view-id") === "09",
      )!;
      fireEvent.click(view09);
      expect(view09).toHaveAttribute("aria-pressed", "true");
      expect(screen.getByRole("dialog")).toHaveTextContent(/มุม 09/);
      fireEvent.click(
        screen.getByRole("button", { name: /เลือกภาพนี้สำหรับ Brief/ }),
      );
      expect(onChoose).toHaveBeenCalledOnce();
      expect(onChoose.mock.calls[0]?.[0]?.archetype_id).toBe("SC-2F-KAZE");
      expect(onChoose.mock.calls[0]?.[1]).toBe("09");
    } finally {
      cleanup();
      if (originalShow)
        Object.defineProperty(
          HTMLDialogElement.prototype,
          "showModal",
          originalShow,
        );
      else Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal");
      if (originalClose)
        Object.defineProperty(
          HTMLDialogElement.prototype,
          "close",
          originalClose,
        );
      else Reflect.deleteProperty(HTMLDialogElement.prototype, "close");
    }
  });

  it("forwards SC-2F-KAZE view 09 through Brief preview and turns and keeps non-image Brief intact", async () => {
    const saved = useAuthStore.getState();
    const owner = "kaze-owner";
    const project = "kaze-proj-1";
    const key = houseDraftKey(owner, project);
    const v2 = parseCatalog(loadManifest("public/archetypes/v2/manifest.json"));
    const kaze = v2.archetypes.find((h) => h.archetype_id === "SC-2F-KAZE")!;
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      Response.json(v2),
    );
    const previewSpy = vi.spyOn(api, "previewBrief").mockResolvedValue({
      rows: [],
      conflicts: [],
      unresolved: [],
      area: null,
      review: {
        required: 0,
        confirmed: [],
        draft: [],
        missing: [],
        effects: [],
        questions: [],
        preliminary: false,
      },
    });
    const turnSpy = vi.spyOn(api, "submitBriefTurn").mockResolvedValue({
      assistant_message_id: "am-k1",
      citations: [],
      confidence: {},
      conversation_id: "conv-k1",
      follow_up_questions: [],
      mapping: { program: { floor_count: 2 } },
      mapping_run_id: "mr-k1",
      mode: "brief",
      project_id: project,
      response_text: "บันทึกข้อมูลแล้วค่ะ",
      spec_generated: true,
      layout_pending: true,
      spec_id: "draft-only",
      source_status: {},
      unresolved: [],
      user_message_id: "um-k1",
    });
    try {
      useAuthStore.getState().setUser({ id: owner } as api.CurrentUser);
      storeHouse(key, kaze, "09");
      render(<BriefChat projectId={project} />, { wrapper: createWrapper() });

      const draft = screen.getByRole("group", { name: "ภาพแนวคิดในร่าง" });
      await within(draft).findByText(/SC-2F-KAZE · v2\.0\.0 · มุม 09/);

      fireEvent.change(screen.getByTestId("brief-input"), {
        target: { value: "เลือกบ้านตามภาพนี้ ที่ดิน 24 x 18 เมตร" },
      });
      fireEvent.click(screen.getByTestId("brief-send-button"));

      await waitFor(() => expect(turnSpy).toHaveBeenCalledOnce());
      expect(previewSpy).toHaveBeenCalledWith(project, {
        reference: {
          archetype_id: "SC-2F-KAZE",
          catalog_version: "2.0.0",
          selected_view_id: "09",
        },
        content: "",
        conversation_id: null,
        fields: {},
        resolved: [],
      });
      expect(turnSpy).toHaveBeenCalledWith(project, {
        preliminary: true,
        conversation_id: null,
        reference: {
          archetype_id: "SC-2F-KAZE",
          catalog_version: "2.0.0",
          selected_view_id: "09",
        },
        input: {
          type: "text",
          content: "เลือกบ้านตามภาพนี้ ที่ดิน 24 x 18 เมตร",
        },
      });

      await screen.findByText("บันทึกข้อมูลแล้วค่ะ");
      const runButton = screen.getByTestId("brief-run-design-model-button");
      const reviewButton = screen.getByTestId("brief-engineer-review-button");
      expect(runButton).toBeDisabled();
      expect(reviewButton).toBeDisabled();
      expect(screen.queryByText(/Next step: click Run/)).toBeNull();

      // Switch view inside BriefDraft keeps SC-2F-KAZE and updates selected_view_id
      fireEvent.change(within(draft).getByLabelText("เปลี่ยนมุมภาพอ้างอิง"), {
        target: { value: "06" },
      });
      await within(draft).findByText(/SC-2F-KAZE · v2\.0\.0 · มุม 06/);
      expect(selectedReference(owner, project)).toEqual({
        archetype_id: "SC-2F-KAZE",
        catalog_version: "2.0.0",
        selected_view_id: "06",
      });
    } finally {
      cleanup();
      sessionStorage.removeItem(key);
      useAuthStore.setState(saved);
    }
  });
});
