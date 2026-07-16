import { describe, expect, it } from "vitest";

import { isSupportedExcelFormula } from "../e2e/support/excelFormula";

describe("isSupportedExcelFormula", () => {
  it.each([
    "SUM(L8:L17)",
    "COUNTA(B4:B12)",
    "G24/230",
    "'PER-ROOM-LOAD'!G18",
    "'Panel O''Brien'!$G$18",
    "metadata!A1",
  ])("accepts generated Excel formula %s", (formula) => {
    expect(isSupportedExcelFormula(formula)).toBe(true);
  });

  it.each([
    "",
    "PER-ROOM-LOAD G18",
    "'[external.xlsx]Sheet1'!A1",
    "SUM(",
    "SUM())",
    "SUM(not a formula)",
    "HYPERLINK(A1)",
    "WEBSERVICE(A1)",
    "javascript:alert(1)",
  ])("rejects malformed or external formula %s", (formula) => {
    expect(isSupportedExcelFormula(formula)).toBe(false);
  });
});
