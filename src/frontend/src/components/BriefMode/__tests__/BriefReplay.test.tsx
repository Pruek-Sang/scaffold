import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import * as api from "../../../services/scaffoldApi";
import { useAuthStore } from "../../../stores/authStore";
import { useBriefConversation } from "../useBriefConversation";

const response: api.BriefTurnResponse = {
  project_id: "p",
  conversation_id: "conversation",
  assistant_message_id: "head",
  user_message_id: "message",
  mapping_run_id: "m",
  mode: "brief",
  response_text: "accepted",
  mapping: {},
  confidence: {},
  unresolved: [],
  follow_up_questions: [],
  citations: [],
  spec_generated: true,
  spec_id: "spec",
  source_status: {},
};
function session(owner = "a") {
  useAuthStore.getState().setAccessToken("session-" + owner);
  useAuthStore.getState().setUser({
    id: owner,
    display_name: owner,
    email: "a@example.test",
    roles: [],
    is_active: true,
    is_superuser: false,
  });
}
function mount() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return renderHook(() => useBriefConversation("p"), {
    wrapper: ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>
        <MemoryRouter>{children}</MemoryRouter>
      </QueryClientProvider>
    ),
  });
}
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  window.localStorage.clear();
  useAuthStore.getState().clearAuth();
});

it("atomically admits only one turn per render, then advances its head", async () => {
  session();
  const send = vi.spyOn(api, "submitBriefTurn").mockResolvedValue(response);
  const { result } = mount();
  act(() => {
    result.current.handleAnswerChoice("first");
    result.current.handleConfirmAll();
  });
  await waitFor(() => expect(result.current.latestSpec.specId).toBe("spec"));
  expect(send).toHaveBeenCalledTimes(1);
  act(() => result.current.handleAnswerChoice("second"));
  await waitFor(() => expect(send).toHaveBeenCalledTimes(2));
  expect(send.mock.calls[1]?.[1].previous_assistant_id).toBe("head");
});

it("drops a slower answer after a different account opens the same project", async () => {
  session();
  let finish!: (data: api.BriefTurnResponse) => void;
  const waiting = new Promise<api.BriefTurnResponse>((resolve) => {
    finish = resolve;
  });
  const send = vi
    .spyOn(api, "submitBriefTurn")
    .mockReturnValueOnce(waiting)
    .mockResolvedValue({ ...response, spec_id: "new" });
  const old = mount();
  act(() => old.result.current.handleAnswerChoice("first"));
  await waitFor(() => expect(send).toHaveBeenCalledOnce());
  old.unmount();
  session("b");
  const next = mount();
  act(() => next.result.current.handleAnswerChoice("second"));
  await waitFor(() =>
    expect(next.result.current.latestSpec.specId).toBe("new"),
  );
  await act(async () => {
    finish(response);
    await waiting;
  });
  expect(next.result.current.latestSpec.specId).toBe("new");
  expect(localStorage.getItem("scaffold.brief.v2.a.p")).toBeNull();
  expect(localStorage.getItem("scaffold.brief.v2.b.p")).toContain(
    '"specId":"new"',
  );
});

it("never overwrites a newer draft from another tab", async () => {
  session();
  let finish!: (data: api.BriefTurnResponse) => void;
  const waiting = new Promise<api.BriefTurnResponse>((resolve) => {
    finish = resolve;
  });
  const send = vi.spyOn(api, "submitBriefTurn").mockReturnValue(waiting);
  const { result } = mount();
  act(() => result.current.handleAnswerChoice("first"));
  await waitFor(() => expect(send).toHaveBeenCalledOnce());
  localStorage.setItem("scaffold.brief.v2.a.p", '{"conversationId":"other"}');
  await act(async () => {
    finish(response);
    await waiting;
  });
  await waitFor(() => expect(result.current.isPending).toBe(false));
  expect(result.current.latestSpec.specId).toBeNull();
  expect(localStorage.getItem("scaffold.brief.v2.a.p")).toBe(
    '{"conversationId":"other"}',
  );
});

