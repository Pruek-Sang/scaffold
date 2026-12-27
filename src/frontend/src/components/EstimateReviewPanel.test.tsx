import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import * as api from "../services/scaffoldApi";
import * as catalog from "./documentsCatalog";
import { EstimateReviewPanel } from "./EstimateReviewPanel";
import { importOptions, newOption, scenario } from "../services/optionalScope";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const scope = {
  project_id: "p1",
  spec_id: "s1",
  run_id: "first",
  edition: "ab".repeat(32),
  ev: "no",
  solar: "ready",
  scopes: [
    {
      code: "YARD",
      label: "ลานเพิ่มเติม",
      unit: "ตร.ม.",
      hint: "เฉพาะลานใหม่",
    },
  ],
};

it("binds optional work to the project, spec, run and edition and rechecks scope on import", () => {
  const json = JSON.stringify(
    scenario(scope, [
      {
        ...newOption("YARD"),
        decision: "ADD",
        quantity: "2.21",
        checked: true,
        refs: "east",
        detail: "ลานฝั่งตะวันออก",
      },
    ]),
  );
  expect(importOptions(json, scope)[0]).toMatchObject({
    code: "YARD",
    quantity: "2.21",
    checked: false,
  });
  for (const key of ["run_id", "project_id", "spec_id", "edition"]) {
    expect(() => importOptions(json, { ...scope, [key]: "other" })).toThrow();
  }
});

it("keeps optional work out of read-only history and invalidates confirmation when quantity changes", async () => {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  client.setQueryData(["estimate-review", "first"], {
    run: "first",
    status: "PRELIMINARY",
    edition: scope.edition,
    prices: [],
    pending: [],
    scope: [],
    priced_count: 0,
    subtotal_thb: 0,
    included_thb: 0,
    vat_thb: 0,
    priced_total_thb: 0,
    pending_count: 0,
    scope_open_count: 0,
    optional_scope: scope,
  });
  const panel = (readOnly: boolean) => (
    <QueryClientProvider client={client}>
      <EstimateReviewPanel runId="first" readOnly={readOnly} />
    </QueryClientProvider>
  );
  const { rerender } = render(panel(true));
  const user = userEvent.setup();
  await user.click(
    screen.getByRole("button", { name: "ดูราคาและงานที่ยังไม่รวม" }),
  );
  expect(screen.queryByText(/งานเพิ่มและงานนอกบ้าน/)).toBeNull();
  rerender(panel(false));
  await user.click(screen.getByText(/งานเพิ่มและงานนอกบ้าน/));
  await user.selectOptions(
    screen.getByRole("combobox", { name: "ลานเพิ่มเติม" }),
    "ADD",
  );
  const check = screen.getByRole("checkbox") as HTMLInputElement;
  await user.click(check);
  expect(check.checked).toBe(true);
  await user.type(
    screen.getByRole("spinbutton", { name: /ปริมาณสุทธิ/ }),
    "10",
  );
  expect(check.checked).toBe(false);
  expect(
    (
      screen.getByRole("button", {
        name: "ดาวน์โหลด Excel",
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(true);
});

function confirmedReview(): api.EstimateReview {
  return {
    run: "first",
    status: "PRELIMINARY",
    edition: scope.edition,
    prices: [],
    pending: [],
    scope: [],
    priced_count: 0,
    subtotal_thb: 0,
    included_thb: 0,
    vat_thb: 0,
    priced_total_thb: 0,
    pending_count: 0,
    scope_open_count: 0,
    optional_scope: scope,
  } as unknown as api.EstimateReview;
}

/** Opens the panel, expands the optional-work form and enters an unsent value. */
async function enterOptionalDraft(user: ReturnType<typeof userEvent.setup>) {
  await user.click(
    screen.getByRole("button", { name: "ดูราคาและงานที่ยังไม่รวม" }),
  );
  await user.click(await screen.findByText(/งานเพิ่มและงานนอกบ้าน/));
  await user.selectOptions(
    screen.getByRole("combobox", { name: "ลานเพิ่มเติม" }),
    "ADD",
  );
  await user.type(screen.getByLabelText("รหัสงานหรือตำแหน่ง"), "east");
}

it("holds the optional-work draft locked through a temporary estimate read failure", async () => {
  const read = vi
    .spyOn(api, "fetchEstimateReview")
    .mockResolvedValue(confirmedReview());
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 0 } },
  });
  render(
    <QueryClientProvider client={client}>
      <EstimateReviewPanel runId="first" />
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  await enterOptionalDraft(user);

  // Reading the SAME estimate fails for a moment.
  read.mockRejectedValueOnce(new TypeError("Failed to fetch"));
  await act(async () => {
    await client.invalidateQueries({ queryKey: ["estimate-review", "first"] });
  });

  // The unsent value stays, but nothing in the form can be changed or sent.
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("อ่านข้อมูลราคาไม่ได้");
  const refs = () =>
    screen.getByLabelText("รหัสงานหรือตำแหน่ง") as HTMLInputElement;
  expect(refs().value).toBe("east");
  for (const control of [
    refs(),
    screen.getByRole("combobox", { name: "ลานเพิ่มเติม" }),
    screen.getByRole("button", { name: "เทียบยอดกับ BOQ" }),
    screen.getByRole("button", { name: "บันทึก JSON" }),
  ]) {
    expect(control).toBeDisabled();
  }

  // Confirming the same run again unlocks the form with the value intact.
  await user.click(within(alert).getByRole("button", { name: "ลองอีกครั้ง" }));
  await waitFor(() => expect(refs()).toBeEnabled());
  expect(refs().value).toBe("east");
});

it("drops the optional-work draft when the estimate read is refused", async () => {
  const read = vi
    .spyOn(api, "fetchEstimateReview")
    .mockResolvedValue(confirmedReview());
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 0 } },
  });
  render(
    <QueryClientProvider client={client}>
      <EstimateReviewPanel runId="first" />
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  await enterOptionalDraft(user);

  read.mockRejectedValueOnce(new api.ApiError("forbidden", 403));
  await act(async () => {
    await client.invalidateQueries({ queryKey: ["estimate-review", "first"] });
  });

  // A refusal is not a lost connection: the form is removed, not held.
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("อ่านข้อมูลราคาไม่ได้");
  expect(screen.queryByRole("combobox", { name: "ลานเพิ่มเติม" })).toBeNull();

  // The next good read starts the form empty, so the old draft cannot return.
  await user.click(within(alert).getByRole("button", { name: "ลองอีกครั้ง" }));
  await user.click(await screen.findByText(/งานเพิ่มและงานนอกบ้าน/));
  const decision = screen.getByRole("combobox", {
    name: "ลานเพิ่มเติม",
  }) as HTMLSelectElement;
  expect(decision.value).toBe("PENDING");
  expect(screen.queryByLabelText("รหัสงานหรือตำแหน่ง")).toBeNull();
});

