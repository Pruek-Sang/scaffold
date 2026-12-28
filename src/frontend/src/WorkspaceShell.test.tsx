import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import * as history from "./services/runHistory";
import * as api from "./services/scaffoldApi";
import { WorkspaceShell } from "./WorkspaceShell";

// Only the page body is left out. The header and its history are the real ones.
vi.mock("./components/DocumentsPage", () => ({ default: () => null }));
vi.mock("./components/Canvas2D/LayoutDraftLinks", () => ({
  default: () => null,
}));

const proto = HTMLDialogElement.prototype;
const original = { showModal: proto.showModal, close: proto.close };

beforeEach(() => {
  proto.showModal = function () {
    this.open = true;
  };
  proto.close = function () {
    this.open = false;
  };
});

afterEach(() => {
  cleanup();
  Object.assign(proto, original);
  vi.restoreAllMocks();
});

const revision = (project: string, version: number): history.Revision => ({
  id: `${project}-run-${version}`,
  project_id: project,
  spec_id: `${project}-spec-${version}`,
  version,
  status: "completed",
  created_at: "2026-12-01T00:00:00Z",
  draft_status: null,
  is_current: version === 2,
});

/** A priced list whose only line is named after the pair it was read for. */
const snapshot = (pair: string, quantity: number) =>
  ({
    plan: null,
    review: {
      status: "PRELIMINARY",
      prices: [
        {
          ref: pair,
          name: "Work",
          discipline: "architecture",
          unit: "m2",
          quantity,
          rate: 100,
          amount: quantity * 100,
          status: "VERIFIED",
          vat_basis: "VAT_EXCLUDED",
        },
      ],
      pending: [],
      scope: [],
    },
  }) as unknown as history.RevisionSnapshot;

type SentPair = { pair: string; signal: AbortSignal; answer: () => void };

function BrowserBack() {
  const navigate = useNavigate();
  return (
    <button type="button" onClick={() => void navigate(-1)}>
      Browser back
    </button>
  );
}

const press = (name: string) =>
  userEvent.click(screen.getByRole("button", { name }));
const choose = async (name: RegExp) =>
  userEvent.click(await screen.findByRole("radio", { name }));
const shown = (pair: string) =>
  screen.queryByRole("row", { name: new RegExp(pair) });

it.each([["loading"], ["finished"]])(
  "starts a clean history when the project changes with a %s comparison open",
  async (state) => {
    let nameSecond = () => {};
    vi.spyOn(api, "fetchProject").mockImplementation((id) => {
      const project = {
        id,
        owner_id: "owner",
        code: id,
        name: id === "p1" ? "First house" : "Second house",
        status: "draft",
        created_at: "",
        updated_at: "",
      };
      return new Promise((resolve) => {
        if (id === "p1") resolve(project);
        else nameSecond = () => resolve(project);
      });
    });
    vi.spyOn(history, "fetchRevisionPage").mockImplementation(
      async (project) => ({
        project_id: project,
        runs: [revision(project, 2), revision(project, 1)],
        has_more: false,
      }),
    );
    const sent: SentPair[] = [];
    vi.spyOn(history, "fetchRevisionPair").mockImplementation(
      (project, base, target, signal) =>
        new Promise((resolve) => {
          const pair = `${project}:${base}>${target}`;
          sent.push({
            pair,
            signal,
            answer: () => resolve([snapshot(pair, 1), snapshot(pair, 2)]),
          });
        }),
    );
    const first = "p1:p1-run-1>p1-run-2";
    const second = "p2:p2-run-1>p2-run-2";
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter
          initialEntries={["/projects/p2/documents", "/projects/p1/documents"]}
          initialIndex={1}
        >
          <BrowserBack />
          <Routes>
            <Route
              path="/projects/:projectId/documents"
              element={<WorkspaceShell />}
            />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await press("ประวัติและเทียบรุ่น");
    expect(
      await within(screen.getByRole("dialog")).findByText("First house"),
    ).toBeInTheDocument();
    await choose(/รุ่นฐาน V1/);
    await choose(/รุ่นเทียบ V2/);
    await press("เปรียบเทียบ");
    expect(sent.map((row) => row.pair)).toEqual([first]);
    if (state === "finished") {
      sent[0]!.answer();
      await waitFor(() => expect(shown(first)).not.toBeNull());
    }

    // The same route stays mounted, so only the shell can start the history over.
    await press("Browser back");
    expect(screen.queryByRole("dialog")).toBeNull();
    if (state === "loading") {
      expect(sent[0]!.signal.aborted).toBe(true);
      await act(async () => sent[0]!.answer());
    }

    await press("ประวัติและเทียบรุ่น");
    const dialog = within(screen.getByRole("dialog"));
    // Until the new name arrives the header shows the new id, not the old name.
    expect(dialog.getByText("p2")).toBeInTheDocument();
    expect(dialog.queryByText("First house")).toBeNull();
    // A pending or completed project request cannot establish API readiness.
    expect(screen.queryByText(/API ready/i)).toBeNull();
    await act(async () => nameSecond());
    expect(await dialog.findByText("Second house")).toBeInTheDocument();
    expect(screen.queryByText(/API ready/i)).toBeNull();
    expect(dialog.getByText("A · รุ่นฐาน")).toBeInTheDocument();
    expect(dialog.getByText("B · รุ่นเทียบ")).toBeInTheDocument();
    expect(dialog.getByRole("button", { name: "เปรียบเทียบ" })).toBeDisabled();

    await choose(/รุ่นฐาน V1/);
    await choose(/รุ่นเทียบ V2/);
    await press("เปรียบเทียบ");
    expect(sent.map((row) => row.pair)).toEqual([first, second]);
    expect(shown(first)).toBeNull();
    sent[1]!.answer();
    await waitFor(() => expect(shown(second)).not.toBeNull());
    expect(shown(first)).toBeNull();
  },
);
