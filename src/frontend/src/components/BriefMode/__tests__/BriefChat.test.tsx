import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { readFileSync } from "node:fs";
import { useAuthStore } from "../../../stores/authStore";
import { houseDraftKey, storeHouse } from "../../HouseGallery/draft";
import { parseCatalog } from "../../HouseGallery/catalog";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import * as api from "../../../services/scaffoldApi";
import BriefChat from "../BriefChat";
import { engineerReviewText, formatValue } from "../briefMappingAdapter";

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

function CurrentPath() {
  return <output data-testid="path">{useLocation().pathname}</output>;
}

const mockProjectsPage: api.ApiPage<api.ProjectRead> = {
  items: [
    {
      code: "P001",
      created_at: "2026-01-01T00:00:00Z",
      id: "proj-001",
      name: "House Test",
      owner_id: "owner-1",
      status: "active",
      updated_at: "2026-01-01T00:00:00Z",
    },
  ],
  limit: 20,
  offset: 0,
  total: 1,
};

const nestedBriefResponse: api.BriefTurnResponse = {
  assistant_message_id: "am-1",
  citations: [
    {
      chunk_id: "chunk-1",
      chunk_key: "brief_native_001",
      discipline: "architecture",
      metadata: {},
      score: 0.91,
      source_key: "bim-native-series",
      source_path: "src/docs/BIM native Series/SCAFFOLD_AI_SERVICE_SPEC.md",
      source_type: "doc",
      title: "AI service spec",
    },
  ],
  confidence: {
    "program.bathroom_count": 0.87,
    "program.bedroom_count": 0.91,
    "program.floor_count": 0.93,
    "site.front_orientation": 0.86,
    "site.land_area_sqw": 0.9,
  },
  conversation_id: "conv-001",
  follow_up_questions: ["ขนาดหน้ากว้างและลึกของที่ดินเท่าไร"],
  mapping: {
    budget_million_thb: 2.5,
    program: {
      bathroom_count: 2,
      bedroom_count: 3,
      floor_count: 2,
      occupant_count: 4,
      parking_count: 1,
    },
    site: {
      front_orientation: "north",
      land_area_sqw: 50,
    },
  },
  mapping_run_id: "mr-1",
  mode: "brief",
  project_id: "proj-001",
  response_text: "อ่าน brief แล้วสร้างค่า BIM เบื้องต้นให้ค่ะ",
  spec_generated: true,
  spec_id: "spec-001",
  source_status: { "program.floor_count": "verified" },
  unresolved: ["plot_width", "plot_depth", "north_direction"],
  user_message_id: "um-1",
};

