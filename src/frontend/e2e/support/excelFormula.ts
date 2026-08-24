function splitFormulaArguments(argumentsText: string): string[] | null {
  const argumentsList: string[] = [];
  let current = "";
  let depth = 0;
  for (const character of argumentsText) {
    if (character === "(") depth += 1;
    if (character === ")") depth -= 1;
    if (depth < 0) return null;
    if (character === "," && depth === 0) {
      argumentsList.push(current);
      current = "";
    } else {
      current += character;
    }
  }
  if (depth !== 0) return null;
  argumentsList.push(current);
  return argumentsList;
}

function isSupportedExcelExpression(
  formulaText: string,
  depth: number,
): boolean {
  if (depth > 8) return false;
  const formula = formulaText.trim();
  if (!formula || formula.includes("[") || formula.includes("]")) {
    return false;
  }

  const sheetName = String.raw`(?:'(?:[^']|'')+'|[A-Za-z_][A-Za-z0-9_.]*)!`;
  const cell = String.raw`\$?[A-Z]{1,3}\$?\d+`;
  const reference = String.raw`(?:${sheetName})?${cell}(?::${cell})?`;
  const operand = String.raw`(?:${reference}|\d+(?:\.\d+)?)`;

  if (new RegExp(`^${reference}$`).test(formula)) {
    return true;
  }
  if (/^\d+(?:\.\d+)?$/.test(formula)) {
    return true;
  }
  if (new RegExp(`^${operand}(?:[+\\-*/]${operand})+$`).test(formula)) {
    return true;
  }

  const functionMatch = formula.match(/^([A-Z][A-Z0-9_.]*)\((.*)\)$/s);
  const supportedFunctions = new Set(["SUM", "COUNTA", "ROUND"]);
  if (
    !functionMatch ||
    !supportedFunctions.has(functionMatch[1]) ||
    functionMatch[2].trim().length === 0
  ) {
    return false;
  }
  const argumentsList = splitFormulaArguments(functionMatch[2]);
  return (
    argumentsList !== null &&
    argumentsList.every((argument) =>
      isSupportedExcelExpression(argument, depth + 1),
    )
  );
}

export function isSupportedExcelFormula(formulaText: string): boolean {
  return isSupportedExcelExpression(formulaText, 0);
}

export function extractExcelFormulaTexts(sheetXml: string): string[] {
  const formulaElement =
    /<(?:[A-Za-z_][\w.-]*:)?f(?:\s[^>]*)?>([^<]+)<\/(?:[A-Za-z_][\w.-]*:)?f>/g;
  return [...sheetXml.matchAll(formulaElement)].map((match) => match[1]);
}
