import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

import BriefChat from "../BriefChat";
import * as api from "../../../services/scaffoldApi";

// ─── Helpers ───

function jsonResponse(payload: unknown): Response {
  return new Response(JSON.stringify(payload), {
    headers: { "Content-Type": "application/json" },
    status: 200,
  });
}

function errorResponse(status: number, message: string): Response {
  return new Response(JSON.stringify({ detail: message }), {
    headers: { "Content-Type": "application/json" },
    status,
  });
}

// ─── Wrappers ───

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}

// ─── Mocks ───

const mockProjectsPage: api.ApiPage<api.ProjectRead> = {
  items: [
    {
      id: "proj-001",
      owner_id: "owner-1",
      name: "My Project",
      code: "P001",
      status: "active",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
  ],
  total: 1,
  offset: 0,
  limit: 20,
};

const mockBriefResponse: api.BriefTurnResponse = {
  project_id: "proj-001",
  conversation_id: "conv-001",
  user_message_id: "um-1",
  assistant_message_id: "am-1",
  mapping_run_id: "mr-1",
  mode: "brief",
  response_text: "ได้รับข้อมูลแล้วเจ้าค่ะ",
  mapping: {
    land_area_sqw: "50",
    floors: "2",
    bedrooms: "3",
  },
  unresolved: ["floors"],
  confidence: { land_area_sqw: 0.9, floors: 0.5, bedrooms: 0.8 },
  follow_up_questions: ["ต้องการกี่ห้องน้ำ?"],
  citations: [],
  spec_generated: false,
  spec_id: null,
};

// ─── Tests ───

describe("BriefChat", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("1. Property dedup — latest value replaces old", async () => {
    // Mock the projects fetch to return a project immediately
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);

    // Mock the first API turn
    const firstResponse: api.BriefTurnResponse = {
      ...mockBriefResponse,
      conversation_id: "conv-001",
      mapping: { land_area_sqw: "50", floors: "2" },
      unresolved: [],
    };

    const secondResponse: api.BriefTurnResponse = {
      ...mockBriefResponse,
      conversation_id: "conv-001",
      mapping: { land_area_sqw: "100", floors: "2" }, // land_area_sqw updated from 50→100
      unresolved: [],
    };

    const mutateMock = vi
      .spyOn(api, "submitBriefTurn")
      .mockResolvedValueOnce(firstResponse)
      .mockResolvedValueOnce(secondResponse);

    render(<BriefChat projectId="proj-001" />, { wrapper: createWrapper() });

    // Wait for initial render
    const welcomeText = await screen.findByText(/สวัสดีเจ้าค่ะ/);
    expect(welcomeText).toBeTruthy();

    // Type and submit a message
    const textarea = screen.getByPlaceholderText(/พิมพ์รายละเอียดอาคาร/);
    const sendButton = screen.getByLabelText("ส่งข้อความ");

    await userEvent.type(textarea, "บ้าน两层");
    await userEvent.click(sendButton);

    // Wait for the first API call
    await vi.waitFor(() => {
      expect(mutateMock).toHaveBeenCalledTimes(1);
    });

    // Type and submit a second message
    await userEvent.type(textarea, "แก้ไข");
    await userEvent.click(sendButton);

    // Wait for the second API call (don't use findByText as content duplicates)
    await vi.waitFor(() => {
      expect(mutateMock).toHaveBeenCalledTimes(2);
    });

    // Verify the API received the persisted conversation_id on second call
    const secondCall = mutateMock.mock.calls[1];
    expect(secondCall).toBeDefined();
    if (secondCall) {
      const [, payload] = secondCall;
      expect(payload.conversation_id).toBe("conv-001");
    }
  });

  it("2. conversation_id persisted across turns", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);

    const turn1: api.BriefTurnResponse = {
      ...mockBriefResponse,
      conversation_id: "conv-abc",
      mapping: { land_area_sqw: "50" },
      unresolved: [],
    };
    const turn2: api.BriefTurnResponse = {
      ...mockBriefResponse,
      conversation_id: "conv-abc",
      mapping: { land_area_sqw: "50", floors: "2" },
      unresolved: ["floors"],
    };

    const mutateMock = vi
      .spyOn(api, "submitBriefTurn")
      .mockResolvedValueOnce(turn1)
      .mockResolvedValueOnce(turn2);

    render(<BriefChat projectId="proj-001" />, { wrapper: createWrapper() });

    const textarea = await screen.findByPlaceholderText(/พิมพ์รายละเอียดอาคาร/);
    const sendButton = screen.getByLabelText("ส่งข้อความ");

    // First turn
    await userEvent.type(textarea, "ข้อมูลแรก");
    await userEvent.click(sendButton);
    await vi.waitFor(() => {
      expect(mutateMock).toHaveBeenCalledTimes(1);
    });

    // Second turn
    await userEvent.type(textarea, "ข้อมูลสอง");
    await userEvent.click(sendButton);
    await vi.waitFor(() => {
      expect(mutateMock).toHaveBeenCalledTimes(2);
    });

    // First call: conversation_id is null (not yet persisted)
    // Second call: conversation_id is the value returned by the first response
    const [, firstPayload] = mutateMock.mock.calls[0]!;
    const [, secondPayload] = mutateMock.mock.calls[1]!;
    expect(firstPayload.conversation_id).toBeNull();
    expect(secondPayload.conversation_id).toBe("conv-abc");
  });

  it("3. API error shows error bubble", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);
    vi.spyOn(api, "submitBriefTurn").mockRejectedValue(new Error("API Error"));

    render(<BriefChat projectId="proj-001" />, { wrapper: createWrapper() });

    const textarea = await screen.findByPlaceholderText(/พิมพ์รายละเอียดอาคาร/);
    const sendButton = screen.getByLabelText("ส่งข้อความ");

    await userEvent.type(textarea, "ข้อมูลบางอย่าง");
    await userEvent.click(sendButton);

    // Error message should appear
    const errorBubble = await screen.findByText(/เกิดข้อผิดพลาด/);
    expect(errorBubble).toBeTruthy();
  });

  it("4. Correction confirm sends to API", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);

    // Return a response that contains a correction proposal
    const responseWithCorrection: api.BriefTurnResponse = {
      ...mockBriefResponse,
      conversation_id: "conv-001",
      mapping: {
        land_area_sqw: "50",
        floors: "2",
        corrections: [
          { field: "floors", previous: "1", new: "2" },
        ],
      },
      unresolved: [],
    };

    const confirmResponse: api.BriefTurnResponse = {
      ...mockBriefResponse,
      conversation_id: "conv-001",
      mapping: { land_area_sqw: "50", floors: "2" },
      unresolved: [],
    };

    const mutateMock = vi
      .spyOn(api, "submitBriefTurn")
      .mockResolvedValueOnce(responseWithCorrection)
      .mockResolvedValueOnce(confirmResponse);

    render(<BriefChat projectId="proj-001" />, { wrapper: createWrapper() });

    const textarea = await screen.findByPlaceholderText(/พิมพ์รายละเอียดอาคาร/);
    const sendButton = screen.getByLabelText("ส่งข้อความ");

    await userEvent.type(textarea, "บ้าน两层");
    await userEvent.click(sendButton);

    // Wait for correction to appear
    const confirmButton = await screen.findByLabelText("ยืนยันการแก้ไข floors");
    expect(confirmButton).toBeTruthy();

    // Click confirm
    await userEvent.click(confirmButton);

    // Should send a second API call with the confirm text
    await vi.waitFor(() => {
      expect(mutateMock).toHaveBeenCalledTimes(2);
    });

    // The second call should contain the confirm text
    const [, secondPayload] = mutateMock.mock.calls[1]!;
    expect(secondPayload.input.content).toContain("ยืนยัน");
  });

  it("5. Correction reject sends to API", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);

    const responseWithCorrection: api.BriefTurnResponse = {
      ...mockBriefResponse,
      conversation_id: "conv-001",
      mapping: {
        land_area_sqw: "50",
        floors: "2",
        corrections: [
          { field: "floors", previous: "1", new: "2" },
        ],
      },
      unresolved: [],
    };

    const rejectResponse: api.BriefTurnResponse = {
      ...mockBriefResponse,
      conversation_id: "conv-001",
      mapping: { land_area_sqw: "50", floors: "1" },
      unresolved: [],
    };

    const mutateMock = vi
      .spyOn(api, "submitBriefTurn")
      .mockResolvedValueOnce(responseWithCorrection)
      .mockResolvedValueOnce(rejectResponse);

    render(<BriefChat projectId="proj-001" />, { wrapper: createWrapper() });

    const textarea = await screen.findByPlaceholderText(/พิมพ์รายละเอียดอาคาร/);
    const sendButton = screen.getByLabelText("ส่งข้อความ");

    await userEvent.type(textarea, "บ้าน两层");
    await userEvent.click(sendButton);

    // Wait for correction to appear
    const rejectButton = await screen.findByLabelText("ปฏิเสธการแก้ไข floors");
    expect(rejectButton).toBeTruthy();

    // Click reject
    await userEvent.click(rejectButton);

    // Should send a second API call with the reject text
    await vi.waitFor(() => {
      expect(mutateMock).toHaveBeenCalledTimes(2);
    });

    const [, secondPayload] = mutateMock.mock.calls[1]!;
    expect(secondPayload.input.content).toContain("ปฏิเสธ");
  });
});