it("expires only the submitting session and never retries an unauthorized turn", async () => {
  session();
  const send = vi
    .spyOn(api, "submitBriefTurn")
    .mockRejectedValue(new api.ApiError("Expired", 401));
  const { result } = mount();
  act(() => result.current.handleAnswerChoice("first"));
  await waitFor(() => expect(useAuthStore.getState().accessToken).toBeNull());
  expect(send).toHaveBeenCalledOnce();
});

it.each([
  ["another field", 422, "NEEDS_CLARIFICATION", "site.setbacks"],
  ["another code", 422, "E422001", "site.layout"],
  ["a server fault", 500, "E500001", undefined],
] as const)(
  "does not call %s a layout refusal",
  async (_name, status, code, field) => {
    session();
    vi.spyOn(api, "submitBriefTurn").mockRejectedValue(
      new api.ApiError("raw", status, code, undefined, undefined, field),
    );
    const { result } = mount();
    act(() => result.current.handleAnswerChoice("first"));
    await waitFor(() =>
      expect(result.current.messages.at(-1)?.content).toContain(
        "ตอบกลับไม่สำเร็จ",
      ),
    );
    expect(result.current.messages.at(-1)?.content).not.toContain("ลงแปลง");
  },
);

it.each(["chat", "cards"] as const)(
  "leaves another tab's draft alone when a %s turn is refused late",
  async (from) => {
    session();
    let refuse!: (error: Error) => void;
    const send = vi.spyOn(api, "submitBriefTurn").mockReturnValue(
      new Promise((_resolve, reject) => {
        refuse = reject;
      }),
    );
    const { result } = mount();
    const failed = vi.fn();
    act(() => result.current.setInputValue("old text"));
    act(() => {
      if (from === "chat") result.current.handleSubmit();
      else
        result.current.submitCards(
          "card text",
          { fields: {}, resolved: [] },
          vi.fn(),
          failed,
        );
    });
    await waitFor(() => expect(send).toHaveBeenCalledOnce());
    const before = result.current.inputValue;
    expect(before).toBe(from === "chat" ? "" : "old text");
    const other = '{"conversationId":"other"}';
    localStorage.setItem("scaffold.brief.v2.a.p", other);
    await act(async () =>
      refuse(
        new api.ApiError(
          "raw",
          422,
          "NEEDS_CLARIFICATION",
          undefined,
          undefined,
          "site.layout",
        ),
      ),
    );
    await waitFor(() => expect(result.current.isPending).toBe(false));
    expect(result.current.inputValue).toBe(before);
    expect(
      result.current.messages.some((row) => row.content.includes("ลงแปลง")),
    ).toBe(false);
    // The cards only learn that sending failed, not a reason for another draft.
    if (from === "cards") expect(failed.mock.calls).toEqual([[]]);
    expect(result.current.designRunError).toContain("อีกแท็บ");
    expect(localStorage.getItem("scaffold.brief.v2.a.p")).toBe(other);
    expect(send).toHaveBeenCalledOnce();
  },
);

