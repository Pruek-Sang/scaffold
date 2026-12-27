import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import * as history from "../services/runHistory";
import RunHistory from "./RunHistory";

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
