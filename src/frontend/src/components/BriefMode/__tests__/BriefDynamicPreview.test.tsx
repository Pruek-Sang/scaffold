import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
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

const baseResponse: api.BriefTurnResponse = {
  assistant_message_id: "am-1",
  citations: [],
  confidence: {},
  conversation_id: "conv-001",
  follow_up_questions: [],
  mapping: {
    program: {
      bathroom_count: 2,
      bedroom_count: 3,
      floor_count: 2,
    },
    site: {
      land_area_sqw: 50,
    },
  },
  mapping_run_id: "mr-1",
  mode: "brief",
  project_id: "proj-001",
  response_text: "Preview updated",
  spec_generated: true,
  spec_id: "spec-001",
  source_status: {},
  unresolved: [],
  user_message_id: "um-1",
};

describe("BriefDynamicPreview", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("updates the mini plan and parameter panel from the latest brief response", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);
    vi.spyOn(api, "submitBriefTurn").mockResolvedValue(baseResponse);

    render(<BriefChat projectId="proj-001" />, { wrapper: createWrapper() });

    await userEvent.type(screen.getByTestId("brief-input"), "บ้าน 2 ชั้น");
    await userEvent.click(screen.getByTestId("brief-send-button"));

    await screen.findByText("Preview updated");

    expect(screen.getAllByText("F1").length).toBeGreaterThan(0);
    expect(screen.getAllByText("F2").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Living").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Bedrooms").length).toBeGreaterThan(0);
    expect(screen.getByText("50 sq.wah")).toBeInTheDocument();
  });
});
