import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import * as api from "../../../services/scaffoldApi";
import { SanitaryProductDetails } from "../SanitaryProductDetails";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const product: api.SanitaryProduct = {
  name: "โถสุขภัณฑ์สองชิ้น COTTO C13440",
  code: "SAN-PRODUCT-C13440",
  model: "C13440",
  origin: "bundled_file",
  boq_price_is_for_this_model: false,
  data: {
    values: {
      width_mm: { value: 375, unit: "mm", source: "hp", status: "PUBLISHED" },
      rear_mm: { value: 0, unit: "mm", source: null, status: "ASSUMED" },
    },
    conflicts: ["AGY gives depth 740 mm."],
    gaps: ["water inlet height"],
    reference_price: {
      amount_thb: 3190,
      source: "hp",
      read_from_copy_of: "2026-12-22",
    },
    sources: {
      hp: {
        url: "https://www.homepro.co.th/p/1093849",
        title: "C13440",
        publisher: "HomePro",
      },
    },
  },
};

it("shows the source of each size, the assumed ones and the unapproved price", async () => {
  const load = vi
    .spyOn(api, "fetchSanitaryProduct")
    .mockResolvedValue(product);
  render(<SanitaryProductDetails code={product.code} />);
  expect(await screen.findByText(product.name)).toBeTruthy();
  expect(load).toHaveBeenCalledOnce();
  expect(screen.getByRole("link", { name: "HomePro" })).toHaveProperty(
    "href",
    product.data.sources.hp!.url,
  );
  expect(screen.getByText(/เว้นหลัง 0/).textContent).toContain("ค่าสมมติ");
  expect(screen.getByText(/3,190/).textContent).toContain("ยังไม่อนุมัติ");
  expect(screen.getByText(/3,190/).textContent).toContain("รุ่นอ้างอิงเดิม");
  expect(screen.getByText(/ยังขาด/).textContent).toContain("inlet height");
});

it("tells the owner when the product cannot be loaded", async () => {
  vi.spyOn(api, "fetchSanitaryProduct").mockRejectedValue(new Error("409"));
  render(<SanitaryProductDetails code={product.code} />);
  expect((await screen.findByRole("alert")).textContent).toContain("ไม่ได้");
});
