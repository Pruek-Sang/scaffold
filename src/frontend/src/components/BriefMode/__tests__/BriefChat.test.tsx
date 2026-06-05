import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import * as api from "../../../services/scaffoldApi";
import BriefChat from "../BriefChat";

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
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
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
    expect(within(shell).getAllByText("Living").length).toBeGreaterThan(0);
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
      expect(createDesignRunMock).toHaveBeenCalledWith("proj-001", "spec-002");
    });
  });
});
