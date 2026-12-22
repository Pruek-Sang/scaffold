import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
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

  it("shows whole-house counts without inventing rooms, stairs or per-floor plans", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);
    vi.spyOn(api, "submitBriefTurn")
      .mockResolvedValueOnce({
        ...baseResponse,
        response_text: "One-storey draft",
        mapping: {
          program: {
            floor_count: 1,
            bedroom_count: 2,
            bathroom_count: 2,
            parking_count: 1,
          },
        },
        unresolved: ["engineer_default_confirmation"],
      })
      .mockResolvedValueOnce({
        ...baseResponse,
        mapping: { ...baseResponse.mapping, parking_count: 0 },
      });

    render(<BriefChat projectId="proj-001" />, { wrapper: createWrapper() });

    const totals = screen.getByRole("region", { name: "House totals" });
    const value = (label: string) =>
      within(totals).getByText(label).nextElementSibling;
    const inventedRoom = () =>
      within(totals).queryAllByText(/^(F\d+|ST|Living|Bath|Bed \d+)$/);
    expect(value("Floors")).toHaveTextContent(/^-$/);
    expect(value("Parking spaces")).toHaveTextContent(/^-$/);
    expect(inventedRoom()).toHaveLength(0);

    await userEvent.type(screen.getByTestId("brief-input"), "บ้าน 1 ชั้น");
    await userEvent.click(screen.getByTestId("brief-send-button"));
    await screen.findByText("One-storey draft");
    expect(value("Floors")).toHaveTextContent(/^1$/);
    expect(value("Bedrooms")).toHaveTextContent(/^2$/);
    expect(value("Bathrooms")).toHaveTextContent(/^2$/);
    expect(value("Parking spaces")).toHaveTextContent(/^1$/);
    expect(inventedRoom()).toHaveLength(0);
    const summary = screen.getByRole("region", { name: "Live model summary" });
    expect(
      within(summary).getByText("Missing").nextElementSibling,
    ).toHaveTextContent(/^0$/);
    expect(screen.queryByText("Missing inputs")).toBeNull();
    expect(
      screen.getByRole("region", { name: "Engineering review" }),
    ).toHaveTextContent(/pending/i);
    expect(screen.getByTestId("brief-run-design-model-button")).toBeEnabled();

    await userEvent.type(screen.getByTestId("brief-input"), "บ้าน 2 ชั้น");
    await userEvent.click(screen.getByTestId("brief-send-button"));

    await screen.findByText("Preview updated");

    expect(value("Floors")).toHaveTextContent(/^2$/);
    expect(value("Bedrooms")).toHaveTextContent(/^3$/);
    expect(value("Bathrooms")).toHaveTextContent(/^2$/);
    expect(value("Parking spaces")).toHaveTextContent(/^0$/);
    expect(inventedRoom()).toHaveLength(0);
    expect(
      screen.queryByRole("region", { name: "Engineering review" }),
    ).toBeNull();
    expect(screen.getByText("50 sq.wah")).toBeInTheDocument();
  });
});
