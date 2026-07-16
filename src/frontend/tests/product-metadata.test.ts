import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

const indexHtml = readFileSync(resolve(process.cwd(), "index.html"), "utf8");

describe("production document metadata", () => {
  it("identifies the deployed product as a BIM workspace, not a mockup", () => {
    expect(indexHtml).toContain(
      "<title>SCAFFOLD | Residential BIM Workspace</title>",
    );
    expect(indexHtml).toContain("SCAFFOLD residential BIM workspace");
    expect(indexHtml.toLowerCase()).not.toContain("mockup");
  });
});
