#!/usr/bin/env node

/**
 * Guard for Phase 25 LOD Adjust post-deploy evidence.
 *
 * Verifies that Playwright JUnit contains the real LOD Adjust live E2E test
 * and that the test emitted a machine-readable proof JSON after observing the
 * deployed /revise endpoint. This blocks "10 passed" from becoming the only
 * release evidence.
 *
 * Also validates evidence_binding (anti-forgery) for the LOD proof, and
 * validates additional proof paths passed as extra arguments.
 *
 * Env-based enforcement:
 *   - process.env.GITHUB_SHA / GITHUB_RUN_ID are compared when present
 *   - --env-base-url / --env-api-url flags are compared for ALL proofs
 */

const fs = require("node:fs");
const path = require("node:path");

const EXPECTED_TEST =
  "Phase 25: LOD 200-300 parameter Adjust revises the spec";

const EXTRA_PROOF_FLAG = "--proof";
const ENV_BASE_URL_FLAG = "--env-base-url";
const ENV_API_URL_FLAG = "--env-api-url";

// Maximum allowed proof age in milliseconds (6 hours)
const MAX_PROOF_AGE_MS = 6 * 3600 * 1000;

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

/**
 * Validate anti-forgery binding on a proof JSON object.
 *
 * Checks:
 *   1. evidence_binding object exists with commit_sha and github_run_id
 *   2. commit_sha and github_run_id are non-empty, not "unknown"
 *   3. If process.env.GITHUB_SHA / GITHUB_RUN_ID exist, compare exact match
 *   4. proof_generated_at is parseable, not in the future, not stale (>6h)
 *   5. verdict is not FAIL
 *   6. If envBaseUrl/envApiUrl provided (from --flags), compare against all
 *      proof's binding fields (top-level and nested evidence_binding)
 */
function validateBinding(proof, label, envBaseUrl, envApiUrl) {
  if (!proof.evidence_binding) {
    fail(`${label}: missing evidence_binding`);
    return;
  }
  const binding = proof.evidence_binding;

  // commit_sha must be non-empty and not "unknown"
  if (!binding.commit_sha || binding.commit_sha === "unknown") {
    fail(`${label}: evidence_binding.commit_sha is missing or unknown`);
  }
  // github_run_id must be non-empty and not "unknown"
  if (!binding.github_run_id || binding.github_run_id === "unknown") {
    fail(`${label}: evidence_binding.github_run_id is missing or unknown`);
  }

  // Env-based commit SHA comparison
  if (process.env.GITHUB_SHA) {
    const envSha = String(process.env.GITHUB_SHA);
    if (binding.commit_sha !== "unknown" && binding.commit_sha !== envSha) {
      fail(
        `${label}: commit_sha mismatch with GITHUB_SHA env: proof="${binding.commit_sha}" env="${envSha}"`
      );
    }
  }
  // Env-based run ID comparison
  if (process.env.GITHUB_RUN_ID) {
    const envRunId = String(process.env.GITHUB_RUN_ID);
    if (binding.github_run_id !== "unknown" && binding.github_run_id !== envRunId) {
      fail(
        `${label}: github_run_id mismatch with GITHUB_RUN_ID env: proof="${binding.github_run_id}" env="${envRunId}"`
      );
    }
  }

  // proof_generated_at must be parseable, not future, not stale
  if (!proof.proof_generated_at) {
    fail(`${label}: missing proof_generated_at`);
  } else {
    const ts = Date.parse(proof.proof_generated_at);
    if (isNaN(ts)) {
      fail(`${label}: proof_generated_at is not a valid ISO timestamp`);
    } else {
      const now = Date.now();
      if (ts > now + 5000) {
        // 5s tolerance for clock skew
        fail(`${label}: proof_generated_at is in the future: ${proof.proof_generated_at}`);
      }
      const age = now - ts;
      if (age > MAX_PROOF_AGE_MS) {
        fail(
          `${label}: proof_generated_at is too old (${Math.round(age / 1000)}s > ${MAX_PROOF_AGE_MS / 1000}s): ${proof.proof_generated_at}`
        );
      }
    }
  }

  // Blocking E2E proof files must explicitly be PASS. Missing verdict,
  // NEEDS_EVIDENCE, or FAIL are not accepted by this guard.
  if (proof.verdict !== "PASS") {
    fail(`${label}: proof verdict must be PASS, got ${proof.verdict}`);
  }

  // Compare base_url and api_url from --env-* flags for ALL proofs.
  // When flags are provided, the fields MUST be present, non-unknown, and
  // match the expected value. A forged proof that omits or sets "unknown"
  // is rejected.
  if (envBaseUrl) {
    const proofBaseFromBinding = binding.base_url;
    const proofBaseFromTop = proof.base_url;
    // Require at least one location (top-level or binding) to have a real value
    const hasValidBaseUrl =
      (proofBaseFromTop && proofBaseFromTop !== "unknown") ||
      (proofBaseFromBinding && proofBaseFromBinding !== "unknown");
    if (!hasValidBaseUrl) {
      fail(
        `${label}: base_url is missing or "unknown" in both binding and top-level; expected="${envBaseUrl}"`
      );
    }
    for (const val of [proofBaseFromBinding, proofBaseFromTop]) {
      if (val && val !== "unknown" && val !== envBaseUrl) {
        fail(`${label}: base_url mismatch: proof="${val}" expected="${envBaseUrl}"`);
      }
    }
  }
  if (envApiUrl) {
    const proofApiFromBinding = binding.api_url;
    const proofApiFromTop = proof.api_url;
    const hasValidApiUrl =
      (proofApiFromTop && proofApiFromTop !== "unknown") ||
      (proofApiFromBinding && proofApiFromBinding !== "unknown");
    if (!hasValidApiUrl) {
      fail(
        `${label}: api_url is missing or "unknown" in both binding and top-level; expected="${envApiUrl}"`
      );
    }
    for (const val of [proofApiFromBinding, proofApiFromTop]) {
      if (val && val !== "unknown" && val !== envApiUrl) {
        fail(`${label}: api_url mismatch: proof="${val}" expected="${envApiUrl}"`);
      }
    }
  }

  console.log(
    `[binding-${label}] commit_sha=${binding.commit_sha} run_id=${binding.github_run_id} generated_at=${proof.proof_generated_at} base=${binding.base_url} api=${binding.api_url}`
  );
}

