#!/usr/bin/env node

/**
 * Guard for Phase 25 LOD Adjust post-deploy evidence.
 *
 * Verifies that Playwright JUnit contains the real LOD Adjust live E2E test
 * and that the test emitted a machine-readable proof JSON after observing the
 * deployed /revise endpoint. This blocks "10 passed" from becoming the only
 * release evidence.
 */

const fs = require("node:fs");
const path = require("node:path");

const EXPECTED_TEST =
  "Phase 25: LOD 200-300 parameter Adjust revises the spec";

function fail(message) {
  console.error(`::error::${message}`);
  process.exitCode = 1;
}

function decodeXml(value) {
  return value
    .replace(/&quot;/g, '"')
    .replace(/&apos;/g, "'")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&amp;/g, "&");
}

function readText(filePath) {
  if (!fs.existsSync(filePath)) {
    fail(`Required file missing: ${filePath}`);
    return "";
  }
  const text = fs.readFileSync(filePath, "utf-8");
  if (!text.trim()) {
    fail(`Required file is empty: ${filePath}`);
  }
  return text.replace(/^\uFEFF/, "");
}

function parseTestCases(xml) {
  return [...xml.matchAll(/<testcase\b([^>]*)>/g)].map((match) => {
    const attrs = match[1];
    const nameMatch = attrs.match(/\bname=(["'])(.*?)\1/);
    const classMatch = attrs.match(/\bclassname=(["'])(.*?)\1/);
    return {
      classname: classMatch ? decodeXml(classMatch[2]) : "",
      name: nameMatch ? decodeXml(nameMatch[2]) : "",
    };
  });
}

function main() {
  const junitPath = process.argv[2];
  const proofPath = process.argv[3];

  if (!junitPath || !proofPath) {
    console.error(
      "Usage: node assert_live_e2e_lod_adjust_proof.js <junit.xml> <lod-proof.json>",
    );
    process.exit(1);
  }

  const junitXml = readText(junitPath);
  const testCases = parseTestCases(junitXml);
  const skipped = (junitXml.match(/<skipped\b/g) ?? []).length;
  const failures = (junitXml.match(/<failure\b/g) ?? []).length;
  const errors = (junitXml.match(/<error\b/g) ?? []).length;
  const lodTest = testCases.find((testCase) =>
    `${testCase.classname} ${testCase.name}`.includes(EXPECTED_TEST),
  );

  console.log("=== Live E2E LOD Adjust Proof Guard ===");
  console.log(`JUnit: ${junitPath}`);
  console.log(`Tests: ${testCases.length}`);
  console.log(`Skipped: ${skipped}`);
  console.log(`Failures: ${failures}`);
  console.log(`Errors: ${errors}`);
  console.log(`LOD test present: ${Boolean(lodTest)}`);

  if (testCases.length === 0) {
    fail("Live E2E JUnit reports 0 tests.");
  }
  if (skipped > 0) {
    fail(`Live E2E JUnit reports ${skipped} skipped test(s).`);
  }
  if (failures > 0 || errors > 0) {
    fail(`Live E2E JUnit reports failures=${failures}, errors=${errors}.`);
  }
  if (!lodTest) {
    fail(`JUnit does not contain required test: ${EXPECTED_TEST}`);
  }

  const proof = JSON.parse(readText(proofPath));
  const required = {
    test_name: EXPECTED_TEST,
    revise_endpoint_observed: true,
    revise_method: "POST",
    revise_status: 200,
    screenshot: "adjust-parameter-revised.png",
    evidence_file: path.basename(proofPath),
  };

  if (proof.test_name !== required.test_name) {
    fail(`Proof test_name mismatch: ${proof.test_name}`);
  }
  if (proof.revise_endpoint_observed !== true) {
    fail("Proof does not show revise_endpoint_observed=true.");
  }
  if (proof.revise_method !== required.revise_method) {
    fail(`Proof revise_method mismatch: ${proof.revise_method}`);
  }
  if (Number(proof.revise_status) < 200 || Number(proof.revise_status) >= 300) {
    fail(`Proof revise_status is not 2xx: ${proof.revise_status}`);
  }
  if (
    typeof proof.revise_endpoint !== "string" ||
    !proof.revise_endpoint.includes("/revise")
  ) {
    fail(`Proof revise_endpoint is missing /revise: ${proof.revise_endpoint}`);
  }
  if (proof.screenshot !== required.screenshot) {
    fail(`Proof screenshot mismatch: ${proof.screenshot}`);
  }
  if (proof.ui_value_verified !== true) {
    fail("Proof does not show ui_value_verified=true.");
  }

  // Spec immutability: source_spec_id and revised_spec_id must be present and distinct.
  // ADR-002/005: edit creates a new spec row; in-place mutation would violate
  // the architecture and is not acceptable.
  if (!proof.source_spec_id) {
    fail("Proof is missing source_spec_id (old spec must be referenced).");
  }
  if (!proof.revised_spec_id) {
    fail("Proof is missing revised_spec_id (new spec must be referenced).");
  }
  if (proof.source_spec_id === proof.revised_spec_id) {
    fail(
      `source_spec_id and revised_spec_id are identical (${proof.source_spec_id}). ` +
        "Spec immutability requires a new spec row; in-place mutation is forbidden."
    );
  }
  console.log(
    `[spec-immutability] source_spec_id=${proof.source_spec_id} revised_spec_id=${proof.revised_spec_id} are present and distinct`
  );

  if (process.exitCode) {
    process.exit(process.exitCode);
  }

  console.log("[PASS] LOD Adjust live E2E proof guard passed.");
}

main();