function optionalEditor() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  client.setQueryData(["estimate-review", "first"], confirmedReview());
  client.setQueryData(["estimate-review", "second"], {
    ...confirmedReview(),
    run: "second",
    optional_scope: { ...scope, run_id: "second" },
  });
  const panel = (runId: string, held = false) => (
    <QueryClientProvider client={client}>
      <EstimateReviewPanel runId={runId} readOnly={held} draftsHeld={held} />
    </QueryClientProvider>
  );
  const { rerender } = render(panel("first"));
  return {
    client,
    show: (runId: string, held = false) => rerender(panel(runId, held)),
    user: userEvent.setup(),
  };
}

it.each(["project_id", "spec_id", "edition"])(
  "starts a fresh optional draft when only %s changes",
  async (field) => {
    const { client, user } = optionalEditor();
    await enterOptionalDraft(user);
    const next = { ...scope, [field]: "cd".repeat(32) };
    act(() => {
      client.setQueryData(["estimate-review", "first"], {
        ...confirmedReview(),
        edition: next.edition,
        optional_scope: next,
      });
    });
    await waitFor(() =>
      expect(screen.queryByLabelText("รหัสงานหรือตำแหน่ง")).toBeNull(),
    );
    await user.click(screen.getByText(/งานเพิ่มและงานนอกบ้าน/));
    expect(screen.getByRole("combobox", { name: "ลานเพิ่มเติม" })).toHaveValue(
      "PENDING",
    );
  },
);