/**
 * Validate a proof JSON file at the given path with full binding check.
 */
function validateProof(proofPath, label, envBaseUrl, envApiUrl) {
  const raw = readText(proofPath);
  let proof;
  try {
    proof = JSON.parse(raw);
  } catch (e) {
    fail(`${label}: proof file is not valid JSON: ${e.message}`);
    return;
  }
  validateBinding(proof, label, envBaseUrl, envApiUrl);
  return proof;
}

function requireString(proof, key, label) {
  if (typeof proof[key] !== "string" || proof[key].trim() === "") {
    fail(`${label}: missing required string field ${key}`);
  }
}

function validateG1Proof(proof, label) {
  if (proof.scenario_id !== "pure-ui-design-run-happy-path") {
    fail(`${label}: scenario_id mismatch: ${proof.scenario_id}`);
  }
  for (const key of ["project_id", "spec_id", "design_run_id", "canvas_run_id", "schedule_design_run_id"]) {
    requireString(proof, key, label);
  }
  if (proof.design_run_endpoint_observed !== true) {
    fail(`${label}: design_run_endpoint_observed must be true`);
  }
  if (proof.documents_generate_all_enabled !== true) {
    fail(`${label}: documents_generate_all_enabled must be true`);
  }
  if (proof.documents_generate_all_endpoint_observed !== true) {
    fail(`${label}: documents_generate_all_endpoint_observed must be true`);
  }
  if (proof.design_run_id !== proof.canvas_run_id) {
    fail(`${label}: design_run_id must match canvas_run_id`);
  }
  if (proof.design_run_id !== proof.schedule_design_run_id) {
    fail(`${label}: design_run_id must match schedule_design_run_id`);
  }
  const acceptedCount = Number(proof.generate_all_accepted_document_count);
  const canonicalCount = Number(proof.canonical_document_set_length);
  if (!Number.isFinite(acceptedCount) || !Number.isFinite(canonicalCount) || canonicalCount <= 0) {
    fail(`${label}: missing numeric generate_all_accepted_document_count/canonical_document_set_length`);
  } else if (acceptedCount !== canonicalCount) {
    fail(`${label}: Generate all count mismatch ${acceptedCount} != ${canonicalCount}`);
  }
}

function validateLoopBoundProof(proof, label) {
  if (proof.scenario_id !== "manual-2026-05-30-loop-bound") {
    fail(`${label}: scenario_id mismatch: ${proof.scenario_id}`);
  }
  requireString(proof, "project_id", label);
  if (proof.loop_detected !== false) {
    fail(`${label}: loop_detected must be false`);
  }
  const converged = Number(proof.converged_in_turns);
  const maxTurns = Number(proof.max_turns);
  if (!Number.isFinite(converged) || converged <= 0) {
    fail(`${label}: converged_in_turns must be a positive number`);
  }
  if (!Number.isFinite(maxTurns) || maxTurns <= 0 || converged > maxTurns) {
    fail(`${label}: max_turns must be positive and >= converged_in_turns`);
  }
  if (!Array.isArray(proof.follow_up_signatures)) {
    fail(`${label}: follow_up_signatures must be an array`);
  }
}

