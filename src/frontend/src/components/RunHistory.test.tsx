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
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import * as history from "../services/runHistory";
import RunHistory from "./RunHistory";
import { readableReference } from "./revisionLabels";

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

const price = (ref: string, quantity: number, amount: number) => ({
  ref,
  name: "Work",
  discipline: "architecture",
  unit: "m2",
  quantity,
  rate: 100,
  amount,
  status: "VERIFIED",
  vat_basis: "VAT_EXCLUDED",
});

function snapshot(x: number, prices: object[], pending: object[]) {
  return {
    plan: {
      floors: [
        {
          floor_number: 1,
          floor_name: "Floor 1",
          rooms: [
            {
              room_code: "R1",
              name: "Living",
              x,
              y: 0,
              width: 4,
              length: 5,
              room_type: "living",
              area_m2: 20,
              source_status: "ready",
            },
          ],
        },
      ],
    },
    review: { status: "PRELIMINARY", prices, pending, scope: [] },
  } as unknown as history.RevisionSnapshot;
}

it("keeps marks and human names while shortening generated references", () => {
  expect(
    readableReference(
      "ฝ้า FL1 · boq.ceiling.2bf2090a-4832-5174-96c0-2c6d4daf512d",
    ),
  ).toBe("ฝ้า FL1 · boq.ceiling.2bf2090a");
  expect(
    readableReference("บ้าน A-01 TEST-529c23e841f64f66a24b2ba73277454b"),
  ).toBe("บ้าน A-01 TEST-529c23e8");
  expect(readableReference(undefined)).toBe("—");
  expect(readableReference(null)).toBe("—");
  expect(readableReference("SW-C-02-4 · 20 kN · 1234567890")).toBe(
    "SW-C-02-4 · 20 kN · 1234567890",
  );
});

it("prints a dash where no price difference can be worked out", async () => {
  const run = (version: number): history.Revision => ({
    id: `run-${version}`,
    project_id: "p1",
    spec_id: `spec-${version}`,
    version,
    status: "completed",
    created_at: "2026-12-01T00:00:00Z",
    draft_status: null,
    is_current: version === 2,
  });
  vi.spyOn(history, "fetchRevisionPage").mockResolvedValue({
    project_id: "p1",
    runs: [run(2), run(1)],
    has_more: false,
  });
  const unpriced = {
    ...price("roof.1", 10, 0),
    rate: null,
    amount: null,
    status: "UNPRICED",
    vat_basis: null,
  };
  vi.spyOn(history, "fetchRevisionPair").mockResolvedValue([
    snapshot(
      0,
      [
        price("wall.1", 10, 1000),
        price("door.1", 1, 500),
        price("roof.1", 10, 1000),
      ],
      [],
    ),
    snapshot(
      1,
      [price("wall.1", 10, 1200), price("door.1", 2, 500)],
      [unpriced],
    ),
  ]);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <RunHistory projectId="p1" projectName="House" page="documents" />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await userEvent.click(
    screen.getByRole("button", { name: "ประวัติและเทียบรุ่น" }),
  );
  await userEvent.click(
    await screen.findByRole("radio", { name: /รุ่นฐาน V1/ }),
  );
  await userEvent.click(screen.getByRole("radio", { name: /รุ่นเทียบ V2/ }));
  await userEvent.click(screen.getByRole("button", { name: "เปรียบเทียบ" }));

  await screen.findByRole("region", { name: "วัสดุและราคา" });
  const difference = (ref: RegExp) =>
    within(screen.getByRole("row", { name: ref }))
      .getAllByRole("cell")
      .at(-1);
  expect(difference(/wall\.1/)).toHaveTextContent(/\+.*200\.00/);
  // A known difference of zero is not an unknown one.
  expect(difference(/door\.1/)).toHaveTextContent(/0\.00/);
  expect(difference(/door\.1/)).not.toHaveTextContent("—");
  expect(difference(/roof\.1/)).toHaveTextContent("—");
  // A room has no price, so there is no difference to report.
  expect(difference(/L1 · R1/)).not.toHaveTextContent("—");
});

