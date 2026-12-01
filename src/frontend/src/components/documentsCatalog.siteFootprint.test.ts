import { describe, expect, it } from "vitest";
import { DOCUMENTS } from "./documentsCatalog";

describe("Source-backed X3 user path", () => {
  it("exposes the existing backend site PDF through the ordinary engineer catalog", () => {
    expect(DOCUMENTS.filter((document) => document.code === "X3")).toEqual([
      {
        audience: "engineer",
        category: "CAD Set",
        code: "X3",
        description:
          "Site boundary, source footprint regions, frontage, and setbacks.",
        format: "PDF",
        title: "Site Plan PDF",
      },
    ]);
  });
});