describe.each(["JSON", "review", "Excel"])("optional %s", (operation) => {
  async function start(fails: boolean) {
    const { client, show, user } = optionalEditor();
    await enterOptionalDraft(user);
    let release!: () => void;
    const pending = new Promise<void>((resolve) => {
      release = resolve;
    });
    const wait = vi.fn(async () => {
      await pending;
      if (fails) throw new Error("V1 request failed");
    });
    const row = {
      ...newOption("YARD"),
      decision: "ADD" as const,
      refs: "east",
    };
    const workbook = {
      filename: "BOQ-optional-first.xlsx",
      blob: new Blob(["V1"]),
      contentType:
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    };
    const save = vi
      .spyOn(catalog, "downloadBlob")
      .mockImplementation(() => undefined);
    vi.spyOn(api, "downloadOptionalBoq").mockImplementation(async () => {
      await wait();
      return workbook;
    });
    vi.spyOn(api, "apiRequest").mockImplementation(async () => {
      if (operation === "review") await wait();
      return {
        ...scenario(scope, [row]),
        rows: [{ ...row, amount_thb: 100, reason: "V1 only" }],
        status: "PROVISIONAL",
        payable: false,
        base_total_thb: 1000,
        additional_before_vat_thb: 100,
        additional_vat_thb: 7,
        combined_total_thb: 1107,
      };
    });
    if (operation === "JSON") {
      const file = new File([], "first.json", { type: "application/json" });
      Object.defineProperty(file, "text", {
        value: async () => {
          await wait();
          return JSON.stringify(
            scenario(scope, [{ ...row, refs: "imported" }]),
          );
        },
      });
      const input = document.querySelector('input[type="file"]');
      if (!input) throw new Error("Missing optional JSON input");
      fireEvent.change(input, { target: { files: [file] } });
    } else {
      await user.click(screen.getByRole("button", { name: "เทียบยอดกับ BOQ" }));
      if (operation === "Excel") {
        await screen.findByText("1,107.00 บาท");
        await user.click(
          screen.getByRole("button", { name: "ดาวน์โหลด Excel" }),
        );
      }
    }
    await waitFor(() => expect(wait).toHaveBeenCalledTimes(1));
    const request = client.getMutationCache().getAll().at(-1);
    expect(request?.state.status).toBe("pending");
    async function settle() {
      release();
      await waitFor(() =>
        expect(request?.state.status).toBe(fails ? "error" : "success"),
      );
    }
    return { show, user, settle, save, workbook };
  }

  it("applies the result while V1 remains confirmed", async () => {
    const { settle, save, workbook } = await start(false);
    await settle();
    if (operation === "JSON") {
      expect(await screen.findByDisplayValue("imported")).toBeEnabled();
      expect(screen.getByText(/เปิดข้อมูลแล้ว/)).toBeVisible();
    } else if (operation === "review") {
      expect(await screen.findByText("1,107.00 บาท")).toBeVisible();
    } else {
      expect(save).toHaveBeenCalledWith(workbook.blob, workbook.filename);
    }
  });

  describe.each([false, true])("late V1 failure = %s", (fails) => {
    it.each(["V2", "V2 then V1", "temporary lock then V1"])(
      "ignores the response after %s",
      async (transition) => {
        const { show, user, settle, save } = await start(fails);
        const held = transition === "temporary lock then V1";
        if (held) {
          show("first", true);
          expect(screen.getByLabelText("รหัสงานหรือตำแหน่ง")).toBeDisabled();
          show("first");
        } else {
          show("second");
          if (transition === "V2 then V1") show("first");
          await user.click(screen.getByText(/งานเพิ่มและงานนอกบ้าน/));
          const select = screen.getByRole("combobox", { name: "ลานเพิ่มเติม" });
          expect(select).toHaveValue("PENDING");
          await user.selectOptions(select, "ADD");
          await user.type(screen.getByLabelText("รหัสงานหรือตำแหน่ง"), "west");
        }
        await settle();
        expect(screen.getByLabelText("รหัสงานหรือตำแหน่ง")).toHaveValue(
          held ? "east" : "west",
        );
        expect(screen.getByLabelText("รหัสงานหรือตำแหน่ง")).toBeEnabled();
        expect(screen.queryByRole("status")).toBeNull();
        expect(screen.queryByRole("alert")).toBeNull();
        expect(screen.queryByText(/V1 only/)).toBeNull();
        expect(
          screen.getByRole("button", { name: "ดาวน์โหลด Excel" }),
        ).toBeDisabled();
        expect(save).not.toHaveBeenCalled();
      },
    );
  });
});