/** Two pages of history per project, and comparisons that wait for the test to answer. */
function openHistory() {
  const revision = (project: string, version: number): history.Revision => ({
    id: `${project}-run-${version}`,
    project_id: project,
    spec_id: `${project}-spec-${version}`,
    version,
    status: "completed",
    created_at: "2026-12-01T00:00:00Z",
    draft_status: null,
    is_current: version === 4,
  });
  vi.spyOn(history, "fetchRevisionPage").mockImplementation(
    async (project, _signal, options) => {
      const first = "page" in options && options.page === 0;
      return {
        project_id: project,
        runs: (first ? [4, 3] : [2, 1]).map((v) => revision(project, v)),
        has_more: first,
      };
    },
  );
  const sent: { pair: string; signal: AbortSignal; answer: () => void }[] = [];
  vi.spyOn(history, "fetchRevisionPair").mockImplementation(
    (project, base, target, signal) =>
      new Promise((resolve) => {
        // The only line that differs names the pair it belongs to.
        const pair = `${base}>${target}`;
        const side = (quantity: number) =>
          snapshot(0, [price(pair, quantity, quantity * 100)], []);
        expect([base, target].every((id) => id.startsWith(project))).toBe(true);
        sent.push({
          pair,
          signal,
          answer: () => resolve([side(1), side(2)]),
        });
      }),
  );
  const client = new QueryClient();
  // The workspace gives the history this key, so another project starts a new one.
  const page = (projectId: string, projectName: string) => (
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <RunHistory
          key={JSON.stringify([projectId, "documents", ""])}
          projectId={projectId}
          projectName={projectName}
          page="documents"
        />
      </MemoryRouter>
    </QueryClientProvider>
  );
  const press = (name: string) =>
    userEvent.click(screen.getByRole("button", { name }));
  return {
    sent,
    page,
    press,
    choose: async (side: string, version: number) =>
      userEvent.click(
        await screen.findByRole("radio", {
          name: new RegExp(`${side} V${version} `),
        }),
      ),
  };
}

const shown = (pair: string) =>
  screen.queryByRole("row", { name: new RegExp(pair) });
const settle = () =>
  act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });

it("shows only the pair chosen last, across history pages", async () => {
  const { sent, page, press, choose } = openHistory();
  render(page("p1", "First house"));
  await press("ประวัติและเทียบรุ่น");
  await choose("รุ่นฐาน", 3);
  await choose("รุ่นเทียบ", 4);
  await press("เปรียบเทียบ");
  expect(await screen.findByText(/กำลังตรวจรหัสรุ่น/)).toBeInTheDocument();

  // Leave while the first pair is loading, and take the base from another page.
  await press("กลับไปเลือกรุ่น");
  expect(sent[0]!.signal.aborted).toBe(true);
  await press("หน้าถัดไป");
  await choose("รุ่นฐาน", 1);
  expect(screen.queryByRole("radio", { name: /V3 / })).toBeNull();
  await press("เปรียบเทียบ");
  expect(sent.map((row) => row.pair)).toEqual([
    "p1-run-3>p1-run-4",
    "p1-run-1>p1-run-4",
  ]);
  sent[0]!.answer();
  await settle();
  expect(shown("p1-run-3>p1-run-4")).toBeNull();
  expect(screen.getByText(/กำลังตรวจรหัสรุ่น/)).toBeInTheDocument();
  sent[1]!.answer();
  await waitFor(() => expect(shown("p1-run-1>p1-run-4")).not.toBeNull());
  expect(screen.getByTitle("p1-run-1")).toHaveTextContent("A · V1");

  // A finished pair must not stand in for the next one while that one loads.
  await press("กลับไปเลือกรุ่น");
  await choose("รุ่นเทียบ", 2);
  await press("เปรียบเทียบ");
  expect(shown("p1-run-1>p1-run-4")).toBeNull();
  expect(screen.getByText(/กำลังตรวจรหัสรุ่น/)).toBeInTheDocument();
  expect(screen.getByTitle("p1-run-2")).toHaveTextContent("B · V2");
  sent[2]!.answer();
  await waitFor(() => expect(shown("p1-run-1>p1-run-2")).not.toBeNull());
  expect(shown("p1-run-1>p1-run-4")).toBeNull();
});

it.each([["loading"], ["finished"]])(
  "takes nothing from a %s comparison into another project",
  async (state) => {
    const { sent, page, press, choose } = openHistory();
    const { rerender } = render(page("p1", "First house"));
    await press("ประวัติและเทียบรุ่น");
    await choose("รุ่นฐาน", 3);
    await choose("รุ่นเทียบ", 4);
    await press("เปรียบเทียบ");
    if (state === "finished") {
      sent[0]!.answer();
      await waitFor(() => expect(shown("p1-run-3>p1-run-4")).not.toBeNull());
    }

    rerender(page("p2", "Second house"));
    expect(screen.queryByRole("dialog")).toBeNull();
    if (state === "loading") {
      expect(sent[0]!.signal.aborted).toBe(true);
      sent[0]!.answer();
    }
    await settle();
    await press("ประวัติและเทียบรุ่น");
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByText("Second house")).toBeInTheDocument();
    expect(dialog.queryByText("First house")).toBeNull();
    expect(dialog.getByText("A · รุ่นฐาน")).toBeInTheDocument();
    expect(dialog.getByText("B · รุ่นเทียบ")).toBeInTheDocument();
    expect(dialog.getByRole("button", { name: "เปรียบเทียบ" })).toBeDisabled();

    // The same version numbers now mean the runs of the second project.
    await choose("รุ่นฐาน", 3);
    await choose("รุ่นเทียบ", 4);
    await press("เปรียบเทียบ");
    expect(sent[1]!.pair).toBe("p2-run-3>p2-run-4");
    expect(shown("p1-run-3>p1-run-4")).toBeNull();
    sent[1]!.answer();
    await waitFor(() => expect(shown("p2-run-3>p2-run-4")).not.toBeNull());
    expect(shown("p1-run-3>p1-run-4")).toBeNull();
  },
);