it("reuses a lost run intent across reload and advances only on success", async () => {
  session();
  vi.spyOn(console, "error").mockImplementation(() => {});
  vi.spyOn(api, "submitBriefTurn").mockResolvedValue(response);
  // Hold the replay open until React has observed the pending transition.
  // An immediately resolved mock can leave the previous idle render visible.
  let finishReplay!: () => void;
  const replay = new Promise<void>((resolve) => {
    finishReplay = resolve;
  });
  const run = vi
    .spyOn(api, "createDesignRun")
    .mockRejectedValueOnce(new Error("post-commit timeout"))
    .mockImplementation(async () => {
      await replay;
      return {
        id: "saved",
        project_id: "p",
        status: "completed",
        input_snapshot: {},
        result_summary: null,
        started_at: null,
        finished_at: null,
        created_at: null,
      };
    });
  const first = mount();
  act(() => first.result.current.handleAnswerChoice("go"));
  await waitFor(() =>
    expect(first.result.current.latestSpec.generated).toBe(true),
  );
  act(() => {
    first.result.current.handleRunDesignModel();
    first.result.current.handleRunDesignModel();
  });
  await waitFor(() => expect(first.result.current.designRunError).toBeTruthy());
  expect(run).toHaveBeenCalledOnce();
  first.unmount();
  const next = mount();
  await waitFor(() =>
    expect(next.result.current.latestSpec.generated).toBe(true),
  );
  act(() => next.result.current.handleRunDesignModel());
  await waitFor(() => expect(run).toHaveBeenCalledTimes(2));
  expect(run.mock.calls[0]).toEqual(["p", "spec", "central_bkk", "spec"]);
  expect(run.mock.calls[1]).toEqual(run.mock.calls[0]);
  await waitFor(() =>
    expect(next.result.current.isRunningDesignModel).toBe(true),
  );
  await act(async () => finishReplay());
  await waitFor(() =>
    expect(next.result.current.isRunningDesignModel).toBe(false),
  );
  act(() => next.result.current.handleRunDesignModel());
  await waitFor(() => expect(run).toHaveBeenCalledTimes(3));
  expect(run.mock.calls[2]).toEqual(["p", "spec", "central_bkk", "saved"]);
});
it("does not change another tab's saved revision on mount", async () => {
  session();
  const key = "scaffold.brief.v2.a.p";
  const pending = JSON.stringify({
    conversationId: "c",
    assistantId: "head",
    spec: { generated: true, specId: "old" },
    savedAt: 10,
  });
  localStorage.setItem(key, pending);
  const { result } = mount();
  await waitFor(() => expect(result.current.latestSpec.specId).toBe("old"));
  expect(localStorage.getItem(key)).toBe(pending);
});

it("does not submit the opening turn when another tab holds the write lock", async () => {
  session();
  const send = vi.spyOn(api, "submitBriefTurn").mockResolvedValue(response);
  const original = Object.getOwnPropertyDescriptor(navigator, "locks");
  try {
    Object.defineProperty(navigator, "locks", {
      configurable: true,
      value: {
        request: vi.fn(
          (
            _key: string,
            _options: unknown,
            cb: (lock: null) => Promise<unknown>,
          ) => cb(null),
        ),
      },
    });
    const { result } = mount();
    act(() => result.current.handleAnswerChoice("go"));
    await waitFor(() =>
      expect(result.current.designRunError).toContain("อีกแท็บ"),
    );
    expect(send).not.toHaveBeenCalled();
  } finally {
    if (original) Object.defineProperty(navigator, "locks", original);
    else Reflect.deleteProperty(navigator, "locks");
  }
});

const conflict = (code: string) => new api.ApiError("Plan moved on", 409, code);
const finished: api.DesignRunResponse = {
  id: "saved",
  project_id: "p",
  status: "completed",
  input_snapshot: {},
  result_summary: null,
  started_at: null,
  finished_at: null,
  created_at: null,
};
const withBedrooms: api.BriefTurnResponse = {
  ...response,
  mapping: { program: { bedroom_count: 3 } },
};
type Brief = { current: ReturnType<typeof useBriefConversation> };
const bedrooms = (result: Brief) =>
  result.current.properties.find(
    (row) => row.rawPath === "program.bedroom_count",
  )!;

/** Send the opening turn and leave unsent text in the box. */
async function begin() {
  session();
  vi.spyOn(console, "error").mockImplementation(() => {});
  const view = mount();
  act(() => view.result.current.handleAnswerChoice("go"));
  await waitFor(() =>
    expect(view.result.current.latestSpec.generated).toBe(true),
  );
  await waitFor(() => expect(view.result.current.isPending).toBe(false));
  act(() => view.result.current.setInputValue("unsent text"));
  return view;
}

