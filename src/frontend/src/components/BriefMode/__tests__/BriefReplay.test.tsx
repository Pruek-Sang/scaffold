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