function validateDataPollutionLevelBProof(proof, label) {
  if (proof.proof_type !== "live_e2e_level_b") {
    fail(`${label}: proof_type mismatch: ${proof.proof_type}`);
  }
  if (proof.scenario_id !== "account-isolation-level-b") {
    fail(`${label}: scenario_id mismatch: ${proof.scenario_id}`);
  }
  for (const key of ["project_id", "spec_id", "design_run_id", "export_id", "user_a_email", "user_b_email", "user_b_id"]) {
    requireString(proof, key, label);
  }
  if (proof.all_blocked !== true || proof.pass !== true) {
    fail(`${label}: all_blocked/pass must both be true`);
  }
  if (!Array.isArray(proof.probe_results) || proof.probe_results.length === 0) {
    fail(`${label}: probe_results must be a non-empty array`);
    return;
  }
  for (const [index, probe] of proof.probe_results.entries()) {
    if (!probe || typeof probe !== "object") {
      fail(`${label}: probe_results[${index}] must be an object`);
      continue;
    }
    if (probe.pass !== true) {
      fail(`${label}: probe_results[${index}].pass must be true`);
    }
    const status = Number(probe.status);
    const expected = Number(probe.expected);
    if (!(status === expected || status === 403)) {
      fail(`${label}: probe_results[${index}] status ${status} must equal expected ${expected} or 403`);
    }
  }
}

function validateAdditionalProofContent(proofPath, proof, label) {
  const base = path.basename(proofPath);
  if (base === "pure-ui-design-run-happy-path-proof.json") {
    validateG1Proof(proof, label);
  } else if (base === "brief-loop-bound-proof.json") {
    validateLoopBoundProof(proof, label);
  } else if (base === "data-pollution-level-b-proof.json") {
    validateDataPollutionLevelBProof(proof, label);
  } else {
    fail(`${label}: unsupported extra proof file ${base}; add a proof-specific validator`);
  }
}

function main() {
  const args = process.argv.slice(2);
  if (args.length < 2) {
    console.error(
      "Usage: node assert_live_e2e_lod_adjust_proof.js <junit.xml> <lod-proof.json>",
      "  [--proof <extra-proof-path> ...] [--env-base-url <url>] [--env-api-url <url>]",
    );
    process.exit(1);
  }

  const junitPath = args[0];
  const proofPath = args[1];

  // Parse optional flags from remaining args
  const extraProofs = [];
  let envBaseUrl = null;
  let envApiUrl = null;
  for (let i = 2; i < args.length; i++) {
    if (args[i] === EXTRA_PROOF_FLAG && i + 1 < args.length) {
      extraProofs.push(args[++i]);
    } else if (args[i] === ENV_BASE_URL_FLAG && i + 1 < args.length) {
      envBaseUrl = args[++i];
    } else if (args[i] === ENV_API_URL_FLAG && i + 1 < args.length) {
      envApiUrl = args[++i];
    }
  }

  // ── Validate JUnit ──────────────────────────────────────────────────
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

  // ── Validate LOD proof with full binding + env checks ────────────────
  const proof = JSON.parse(readText(proofPath));
  validateBinding(proof, "LOD-adjust", envBaseUrl, envApiUrl);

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

  // Spec immutability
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
  if (proof.rerun_endpoint_observed !== true) {
    fail("Proof does not show rerun_endpoint_observed=true.");
  }
  for (const key of ["rerun_design_run_id", "schedule_design_run_id", "canvas_run_id"]) {
    requireString(proof, key, "LOD-adjust");
  }
  if (proof.rerun_status !== "completed") {
    fail(`Proof rerun_status must be completed, got ${proof.rerun_status}`);
  }
  if (proof.rerun_design_run_id !== proof.schedule_design_run_id) {
    fail("LOD Adjust rerun_design_run_id must match schedule_design_run_id.");
  }
  if (proof.rerun_design_run_id !== proof.canvas_run_id) {
    fail("LOD Adjust rerun_design_run_id must match canvas_run_id.");
  }
  if (proof.downstream_canvas_and_documents_verified !== true) {
    fail("Proof must show downstream_canvas_and_documents_verified=true.");
  }
  console.log(
    `[spec-immutability] source_spec_id=${proof.source_spec_id} revised_spec_id=${proof.revised_spec_id} are present and distinct`
  );

  // ── Validate additional proof paths with same env expectations ───────
  for (const extraPath of extraProofs) {
    const label = `extra-${path.basename(extraPath, path.extname(extraPath))}`;
    console.log(`\n--- Validating additional proof: ${extraPath} ---`);
    const extraProof = validateProof(extraPath, label, envBaseUrl, envApiUrl);
    if (extraProof) {
      validateAdditionalProofContent(extraPath, extraProof, label);
    }
  }

  if (process.exitCode) {
    process.exit(process.exitCode);
  }

  console.log("\n[PASS] LOD Adjust live E2E proof guard passed.");
}

main();
