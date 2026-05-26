#!/usr/bin/env node

/**
 * assert_playwright_junit_no_skips.js
 *
 * Contract: SCAFFOLD_VISUAL_LIVE_GATE.md — JUnit no-skip guard.
 *
 * Reads a Playwright JUnit XML file and verifies:
 *   1. File exists and is readable.
 *   2. Total tests > 0 (no all-skipped evasion).
 *   3. Skipped count === 0 (no skipped tests).
 *   4. Reports pass/fail summary.
 *
 * Usage: node assert_playwright_junit_no_skips.js <path-to-junit-xml>
 *
 * Exit codes:
 *   0 — PASS (file valid, tests > 0, skipped === 0)
 *   1 — FAIL (file missing, tests === 0, or skipped > 0)
 */

const fs = require("node:fs");
const path = require("node:path");

function main() {
  const xmlPath = process.argv[2];

  if (!xmlPath) {
    console.error("::error::Usage: node assert_playwright_junit_no_skips.js <path-to-junit-xml>");
    process.exit(1);
  }

  // 1. File must exist
  if (!fs.existsSync(xmlPath)) {
    console.error(`::error::JUnit XML file not found: ${xmlPath}`);
    process.exit(1);
  }

  // 2. Read and parse
  const xml = fs.readFileSync(xmlPath, "utf-8").trim();
  if (!xml) {
    console.error(`::error::JUnit XML file is empty: ${xmlPath}`);
    process.exit(1);
  }

  // 3. Extract testsuite attributes using simple regex (stdlib only, no DOM parser needed)
  const testSuiteMatch = xml.match(/<testsuite[^>]*tests\s*=\s*["'](\d+)["'][^>]*skipped\s*=\s*["'](\d+)["'][^>]*failures\s*=\s*["'](\d+)["'][^>]*>/i);

  // Fallback: parse attributes in any order
  let tests = 0;
  let skipped = 0;
  let failures = 0;

  if (testSuiteMatch) {
    tests = parseInt(testSuiteMatch[1], 10);
    skipped = parseInt(testSuiteMatch[2], 10);
    failures = parseInt(testSuiteMatch[3], 10);
  } else {
    // Fallback: extract each attribute independently
    const testsAttr = xml.match(/<testsuite[^>]*\stests\s*=\s*["'](\d+)["']/i);
    const skippedAttr = xml.match(/<testsuite[^>]*\sskipped\s*=\s*["'](\d+)["']/i);
    const failuresAttr = xml.match(/<testsuite[^>]*\sfailures\s*=\s*["'](\d+)["']/i);

    tests = testsAttr ? parseInt(testsAttr[1], 10) : 0;
    skipped = skippedAttr ? parseInt(skippedAttr[1], 10) : 0;
    failures = failuresAttr ? parseInt(failuresAttr[1], 10) : 0;
  }

  console.log(`\n=== JUnit No-Skip Guard ===`);
  console.log(`File: ${path.basename(xmlPath)}`);
  console.log(`Tests:   ${tests}`);
  console.log(`Skipped: ${skipped}`);
  console.log(`Failures: ${failures}`);
  console.log(`===========================\n`);

  // 4. Validate
  let exitCode = 0;

  if (tests === 0) {
    console.error("::error::JUnit XML reports 0 tests — all-skipped evasion detected.");
    exitCode = 1;
  }

  if (skipped > 0) {
    console.error(`::error::JUnit XML reports ${skipped} skipped test(s) — skips are not allowed in visual gate.`);
    exitCode = 1;
  }

  if (failures > 0) {
    console.error(`::error::JUnit XML reports ${failures} failure(s).`);
    exitCode = 1;
  }

  if (exitCode === 0) {
    console.log("[PASS] JUnit no-skip guard passed.");
  }

  process.exit(exitCode);
}

main();
