import { describe, expect, it } from "vitest";

import {
  extractExcelFormulaTexts,
  isSupportedExcelFormula,
} from "../e2e/support/excelFormula";

describe("isSupportedExcelFormula", () => {
  it.each([
    "SUM(L8:L17)",
    "COUNTA(B4:B12)",
    "ROUND(E11*G11,2)",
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

  it("extracts default and namespaced OOXML formula elements", () => {
    const xml = [
      '<c r="H11"><f>SUM(H1:H10)</f><v>100</v></c>',
      '<s:c r="H12"><s:f>ROUND(E12*G12,2)</s:f><s:v>20</s:v></s:c>',
    ].join("");

    expect(extractExcelFormulaTexts(xml)).toEqual([
      "SUM(H1:H10)",
      "ROUND(E12*G12,2)",
    ]);
  });
});