it("never sends a superseded spec again until new data makes another spec", async () => {
  const send = vi
    .spyOn(api, "submitBriefTurn")
    .mockResolvedValueOnce(withBedrooms)
    .mockResolvedValue({ ...withBedrooms, spec_id: "new" });
  const run = vi
    .spyOn(api, "createDesignRun")
    .mockRejectedValueOnce(conflict("SPEC_REVISION_SUPERSEDED"))
    .mockResolvedValue(finished);
  const revise = vi.spyOn(api, "reviseSpec");
  const first = await begin();
  act(() => first.result.current.handleRunDesignModel());
  await waitFor(() =>
    expect(first.result.current.runConflict).toBe("SPEC_REVISION_SUPERSEDED"),
  );
  await waitFor(() => expect(first.result.current.isPending).toBe(false));
  expect(first.result.current.designRunError).toContain("มีรุ่นใหม่กว่า");
  expect(first.result.current.inputValue).toBe("unsent text");
  expect(first.result.current.latestSpec.specId).toBe("spec");

  // Neither a second click nor an edited value may send the old revision.
  await act(async () => first.result.current.handleRunDesignModel());
  await act(async () =>
    first.result.current.handlePropertyEdit(bedrooms(first.result), "7"),
  );
  expect(run).toHaveBeenCalledOnce();
  expect(revise).not.toHaveBeenCalled();
  expect(bedrooms(first.result).value).toBe("3");
  expect(first.result.current.messages.at(-1)?.content).toContain("= 7");

  // A reload does not forget it either.
  await waitFor(() =>
    expect(localStorage.getItem("scaffold.brief.v2.a.p")).toContain(
      '"supersededSpecId":"spec"',
    ),
  );
  first.unmount();
  const next = mount();
  await waitFor(() =>
    expect(next.result.current.runConflict).toBe("SPEC_REVISION_SUPERSEDED"),
  );
  await act(async () => next.result.current.handleRunDesignModel());
  expect(run).toHaveBeenCalledOnce();

  // Cards stay open for new data, and the revision they make can be calculated.
  const cards = { fields: { "program.bedroom_count": 4 }, resolved: [] };
  const done = vi.fn();
  act(() => next.result.current.submitCards("", cards, done, vi.fn()));
  await waitFor(() =>
    expect(next.result.current.latestSpec.specId).toBe("new"),
  );
  expect(send.mock.calls[1]?.[1].configuration).toEqual(cards);
  expect(next.result.current.runConflict).toBeNull();
  expect(next.result.current.designRunError).toBeNull();
  await waitFor(() => expect(next.result.current.isPending).toBe(false));
  expect(done).toHaveBeenCalledOnce();
  act(() => next.result.current.handleRunDesignModel());
  await waitFor(() => expect(run).toHaveBeenCalledTimes(2));
  expect(run.mock.calls[1]?.[1]).toBe("new");
});

it.each([
  new TypeError("Failed to fetch"),
  new api.ApiError("Gateway Timeout", 504),
])(
  "directs the reader to history after a lost run response (%s)",
  async (error) => {
    vi.spyOn(api, "submitBriefTurn").mockResolvedValue(response);
    const run = vi.spyOn(api, "createDesignRun").mockRejectedValue(error);
    const { result } = await begin();
    act(() => result.current.handleRunDesignModel());
    await waitFor(() =>
      expect(result.current.designRunError).toContain("ประวัติและเทียบรุ่น"),
    );
    expect(result.current.designRunError).not.toContain("Engineer Review");
    expect(result.current.inputValue).toBe("unsent text");
    expect(result.current.runConflict).toBeNull();
    expect(run).toHaveBeenCalledOnce();
  },
);