function setup(
  status = "PRELIMINARY",
  run = "first",
  showSheet = false,
  region?: string | null,
  withPublic = false,
  budgetRun?: string,
  unmatched: string[] = [],
) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  client.setQueryData(["estimate-review", "first"], {
    run,
    status,
    edition: "ab".repeat(32),
    priced_count: 1,
    boq_budget: budgetRun
      ? {
          run: budgetRun,
          payable: false,
          status: unmatched.length ? "INCOMPLETE" : "PROVISIONAL",
          project_total_thb: 207,
          subtotal_thb: 415,
          vat_thb: 29.05,
          budget_total_thb: 651.05,
          unmatched,
          items: [
            {
              ref: "ceiling.1",
              code: "ARCH-CEIL-GYP9",
              name: "ฝ้า 9 มม.",
              quantity: 1,
              unit: "m2",
              unit_price_thb: 415,
              total_price_thb: 415,
              source: "Q2",
              version: "Q2",
              basis: "พื้นที่ฝ้าสุทธิ",
              vat_basis: "VAT_EXCLUDED",
            },
          ],
        }
      : undefined,
    pending_count: 2,
    draft_region: region,
    public_comparison: withPublic
      ? {
          origin: "database",
          status: "REFERENCE_ONLY",
          version: "test-book",
          rates: {
            A5012: {
              name: "DB12",
              price: 23200,
              unit: "ตัน",
              material: 19300,
              labor: 3900,
              basis: "MATERIAL_AND_LABOR",
              vat: "รอตรวจ VAT",
              source: "สพฐ.",
              date: "2026-10-26",
              note: "น้ำหนักสุทธิ",
              url: "https://pattani2.go.th/web/download/1465/1794987528.pdf#page=13",
            },
          },
          matches: { rebar: ["A5012"] },
        }
      : undefined,
    supplemental_references:
      region === "south"
        ? {
            rebar: {
              status: "REFERENCE_ONLY",
              code: "DB12",
              amount: 51.24,
              unit: "kg",
              source: "ตัวอย่างในพื้นที่",
              edition: "TEST-v1",
              note: "เทียบเฉพาะพื้นที่",
            },
            wrong: {
              amount: 999,
              unit: "kg",
              status: "REFERENCE_ONLY",
              edition: "TEST-v1",
              code: "OTHER",
            },
          }
        : undefined,
    scope_open_count: 1,
    subtotal_thb: 200,
    included_thb: 100,
    vat_thb: 7,
    priced_total_thb: 207,
    pending: [
      {
        ref: "rebar",
        name: "DB12",
        quantity: 1.5,
        unit: "kg",
        status: "UNPRICED",
        amount: null,
        comparison: {
          edition: "TEST",
          source: "ทดสอบ",
          amount: 51.24,
          unit: "กก.",
          material: 30.56,
          labour: 3.6,
          limit: "SD40",
        },
      },
      {
        ref: "boq.breaker.001",
        regional_reference:
          region === undefined
            ? undefined
            : {
                status: "PRELIMINARY",
                code: "ELEC-RCBO-DIN",
                source: "บัญชีร่างทดสอบ",
                note: "ตรวจรุ่นตู้",
                totals: {
                  central_bkk: 2050,
                  north: 2060,
                  northeast: 2044,
                  east: 2033,
                  west: 2140,
                  south: 2200,
                },
              },
        name: "เบรกเกอร์ C-01",
        status: "UNPRICED",
        amount: null,
        quantity: 1,
        unit: "each",
      },
    ],
    scope: [
      ...(showSheet
        ? [
            {
              ref: "soffit.r1",
              name: "ฝ้าชายคา",
              quantity: 21.7,
              unit_label: "ตร.ม.",
              status: "REVIEW",
              amount: null,
              comparison: {
                edition: "TEST",
                source: "SCG HOME",
                url: "https://www.scghome.com/",
                quantity: 31,
                amount: 1798,
                unit: "แผ่น",
                material: 58,
                labour: null,
                limit: "เฉพาะวัสดุ",
              },
            },
          ]
        : []),
      {
        ref: "GB-01:3",
        name: "แบบหล่อคานคอดิน GB-01",
        quantity: 1.75,
        unit_label: "ตร.ม.",
        amount: null,
        status: "INCLUDED",
      },
      {
        ref: "W1",
        name: "ผนังก่อ",
        status: "UNMEASURED",
        reason: "รอตรวจชนิดผนัง",
      },
    ],
    prices: [
      {
        ref: "r",
        name: "สายไฟ",
        quantity: 2,
        rate: 100,
        amount: 200,
        status: "PROVISIONAL",
        unit: "m",
        supplier: "ราคากลาง",
      },
    ],
  });
  client.setQueryData(["estimate-review", "other"], {
    run: "other",
    status: "INCOMPLETE",
    edition: "cd".repeat(32),
    pending: [],
    scope: [],
    prices: [],
  });
  const panel = (id: string) => (
    <QueryClientProvider client={client}>
      <EstimateReviewPanel runId={id} />
    </QueryClientProvider>
  );
  const { rerender } = render(panel("first"));
  return () => rerender(panel("other"));
}