describe("BriefChat", () => {
  it("isolates the reference by account and project, keeps Brief text and rejects stale drafts", async () => {
    const saved = useAuthStore.getState();
    const owner = "gallery-owner";
    const project = "gallery-project";
    const key = houseDraftKey(owner, project);
    const catalog = parseCatalog(
      JSON.parse(readFileSync("public/archetypes/v2/manifest.json", "utf8")),
    );
    const send = vi.spyOn(api, "submitBriefTurn");
    const run = vi.spyOn(api, "createDesignRun");
    const request = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async () => Response.json(catalog));
    const wrapper = createWrapper();
    const name = "ภาพแนวคิดในร่าง";
    try {
      storeHouse(key, catalog.archetypes[0]!);
      useAuthStore.getState().setUser({ id: "other" } as api.CurrentUser);
      const other = render(<BriefChat projectId={project} />, { wrapper });
      expect(screen.queryByRole("group", { name })).toBeNull();
      other.unmount();
      useAuthStore.getState().setUser({ id: owner } as api.CurrentUser);
      const same = render(<BriefChat projectId="unrelated" />, { wrapper });
      expect(screen.queryByRole("group", { name })).toBeNull();
      expect(request).not.toHaveBeenCalled();
      same.rerender(<BriefChat projectId={project} />);
      const group = screen.getByRole("group", { name });
      await within(group).findByText(/SC-1F-MUJI/);
      const input = screen.getByTestId("brief-input");
      fireEvent.change(input, { target: { value: "บ้านในสวน" } });
      const select = within(group).getByRole("combobox");
      for (const house of catalog.archetypes) {
        fireEvent.change(select, { target: { value: house.archetype_id } });
        expect(group).toHaveTextContent(house.archetype_id);
        expect(input).toHaveValue("บ้านในสวน");
      }
      fireEvent.error(within(group).getByRole("img"));
      expect(within(group).getByRole("alert")).toHaveTextContent(
        "ภาพไม่พร้อมใช้งาน",
      );
      fireEvent.click(within(group).getByText("ล้างภาพ"));
      expect(input).toHaveValue("บ้านในสวน");
      expect(sessionStorage.getItem(key)).toBeNull();
      same.unmount();
      for (const raw of [
        "{",
        "{}",
        '{"archetype_id":"SC-1F-MUJI","catalog_version":"0","visual_reference_status":"CONCEPT_REFERENCE_ONLY"}',
        '{"archetype_id":"SC-2F-COMPACT","catalog_version":"1.0.1","visual_reference_status":"CONCEPT_REFERENCE_ONLY"}',
        '{"archetype_id":"SC-2F-KAZE","catalog_version":"1.0.1","visual_reference_status":"CONCEPT_REFERENCE_ONLY","selected_view_id":"09"}',
        '{"archetype_id":"SC-2F-KAZE","catalog_version":"2.0.0","visual_reference_status":"CONCEPT_REFERENCE_ONLY","selected_view_id":"99"}',
      ]) {
        sessionStorage.setItem(key, raw);
        const view = render(<BriefChat projectId={project} />, { wrapper });
        expect(
          await screen.findByText("ไม่พบภาพหรือรุ่นคลังไม่ตรงกับร่าง"),
        ).toBeVisible();
        view.unmount();
      }
      expect(
        request.mock.calls.every(
          ([url]) => url === "/archetypes/v2/manifest.json",
        ),
      ).toBe(true);
      expect(send).not.toHaveBeenCalled();
      expect(run).not.toHaveBeenCalled();
    } finally {
      cleanup();
      sessionStorage.removeItem(key);
      useAuthStore.setState(saved);
    }
  });

  it("selects a declared site region in the same brief and restores the selection", async () => {
    const question = "เมื่อมองจากถนนเข้าหาบ้าน ต้องเว้นทางรถเข้าฝั่งไหนคะ";
    const left = "เว้นทางรถเข้าฝั่งซ้าย";
    const right = "เว้นทางรถเข้าฝั่งขวา";
    const projectId = "real-site-region-test";
    const mapping = {
      ...nestedBriefResponse.mapping,
      site: {
        front_orientation: "north",
        plot_width_m: 12,
        plot_depth_m: 16,
        land_area_sqw: 48,
        lot_dimension_status: "user_provided",
        vehicle_access_requested: true,
      },
    };
    const first: api.BriefTurnResponse = {
      ...nestedBriefResponse,
      project_id: projectId,
      mapping,
      spec_generated: false,
      spec_id: null,
      unresolved: ["vehicle_access_side"],
      follow_up_questions: [question],
      follow_up_choices: { [question]: [left, right] },
      source_status: {
        "site.plot_width_m": "verified",
        "site.plot_depth_m": "verified",
      },
    };
    const second: api.BriefTurnResponse = {
      ...first,
      mapping: {
        ...mapping,
        site: { ...mapping.site, vehicle_access_side: "left" },
      },
      unresolved: [],
      follow_up_questions: [],
      follow_up_choices: {},
      spec_generated: true,
      spec_id: "region-spec",
    };
    const submit = vi
      .spyOn(api, "submitBriefTurn")
      .mockResolvedValueOnce(first)
      .mockResolvedValueOnce(second);
    const wrapper = createWrapper();
    const view = render(<BriefChat projectId={projectId} />, { wrapper });
    await userEvent.type(
      screen.getByTestId("brief-input"),
      "12 x 16 m, driveway",
    );
    await userEvent.click(screen.getByTestId("brief-send-button"));
    const plan = await screen.findByTestId("brief-site-access-plan");
    expect(
      within(plan).getByText("Declared site · 12 × 16 m"),
    ).toBeInTheDocument();
    await userEvent.click(within(plan).getByRole("button", { name: left }));
    await waitFor(() =>
      expect(submit).toHaveBeenLastCalledWith(projectId, {
        preliminary: true,
        conversation_id: first.conversation_id,
        previous_assistant_id: first.assistant_message_id,
        input: { type: "text", content: left },
      }),
    );
    await waitFor(() =>
      expect(screen.getByTestId("brief-site-access-plan")).toHaveTextContent(
        "Selected: left",
      ),
    );
    expect(screen.getByRole("button", { name: right })).toBeDisabled();
    view.unmount();
    render(<BriefChat projectId={projectId} />, { wrapper });
    expect(
      await screen.findByTestId("brief-site-access-plan"),
    ).toHaveTextContent("Selected: left");
    expect(submit).toHaveBeenCalledTimes(2);
  });

  it("retains text fallback when the lot rectangle is not confirmed", async () => {
    const question = "เมื่อมองจากถนนเข้าหาบ้าน ต้องเว้นทางรถเข้าฝั่งไหนคะ";
    const answer = "เว้นทางรถเข้าฝั่งซ้าย";
    vi.spyOn(api, "submitBriefTurn").mockResolvedValue({
      ...nestedBriefResponse,
      project_id: "unconfirmed-region-test",
      spec_generated: false,
      spec_id: null,
      mapping: {
        ...nestedBriefResponse.mapping,
        site: {
          plot_width_m: 12,
          plot_depth_m: 16,
          lot_dimension_status: "assumed_from_area",
          vehicle_access_requested: true,
        },
      },
      unresolved: ["vehicle_access_side"],
      follow_up_questions: [question],
      follow_up_choices: { [question]: [answer, "เว้นทางรถเข้าฝั่งขวา"] },
      source_status: {
        "site.plot_width_m": "verified",
        "site.plot_depth_m": "verified",
      },
    });
    render(<BriefChat projectId="unconfirmed-region-test" />, {
      wrapper: createWrapper(),
    });
    await userEvent.type(screen.getByTestId("brief-input"), "driveway");
    await userEvent.click(screen.getByTestId("brief-send-button"));
    expect(await screen.findByRole("button", { name: answer })).toBeEnabled();
    expect(
      screen.queryByTestId("brief-site-access-plan"),
    ).not.toBeInTheDocument();
  });

  it("loads the destination draft when the project changes in place", async () => {
    for (const project of ["A", "B"]) {
      window.localStorage.setItem(
        `scaffold.brief.v1.${project}`,
        JSON.stringify({
          conversationId: `conversation-${project}`,
          messages: [
            {
              id: `draft-${project}`,
              role: "user",
              content: `Saved draft ${project}`,
              timestamp: "2026-12-04T06:00:00Z",
            },
          ],
          properties: [],
        }),
      );
    }
    const { rerender } = render(<BriefChat projectId="A" />, {
      wrapper: createWrapper(),
    });
    expect(await screen.findByText("Saved draft A")).toBeInTheDocument();
    rerender(<BriefChat projectId="B" />);
    expect(await screen.findByText("Saved draft B")).toBeInTheDocument();
    expect(screen.queryByText("Saved draft A")).not.toBeInTheDocument();
    expect(window.localStorage.getItem("scaffold.brief.v1.B")).toContain(
      "conversation-B",
    );
  });

  it("sends the chosen access side as an answer in the open brief", async () => {
    const question = "เมื่อมองจากถนนเข้าหาบ้าน ต้องเว้นทางรถเข้าฝั่งไหนคะ";
    const answer = "เว้นทางรถเข้าฝั่งซ้าย";
    const submit = vi
      .spyOn(api, "submitBriefTurn")
      .mockResolvedValueOnce({
        ...nestedBriefResponse,
        project_id: "access-choice-test",
        spec_generated: false,
        spec_id: null,
        unresolved: ["vehicle_access_side"],
        follow_up_questions: [question],
        follow_up_choices: { [question]: [answer, "เว้นทางรถเข้าฝั่งขวา"] },
      })
      .mockResolvedValue({
        ...nestedBriefResponse,
        project_id: "access-choice-test",
      });
    render(<BriefChat projectId="access-choice-test" />, {
      wrapper: createWrapper(),
    });
    await userEvent.type(
      screen.getByTestId("brief-input"),
      "อยากให้รถเข้าข้างบ้าน",
    );
    await userEvent.click(screen.getByTestId("brief-send-button"));
    await userEvent.click(await screen.findByRole("button", { name: answer }));
    expect(submit).toHaveBeenLastCalledWith("access-choice-test", {
      preliminary: true,
      conversation_id: nestedBriefResponse.conversation_id,
      previous_assistant_id: nestedBriefResponse.assistant_message_id,
      input: { type: "text", content: answer },
    });
  });
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("keeps the six region choices synchronized with the run and labels their provenance", async () => {
    vi.spyOn(api, "submitBriefTurn").mockResolvedValue({
      ...nestedBriefResponse,
      project_id: "proj-regions",
      draft_reference: {
        edition: "test edition",
        regions: {
          north: {
            bearing_kpa: 111,
            pile: false,
            material_factor: 1.03,
            labor_factor: 0.89,
          },
          south: {
            bearing_kpa: 93,
            pile: false,
            material_factor: 1.09,
            labor_factor: 0.94,
          },
        },
        voltage_ln: 231,
        voltage_ll: 402,
        power_factor: 0.87,
        branch_conductor_count_1ph: 3,
        branch_conductor_count_3ph: 5,
      },
    });
    render(<BriefChat projectId="proj-regions" />, {
      wrapper: createWrapper(),
    });
    const presets = within(screen.getByTestId("brief-quick-presets"));
    fireEvent.click(presets.getByText("ตัวเลือกด่วนสำหรับบ้านพักอาศัย"));
    const group = within(
      presets.getByRole("group", { name: "ภูมิภาคสำหรับแบบร่าง" }),
    );
    expect(group.getByText("ค่าเริ่มต้นระบบ")).toBeVisible();
    expect(group.getAllByRole("button")).toHaveLength(6);
    const input = screen.getByTestId("brief-input");
    fireEvent.change(input, { target: { value: "บ้าน 2 ชั้น" } });
    for (const label of Object.values(api.draftRegions)) {
      const button = group.getByRole("button", { name: label });
      fireEvent.click(button);
      expect(group.getAllByRole("button", { pressed: true })).toEqual([button]);
      expect(input).toHaveValue("บ้าน 2 ชั้น");
    }
    expect(group.getByText("ผู้ใช้เลือก")).toBeVisible();
    fireEvent.click(screen.getByTestId("brief-send-button"));
    await presets.findByText(/ค่าดินสมมติ 93 kPa/);
    expect(presets.getByText(/231\/402 V.*0.87/)).toBeVisible();
    const select = screen.getByRole("combobox", { name: /ภูมิภาคที่ปลูกบ้าน/ });
    expect(select).toHaveValue("south");
    fireEvent.change(select, { target: { value: "north" } });
    expect(group.getByRole("button", { name: "เหนือ" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(presets.getByText(/111 kPa.*1.03.*0.89/)).toBeVisible();
    expect(presets.queryByText(/93 kPa/)).toBeNull();
    fireEvent.click(group.getByRole("button", { name: "ตะวันตก" }));
    expect(select).toHaveValue("west");
    expect(presets.queryByText(/111 kPa/)).toBeNull();
  });

  it("uses readable draft labels without rounding engineering values", () => {
    expect(formatValue("has_ev", false)).toBe("ไม่ติดตั้ง");
    expect(formatValue("panel_profile", "thai_standard_plugon")).toBe(
      "1 เฟส Plug-on",
    );
    expect(formatValue("panel_profile", "hip_3p40_72m_v1")).toBe(
      "3 เฟส DIN 72 โมดูล ตามแบบบ้าน",
    );
    expect(formatValue("ac_target_rooms", [])).toBe("ไม่ติดแอร์");
    expect(
      engineerReviewText({
        key: "regional.panel_profile",
        value: "three_phase_load_center",
        source: "regional_preliminary",
        standard: "edition",
        status: "engineer_only",
      }),
    ).toMatchObject({
      label: "ค่ากลางรายภาค · ตู้ไฟอ้างอิง",
      value: "3 เฟส Load Center",
      note: "ค่ากลางรายภาคสำหรับร่าง · edition · สำหรับวิศวกรตรวจ",
    });
    expect(
      engineerReviewText({ key: "run_electrical.power_factor", value: 0.8333 })
        .value,
    ).toBe("0.8333");
  });

  it("replaces all 42 ordered preset pairs without losing typed text", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);
    render(<BriefChat projectId="proj-001" />, { wrapper: createWrapper() });

    const input = screen.getByTestId("brief-input");
    const note = "บ้าน 2 ชั้น";
    fireEvent.change(input, { target: { value: note } });
    fireEvent.click(screen.getByText("ตัวเลือกด่วนสำหรับบ้านพักอาศัย"));
    const presets = within(screen.getByTestId("brief-quick-presets"));
    const groups = presets
      .getAllByRole("group")
      .filter(
        (group) => group.getAttribute("aria-label") !== "ภูมิภาคสำหรับแบบร่าง",
      );
    const expected = [
      [
        "หลังคาปั้นหยา",
        "หลังคาเพิงหมาแหงน",
        "หลังคาทรงจั่ว",
        "หลังคาโมเดิร์นซ่อนหลังคา",
      ],
      ["ที่จอดรถนอกตัวบ้านเปิดข้าง", "ที่จอดรถใต้ชั้น 2"],
      ["ห้องน้ำฝั่งซ้าย", "ห้องน้ำฝั่งขวา"],
      ["ถังบำบัดฝั่งซ้าย", "ถังบำบัดฝั่งขวา"],
      ["ปิดครัวไทย", "ครัวเปิดโล่ง"],
      ["บันไดฝั่งซ้าย", "บันไดฝั่งขวา"],
      ["ไม่ติดแอร์", "ติดแอร์เฉพาะห้องนอน", "ติดแอร์ห้องนอนและห้องรับแขก"],
      ["ไม่ติดโซลาร์", "เตรียมรองรับโซลาร์", "ติดตั้งโซลาร์"],
      ["ไม่ติดที่ชาร์จรถไฟฟ้า", "ติดตั้งที่ชาร์จรถไฟฟ้า"],
      ["ไฟฟ้า 1 เฟส ตู้ปลั๊กออน", "ไฟฟ้า 1 เฟส ตู้ DIN-Rail", "ไฟฟ้า 3 เฟส"],
    ];
    expect(groups).toHaveLength(expected.length);
    let transitions = 0;
    for (const [index, group] of groups.entries()) {
      const buttons = within(group).getAllByRole("button");
      const choices = expected[index]!;
      expect(buttons).toHaveLength(choices.length);
      for (const first of buttons) {
        for (const [choice, last] of buttons.entries()) {
          if (first === last) continue;
          fireEvent.click(first);
          fireEvent.click(last);
          expect(input).toHaveValue(`${note}\n${choices[choice]}`);
          expect(first).toHaveAttribute("aria-pressed", "false");
          expect(last).toHaveAttribute("aria-pressed", "true");
          fireEvent.click(last);
          expect(input).toHaveValue(note);
          transitions++;
        }
      }
    }
    expect(transitions).toBe(42);
  });

  it("replaces a quick choice within its group while preserving other input", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);
    const submit = vi
      .spyOn(api, "submitBriefTurn")
      .mockResolvedValue(nestedBriefResponse);
    render(<BriefChat projectId="proj-001" />, { wrapper: createWrapper() });

    const input = screen.getByTestId("brief-input");
    const typedBrief = "บ้าน 2 ชั้น มีห้องรับแขก";
    await userEvent.type(input, typedBrief);
    await userEvent.click(screen.getByText("ตัวเลือกด่วนสำหรับบ้านพักอาศัย"));
    const modernRoof = screen.getByRole("button", {
      name: "โมเดิร์นซ่อนหลังคา",
    });
    const gableRoof = screen.getByRole("button", { name: "จั่ว" });
    const threePhase = screen.getByRole("button", { name: "3 เฟส" });

    await userEvent.click(modernRoof);
    await userEvent.click(threePhase);
    await userEvent.click(gableRoof);
    expect(modernRoof).toHaveAttribute("aria-pressed", "false");
    expect(gableRoof).toHaveAttribute("aria-pressed", "true");
    expect(threePhase).toHaveAttribute("aria-pressed", "true");
    expect(input).toHaveValue(`${typedBrief}\nไฟฟ้า 3 เฟส\nหลังคาทรงจั่ว`);

    await userEvent.click(gableRoof);
    expect(input).toHaveValue(`${typedBrief}\nไฟฟ้า 3 เฟส`);
    await userEvent.click(gableRoof);
    const stairGroup = screen.getByRole("group", {
      name: "บันไดเมื่อมองจากหน้าบ้าน",
    });
    await userEvent.click(
      within(stairGroup).getByRole("button", { name: "บันไดฝั่งซ้าย" }),
    );
    await userEvent.click(
      within(stairGroup).getByRole("button", { name: "บันไดฝั่งขวา" }),
    );
    expect(submit).not.toHaveBeenCalled();
    await userEvent.click(screen.getByTestId("brief-send-button"));
    await waitFor(() =>
      expect(submit).toHaveBeenCalledWith("proj-001", {
        preliminary: true,
        conversation_id: null,
        input: {
          type: "text",
          content: `${typedBrief}\nไฟฟ้า 3 เฟส\nหลังคาทรงจั่ว\nบันไดฝั่งขวา`,
        },
      }),
    );
  });

  it("renders nested API mapping as chat cards, parameters, preview stats, unresolved fields, and citations", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);
    const submitMock = vi
      .spyOn(api, "submitBriefTurn")
      .mockResolvedValue(nestedBriefResponse);

    render(<BriefChat projectId="proj-001" />, { wrapper: createWrapper() });

    const input = screen.getByTestId("brief-input");
    await userEvent.type(input, "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ");
    await userEvent.click(screen.getByTestId("brief-send-button"));

    await screen.findByText("อ่าน brief แล้วสร้างค่า BIM เบื้องต้นให้ค่ะ");

    expect(submitMock).toHaveBeenCalledWith("proj-001", {
      preliminary: true,
      conversation_id: null,
      input: {
        content: "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ",
        type: "text",
      },
    });

    const shell = screen.getByTestId("brief-chat-shell");
    expect(within(shell).getAllByText("Floors").length).toBeGreaterThan(0);
    expect(within(shell).getAllByText("Bedrooms").length).toBeGreaterThan(0);
    expect(within(shell).getAllByText("Bathrooms").length).toBeGreaterThan(0);
    expect(within(shell).getByText("50 sq.wah")).toBeInTheDocument();
    expect(within(shell).getByText("2.5M THB")).toBeInTheDocument();
    expect(within(shell).getAllByText(/Plot Width/i).length).toBeGreaterThan(0);
    expect(within(shell).getByText(/AI service spec/i)).toBeInTheDocument();
    const summary = within(shell).getByRole("region", {
      name: "Live model summary",
    });
    expect(
      within(summary).getByText("Missing").nextElementSibling,
    ).toHaveTextContent(/^3$/);
    expect(
      within(shell).getByText("Parking spaces").nextElementSibling,
    ).toHaveTextContent(/^1$/);
    expect(within(shell).queryByText("Living")).toBeNull();
  });

  it("keeps the conversation id across turns", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);
    const submitMock = vi
      .spyOn(api, "submitBriefTurn")
      .mockResolvedValue(nestedBriefResponse);

    render(<BriefChat projectId="proj-001" />, { wrapper: createWrapper() });

    const input = screen.getByTestId("brief-input");
    const sendButton = screen.getByTestId("brief-send-button");

    await userEvent.type(input, "turn one");
    await userEvent.click(sendButton);
    await screen.findByText("อ่าน brief แล้วสร้างค่า BIM เบื้องต้นให้ค่ะ");

    await userEvent.type(input, "turn two");
    await userEvent.click(sendButton);

    await vi.waitFor(() => expect(submitMock).toHaveBeenCalledTimes(2));

    expect(submitMock.mock.calls[1]?.[1].conversation_id).toBe("conv-001");
  });

  it("revises the generated spec when a LOD 200-300 parameter is edited", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);
    vi.spyOn(api, "submitBriefTurn").mockResolvedValue(nestedBriefResponse);
    const createDesignRunMock = vi
      .spyOn(api, "createDesignRun")
      .mockResolvedValue({
        created_at: "2026-05-31T00:00:01Z",
        finished_at: "2026-05-31T00:00:02Z",
        id: "run-002",
        input_snapshot: {},
        project_id: "proj-001",
        result_summary: {},
        started_at: "2026-05-31T00:00:01Z",
        status: "completed",
      });
    const reviseMock = vi.spyOn(api, "reviseSpec").mockResolvedValue({
      created_at: "2026-05-31T00:00:00Z",
      created_by: "owner-1",
      id: "spec-002",
      is_latest: true,
      project_id: "proj-001",
      source_message_id: "am-1",
      source_type: "brief_revision",
      spec_json: {
        program: {
          bedroom_count: 4,
        },
      },
      status: "draft",
      version: 2,
    });

    render(<BriefChat projectId="proj-001" />, { wrapper: createWrapper() });

    await userEvent.type(screen.getByTestId("brief-input"), "house brief");
    await userEvent.click(screen.getByTestId("brief-send-button"));
    await screen.findByText("LOD 200-300 Draft");

    const region = screen.getByRole("combobox", { name: /ภูมิภาคที่ปลูกบ้าน/ });
    expect(region).toHaveValue("central_bkk");
    expect(within(region).getAllByRole("option")).toHaveLength(6);
    await userEvent.selectOptions(region, "south");
    const parameterRows = screen.getAllByTestId("brief-property-row");
    const bedroomRow = parameterRows.find((row) =>
      within(row).queryByText(/Bedrooms|Bedroom Count/i),
    );
    expect(
      bedroomRow,
      "Generated bedroom parameter row must be visible",
    ).toBeDefined();

    await userEvent.click(bedroomRow!);
    const editInput = await screen.findByTestId("brief-property-edit-input");
    await userEvent.clear(editInput);
    await userEvent.type(editInput, "4{Enter}");

    await waitFor(() => {
      expect(reviseMock).toHaveBeenCalledWith("proj-001", "spec-001", {
        "program.bedroom_count": "4",
      });
    });
    await waitFor(() => {
      expect(createDesignRunMock).toHaveBeenCalledWith(
        "proj-001",
        "spec-002",
        "south",
        "spec-002",
      );
    });
  });

  it("explains a plot the rooms do not fit and keeps the text for the cards", async () => {
    const saved = useAuthStore.getState();
    const owner = "layout-owner";
    const project = "proj-001";
    const key = houseDraftKey(owner, project);
    const catalog = parseCatalog(
      JSON.parse(readFileSync("public/archetypes/v2/manifest.json", "utf8")),
    );
    const hip = catalog.archetypes.find(
      (house) => house.archetype_id === "SC-2F-HIP",
    )!;
    const pilot = {
      archetype_id: "SC-2F-HIP",
      catalog_version: hip.version,
      frame_study: "fixed-frame-1217-v1",
      footprint_width_m: 10.5,
      footprint_depth_m: 11,
    } as NonNullable<api.CardPreview["review"]["pilot"]>;
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      Response.json(catalog),
    );
    vi.spyOn(api, "previewBrief").mockResolvedValue({
      rows: [],
      area: null,
      conflicts: [],
      unresolved: [],
      review: {
        required: 0,
        confirmed: [],
        missing: [],
        draft: [],
        questions: [],
        effects: [],
        preliminary: true,
        pilot,
      },
    });
    const refusal = new api.ApiError(
      "Source room/stair layout cannot be proven inside declared site envelope",
      422,
      "NEEDS_CLARIFICATION",
      undefined,
      undefined,
      "site.layout",
    );
    const send = vi
      .spyOn(api, "submitBriefTurn")
      .mockRejectedValueOnce(refusal)
      .mockRejectedValueOnce(refusal)
      .mockResolvedValue({ ...nestedBriefResponse, project_id: project });
    // jsdom has no modal dialogs.
    Object.defineProperties(HTMLDialogElement.prototype, {
      showModal: {
        configurable: true,
        value(this: HTMLDialogElement) {
          this.open = true;
        },
      },
      close: {
        configurable: true,
        value(this: HTMLDialogElement) {
          this.open = false;
        },
      },
    });
    const brief =
      "บ้าน 2 ชั้น ที่ดินกว้าง 16 เมตร ลึก 22 เมตร จอดรถ 2 คันฝั่งขวา";
    const reason = /จัดห้องหรือบันไดลงแปลงนี้ไม่ได้/;
    try {
      storeHouse(key, hip);
      useAuthStore.getState().setUser({ id: owner } as api.CurrentUser);
      render(<BriefChat projectId={project} />, { wrapper: createWrapper() });
      const input = screen.getByTestId("brief-input");
      fireEvent.change(input, { target: { value: brief } });
      fireEvent.click(screen.getByTestId("brief-send-button"));

      const answer = await screen.findByText(reason);
      expect(answer).toHaveTextContent("ปรับแบบด้วยการ์ด");
      expect(answer).toHaveTextContent("ผังทดลอง");
      expect(screen.queryByText(/ตอบกลับไม่สำเร็จ/)).toBeNull();
      expect(screen.queryByText(/Source room|site\.layout/)).toBeNull();
      await waitFor(() => expect(input).toHaveValue(brief));
      expect(send).toHaveBeenCalledOnce();

      // The cards open with the same text. A second refusal leaves them open.
      const cards = screen.getByRole("button", { name: "ปรับแบบด้วยการ์ด" });
      await waitFor(() => expect(cards).toBeEnabled());
      fireEvent.click(cards);
      const dialog = within(await screen.findByRole("dialog"));
      const text = dialog.getByPlaceholderText(/เลือกเฉพาะการ์ด/);
      expect(text).toHaveValue(brief);
      const edited = `${brief} งบ 5 ล้านบาท`;
      fireEvent.change(text, { target: { value: edited } });
      const press = async (name: string) => {
        const button = dialog.getByRole("button", { name });
        await waitFor(() => expect(button).toBeEnabled());
        fireEvent.click(button);
      };
      await press("ทวนผลกระทบ");
      await press("ยืนยันส่งร่าง");
      expect(await dialog.findByRole("alert")).toHaveTextContent(reason);
      expect(dialog.getByRole("alert")).toHaveTextContent("กลับไปแก้");
      expect(text).toHaveValue(edited);
      expect(input).toHaveValue(edited);
      expect(send).toHaveBeenCalledTimes(2);

      // Only the person's own choice of plan is sent, with nothing resized.
      await press("กลับไปแก้");
      await press("ทวนผลกระทบ");
      fireEvent.click(dialog.getByRole("radio", { name: /จอดขวา/ }));
      await press("ยืนยันส่งร่าง");
      await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
      expect(send).toHaveBeenCalledTimes(3);
      expect(send.mock.calls[2]?.[1]).toMatchObject({
        configuration: { fields: {}, resolved: [] },
        input: { type: "text", content: edited },
        pilot_layout: { ...pilot, mirror_x: true },
      });
      expect(input).toHaveValue("");
    } finally {
      cleanup();
      sessionStorage.removeItem(key);
      useAuthStore.setState(saved);
      Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal");
      Reflect.deleteProperty(HTMLDialogElement.prototype, "close");
    }
  });

  it("keeps unsent choices, text and the page when the spec was superseded", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const send = vi
      .spyOn(api, "submitBriefTurn")
      .mockResolvedValueOnce(nestedBriefResponse)
      .mockResolvedValue({ ...nestedBriefResponse, spec_id: "spec-002" });
    let refuse!: (error: Error) => void;
    const runMock = vi.spyOn(api, "createDesignRun").mockReturnValue(
      new Promise((_resolve, reject) => {
        refuse = reject;
      }),
    );
    const path = "program.bedroom_count";
    vi.spyOn(api, "previewBrief").mockImplementation(
      async (_projectId, body) => ({
        rows: [
          {
            required: true,
            group: "บ้านและห้อง",
            path,
            label: "ห้องนอน",
            unit: "ห้อง",
            options: [],
            value: body.fields[path] ?? 3,
            saved: 3,
            text: null,
            conflict: false,
          },
        ],
        area: null,
        conflicts: [],
        unresolved: [],
        review: {
          required: 1,
          confirmed: [],
          missing: [],
          draft: [],
          questions: [],
          effects: [],
          preliminary: true,
        },
      }),
    );
    const opened = vi.spyOn(window, "open");
    // jsdom has no modal dialogs.
    Object.defineProperties(HTMLDialogElement.prototype, {
      showModal: {
        configurable: true,
        value(this: HTMLDialogElement) {
          this.open = true;
        },
      },
      close: {
        configurable: true,
        value(this: HTMLDialogElement) {
          this.open = false;
        },
      },
    });
    try {
      render(
        <>
          <BriefChat projectId="proj-001" />
          <CurrentPath />
        </>,
        { wrapper: createWrapper() },
      );
      const startPath = screen.getByTestId("path").textContent;
      const input = screen.getByTestId("brief-input");
      const run = screen.getByTestId("brief-run-design-model-button");
      const cards = screen.getByRole("button", { name: "ปรับแบบด้วยการ์ด" });
      fireEvent.change(input, { target: { value: "house brief" } });
      fireEvent.click(screen.getByTestId("brief-send-button"));
      await waitFor(() => expect(run).toBeEnabled());
      await waitFor(() => expect(input).toBeEnabled());

      // Leave text, a quick choice and a region unsent before the run.
      fireEvent.change(input, { target: { value: "unsent text" } });
      const presets = within(screen.getByTestId("brief-quick-presets"));
      fireEvent.click(presets.getByText("ตัวเลือกด่วนสำหรับบ้านพักอาศัย"));
      const kitchen = presets.getByRole("button", { name: "ครัวเปิด" });
      const south = presets.getByRole("button", {
        name: api.draftRegions.south,
      });
      fireEvent.click(kitchen);
      fireEvent.click(south);
      const unsent = "unsent text\nครัวเปิดโล่ง";
      expect(input).toHaveValue(unsent);
      fireEvent.click(run);
      await waitFor(() => expect(runMock).toHaveBeenCalledOnce());
      // The card dialog cannot be opened while a run may still be refused.
      await waitFor(() => expect(cards).toBeDisabled());
      fireEvent.click(cards);
      expect(screen.queryByRole("dialog")).toBeNull();

      refuse(new api.ApiError("Superseded", 409, "SPEC_REVISION_SUPERSEDED"));
      const linkName = "เปิดรุ่นปัจจุบันในแท็บใหม่";
      const link = await screen.findByRole("link", { name: linkName });
      expect(link).toHaveAttribute("href", "/projects/proj-001/canvas");
      expect(link).toHaveAttribute("target", "_blank");
      expect(screen.getByRole("alert")).toHaveTextContent("มีรุ่นใหม่กว่า");
      expect(run).toBeDisabled();
      expect(input).toHaveValue(unsent);
      expect(kitchen).toHaveAttribute("aria-pressed", "true");
      expect(south).toHaveAttribute("aria-pressed", "true");

      // The cards start from the same unsent text and keep a picked value.
      await waitFor(() => expect(cards).toBeEnabled());
      fireEvent.click(cards);
      const dialog = within(await screen.findByRole("dialog"));
      const text = dialog.getByPlaceholderText(/เลือกเฉพาะการ์ด/);
      expect(text).toHaveValue(unsent);
      const bedrooms = await dialog.findByRole("spinbutton", {
        name: "ห้องนอน · ห้อง",
      });
      fireEvent.change(bedrooms, { target: { value: "4" } });
      const review = dialog.getByRole("button", { name: "ทวนผลกระทบ" });
      await waitFor(() => expect(review).toBeEnabled());
      expect(bedrooms).toHaveValue(4);
      expect(dialog.getByText("แก้ด้วยการ์ด")).toBeVisible();
      expect(text).toHaveValue(unsent);
      expect(link).toBeInTheDocument();
      expect(send).toHaveBeenCalledOnce();

      // Sending them makes a new spec, which lifts the refusal.
      fireEvent.click(review);
      fireEvent.click(dialog.getByRole("button", { name: "ยืนยันส่งร่าง" }));
      await waitFor(() => expect(run).toBeEnabled());
      expect(send).toHaveBeenCalledTimes(2);
      expect(send.mock.calls[1]?.[1]).toMatchObject({
        configuration: { fields: { [path]: 4 }, resolved: [] },
        input: { type: "text", content: unsent },
      });
      expect(screen.queryByRole("link", { name: linkName })).toBeNull();
      // Nothing ran, opened or changed page by itself.
      expect(runMock).toHaveBeenCalledOnce();
      expect(opened).not.toHaveBeenCalled();
      expect(screen.getByTestId("path")).toHaveTextContent(startPath!);
    } finally {
      cleanup();
      Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal");
      Reflect.deleteProperty(HTMLDialogElement.prototype, "close");
    }
  });
});
