import base from "./playwright.report-source.config";

// One house takes two whole recalculations and the documents of each version.
export default {
  ...base,
  testMatch: "room-swap.e2e.ts",
  timeout: 1_200_000,
  outputDir: "test-results/room-swap",
  reporter: [["list"], ["junit", { outputFile: "test-results/room-swap.xml" }]],
} satisfies typeof base;
