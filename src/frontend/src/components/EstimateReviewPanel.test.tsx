import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it } from "vitest";
import { EstimateReviewPanel } from "./EstimateReviewPanel";

afterEach(cleanup);

function setup(status = "PRELIMINARY", run = "first") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  client.setQueryData(["estimate-review", "first"], {
    run,
    status,
    edition: "ab".repeat(32),
    priced_count: 1,
    pending_count: 2,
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
        name: "เบรกเกอร์ C-01",
        status: "UNPRICED",
        amount: null,
        quantity: 1,
        unit: "each",
      },
    ],
    scope: [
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