it("keeps the net area separate from sheet counts and never prints missing labour as zero", async () => {
  setup("PRELIMINARY", "first", true);
  const user = userEvent.setup();
  await user.click(
    screen.getByRole("button", { name: "ดูราคาและงานที่ยังไม่รวม" }),
  );
  await user.click(screen.getByText(/ขอบเขตและข้อยกเว้น · 3/));
  expect(screen.getByText("21.7 ตร.ม.")).toBeTruthy();
  expect(
    screen.getByText(/31 แผ่น · วัสดุ 58.00 บาท\/แผ่น · ไม่รวมค่าแรง/),
  ).toBeTruthy();
  expect(
    screen.getByRole("link", { name: "SCG HOME" }).getAttribute("href"),
  ).toBe("https://www.scghome.com/");
  expect(screen.queryByText(/ค่าแรง 0\.00/)).toBeNull();
  expect(screen.getByText("207.00 บาท")).toBeTruthy();
});

it("separates the held and unmeasured rows, price basis and additional VAT by run", async () => {
  const changeRun = setup();
  const user = userEvent.setup();
  expect(screen.queryByText("207.00 บาท")).toBeNull();
  await user.click(
    screen.getByRole("button", { name: "ดูราคาและงานที่ยังไม่รวม" }),
  );
  expect(screen.getByText("207.00 บาท")).toBeTruthy();
  expect(screen.getByText(/ABABABABABABABAB/)).toBeTruthy();
  expect(screen.getByText(/ภาษีเพิ่ม 7.00/)).toBeTruthy();
  for (const title of [
    /งานรอราคา · 2/,
    /ขอบเขตและข้อยกเว้น · 2/,
    /รายการที่มีราคา · 1/,
  ]) {
    await user.click(screen.getByText(title));
  }
  expect(screen.getByText("เบรกเกอร์ C-01")).toBeTruthy();
  expect(screen.getByText(/ราคาเทียบย้อนหลัง 51.24 บาท/)).toBeTruthy();
  expect(screen.getByText("207.00 บาท")).toBeTruthy();
  expect(screen.queryByText("boq.breaker.001")).toBeNull();
  expect(screen.getByText("รอตรวจชนิดผนัง")).toBeTruthy();
  expect(screen.getByText("รวมในแถวราคาแล้ว")).toBeTruthy();
  expect(screen.getByText("1.75 ตร.ม.")).toBeTruthy();
  expect(screen.getByText(/จุดที่ต้องตรวจนอกยอด 1 จุด/)).toBeTruthy();
  expect(screen.getByText(/ราคากลาง/)).toBeTruthy();
  changeRun();
  expect(screen.queryByText("207.00 บาท")).toBeNull();
  expect(screen.queryByText("เบรกเกอร์ C-01")).toBeNull();
  expect(screen.getByRole("alert")).toBeTruthy();
});

it("hides totals and reports a response belonging to another run", async () => {
  setup("PRELIMINARY", "other");
  await userEvent.setup().click(screen.getByRole("button"));
  expect(screen.queryByText("207.00 บาท")).toBeNull();
  expect(screen.getByRole("alert").textContent).toContain("คนละรอบ");
});