it("really runs again after the plan changed during a run", async () => {
  vi.spyOn(api, "submitBriefTurn").mockResolvedValue(response);
  const run = vi
    .spyOn(api, "createDesignRun")
    .mockRejectedValueOnce(conflict("PLAN_CHANGED_DURING_RUN"))
    .mockResolvedValue(finished);
  const { result } = await begin();
  act(() => result.current.handleRunDesignModel());
  await waitFor(() =>
    expect(result.current.runConflict).toBe("PLAN_CHANGED_DURING_RUN"),
  );
  await waitFor(() => expect(result.current.isPending).toBe(false));
  expect(result.current.designRunError).toContain("ผังเปลี่ยนระหว่างคำนวณ");
  expect(result.current.inputValue).toBe("unsent text");

  act(() => result.current.handleRunDesignModel());
  await waitFor(() => expect(run).toHaveBeenCalledTimes(2));
  // The first key names the refused run, so sending it again would only return that failure.
  expect(run.mock.calls[1]?.[1]).toBe("spec");
  expect(run.mock.calls[1]?.[3]).not.toBe(run.mock.calls[0]?.[3]);
  await waitFor(() => expect(result.current.isPending).toBe(false));
  expect(result.current.runConflict).toBeNull();
  expect(result.current.designRunError).toBeNull();
});

const revised: api.ProjectSpecRead = {
  created_at: "2026-12-27T00:00:00Z",
  created_by: "a",
  id: "revised",
  is_latest: true,
  project_id: "p",
  source_message_id: null,
  source_type: "brief_revision",
  spec_json: {},
  status: "draft",
  version: 2,
};

it.each([
  ["SPEC_REVISION_SUPERSEDED", 1],
  ["PLAN_CHANGED_DURING_RUN", 2],
])("handles %s after an edited value the same way", async (code, runs) => {
  vi.spyOn(api, "submitBriefTurn").mockResolvedValue(withBedrooms);
  vi.spyOn(api, "reviseSpec").mockResolvedValue(revised);
  const run = vi
    .spyOn(api, "createDesignRun")
    .mockRejectedValueOnce(conflict(code))
    .mockResolvedValue(finished);
  const { result } = await begin();
  act(() => result.current.handlePropertyEdit(bedrooms(result), "4"));
  await waitFor(() => expect(result.current.runConflict).toBe(code));
  await waitFor(() => expect(result.current.isPending).toBe(false));
  expect(result.current.latestSpec.specId).toBe("revised");
  expect(bedrooms(result).value).toBe("4");
  expect(result.current.inputValue).toBe("unsent text");

  await act(async () => result.current.handleRunDesignModel());
  await waitFor(() => expect(run).toHaveBeenCalledTimes(runs));
  await waitFor(() => expect(result.current.isPending).toBe(false));
  expect(run.mock.calls.map((call) => call[1])).toEqual(
    Array.from({ length: runs }, () => "revised"),
  );
  expect(new Set(run.mock.calls.map((call) => call[3])).size).toBe(runs);
});

it("learns from a refused edit that the revision was replaced", async () => {
  vi.spyOn(api, "submitBriefTurn").mockResolvedValue(withBedrooms);
  const revise = vi
    .spyOn(api, "reviseSpec")
    .mockRejectedValue(conflict("E409002"));
  const run = vi.spyOn(api, "createDesignRun");
  const { result } = await begin();
  act(() => result.current.handlePropertyEdit(bedrooms(result), "4"));
  await waitFor(() =>
    expect(result.current.runConflict).toBe("SPEC_REVISION_SUPERSEDED"),
  );
  await waitFor(() => expect(result.current.isPending).toBe(false));
  // The value on screen is the stored one, and the typed one is still readable.
  expect(bedrooms(result).value).toBe("3");
  expect(result.current.messages.at(-1)?.content).toContain("= 4");
  expect(result.current.isEditingProperty).toBe(false);
  await act(async () =>
    result.current.handlePropertyEdit(bedrooms(result), "5"),
  );
  await act(async () => result.current.handleRunDesignModel());
  expect(revise).toHaveBeenCalledOnce();
  expect(run).not.toHaveBeenCalled();
});