it.each([
  ["central_bkk", "ภาคกลางและกรุงเทพฯ · ไม่รวมในยอด2,050.00"],
  [null, "6 ภาค · ไม่รวมในยอด2,033.00–2,200.00"],
])(
  "shows the bound draft rate separately from priced work for %s",
  async (region, label) => {
    setup("PRELIMINARY", "first", false, region);
    await userEvent.setup().click(screen.getByRole("button"));
    expect(screen.getByText(/มีราคาเทียบ 1 จาก 2 รายการ/)).toBeTruthy();
    expect(screen.getByText(/บัญชีร่างทดสอบ/).textContent).toContain(label);
    expect(screen.getByText("207.00 บาท")).toBeTruthy();
  },
);

it.each([
  ["INCOMPLETE", "north"],
  ["PRELIMINARY", "unknown"],
])("does not infer a rate for %s %s", async (status, region) => {
  setup(status, "first", false, region);
  await userEvent.setup().click(screen.getByRole("button"));
  expect(screen.queryByText(/บัญชีร่างทดสอบ/)).toBeNull();
});

it("keeps local comparisons bound to their own row and out of the payable amount", async () => {
  setup("PRELIMINARY", "first", false, "south");
  await userEvent.setup().click(screen.getByRole("button"));
  expect(screen.getByText(/มีราคาเทียบ 2 จาก 2 รายการ/)).toBeTruthy();
  expect(screen.getByText(/ตัวอย่างในพื้นที่/).textContent).toContain(
    "51.24 บาท",
  );
  expect(screen.queryByText(/999.00/)).toBeNull();
  expect(screen.getByText("207.00 บาท")).toBeTruthy();
});

it("keeps public unit rates searchable and separate from the issued amount", async () => {
  const user = userEvent.setup();
  const switchRun = setup("PRELIMINARY", "first", false, undefined, true);
  await user.click(screen.getByRole("button"));
  await user.click(screen.getByText(/ราคาเทียบภาครัฐ · 1 อัตรา/));
  const filter = screen.getByRole("searchbox");
  await user.type(filter, "missing");
  expect(screen.getByRole("status").textContent).toContain("พบ 0 อัตรา");
  await user.clear(filter);
  await user.type(filter, "a5012");
  expect(screen.getByRole("status").textContent).toContain("พบ 1 อัตรา");
  expect(screen.getAllByText(/23,200.00 บาท\/ตัน/).length).toBeGreaterThan(0);
  expect(screen.getByText("207.00 บาท")).toBeTruthy();
  switchRun();
  expect(screen.queryByText(/ราคาเทียบภาครัฐ · 1 อัตรา/)).toBeNull();
});

it("shows the budget and its sources for the same run only", async () => {
  setup("PRELIMINARY", "first", false, undefined, false, "first");
  const user = userEvent.setup();
  await user.click(
    screen.getByRole("button", { name: "ดูราคาและงานที่ยังไม่รวม" }),
  );
  expect(screen.getByText("651.05 บาท")).toBeTruthy();
  await user.click(screen.getByText(/งานประมาณเพิ่มและค่าเผื่อ · 1/));
  expect(screen.getByText("ARCH-CEIL-GYP9")).toBeTruthy();
  expect(screen.getByText("พื้นที่ฝ้าสุทธิ")).toBeTruthy();
  cleanup();
  setup("PRELIMINARY", "first", false, undefined, false, "second");
  await user.click(
    screen.getByRole("button", { name: "ดูราคาและงานที่ยังไม่รวม" }),
  );
  expect(screen.queryByText("651.05 บาท")).toBeNull();
});

it.each<[string[], string, RegExp | null]>([
  [[], "งบประมาณเบื้องต้นรวมภาษี · PROVISIONAL", null],
  [
    ["door.1", "door.2"],
    "ยอดเฉพาะส่วนที่มีอัตรารวมภาษี · INCOMPLETE",
    /ยังขาดราคา 2 รายการ/,
  ],
])(
  "names the budget by whether every row has a rate: %j",
  async (unmatched, heading, warning) => {
    setup("PRELIMINARY", "first", false, undefined, false, "first", unmatched);
    await userEvent.setup().click(screen.getByRole("button"));
    expect(
      screen.getByText(/รวมภาษี · (PROVISIONAL|INCOMPLETE)/).textContent,
    ).toBe(heading);
    if (warning) {
      expect(screen.getByRole("alert").textContent).toMatch(warning);
    } else {
      expect(screen.queryByRole("alert")).toBeNull();
    }
  },
);
