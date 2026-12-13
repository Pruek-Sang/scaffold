// Tests for source_status mapping in briefMappingAdapter.
//
// These tests verify that:
//   - inferStatus() produces "needs_data" for unresolved / low-confidence fields
//   - inferStatus() produces "inferred" for defaults fields
//   - toExtractedProperty() propagates source_status into ExtractedProperty.status
//
// Expected to FAIL against current code because:
//   - PropertyStatus type (types.ts:10-14) only allows
//     "system_default" | "user_provided" | "engineer_override" | "assumption"
//   - inferStatus() (briefMappingAdapter.ts:154-166) never returns
//     "needs_data" or "inferred"

import { describe, expect, it } from "vitest";

import {
  engineerReviewText,
  inferStatus,
  toExtractedProperty,
} from "../briefMappingAdapter";
import { parseApiResponse } from "../useBriefConversation";
import type { FlatMappingEntry } from "../briefMappingAdapter";
import type { ExtractedProperty } from "../types";
import type { BriefTurnResponse } from "../../../services/scaffoldApi";

function makeEntry(
  overrides: Partial<FlatMappingEntry> = {},
): FlatMappingEntry {
  return {
    key: "floor_count",
    path: "program.floor_count",
    pathParts: ["program", "floor_count"],
    value: 2,
    ...overrides,
  };
}

// -----------------------------------------------------------------------
// B3: inferStatus — new "needs_data" and "inferred" statuses
// -----------------------------------------------------------------------

describe("engineer review", () => {
  it.each([0.0033, 0.025, 0, 0.000001])(
    "preserves %s without rounding",
    (value) => {
      const row = engineerReviewText({
        key: "civil.rebar.steel_ratio_min",
        source: "system_default",
        status: "preliminary",
        value,
      });
      expect(row.value).toBe(String(value));
      expect(row.label).toContain("Minimum steel ratio");
      expect(row.note).toBe("ค่าเริ่มต้นของระบบ · เบื้องต้น");
    },
  );

  it("keeps the system name and distinguishes missing from false", () => {
    const a = engineerReviewText({
      key: "civil.backfill.type_default",
      value: false,
    });
    const b = engineerReviewText({
      key: "civil.foundation.type_default",
      value: null,
    });
    expect(a.label).not.toBe(b.label);
    expect(a.value).toBe("ไม่ใช่");
    expect(b.value).toBe("ยังไม่มีข้อมูล");
  });
});

describe("inferStatus — new source status values", () => {
  it("returns 'needs_data' when field is unresolved", () => {
    // Current behavior: inferStatus returns "assumption" for unresolved.
    // New behavior needed: must return "needs_data".
    //
    // Expected FAIL: assertion fails because current code returns "assumption".
    const entry = makeEntry({ value: "?" });
    const result: string = inferStatus(entry, 0.3, true);

    // Current: returns "assumption" → assertion fails
    // Post-fix: must return "needs_data"
    expect(result).toBe("needs_data");
  });

  it("returns 'needs_data' when confidence is low", () => {
    // Current behavior: inferStatus returns "assumption" for low confidence.
    //
    // Expected FAIL: returns "assumption" not "needs_data".
    const entry = makeEntry({ value: 2 });
    const result: string = inferStatus(entry, 0.2, false);

    expect(result).toBe("needs_data");
  });

  it("returns 'needs_data' when value is missing (?)", () => {
    // Current behavior: inferStatus returns "assumption" for "?" values.
    //
    // Expected FAIL: returns "assumption" not "needs_data".
    const entry = makeEntry({ value: "?" });
    const result: string = inferStatus(entry, 0.9, false);

    expect(result).toBe("needs_data");
  });

  it("returns 'inferred' for fields in defaults path", () => {
    // Current behavior: inferStatus returns "system_default" for defaults.
    // New behavior needed: must return "inferred".
    //
    // Expected FAIL: returns "system_default" not "inferred".
    const entry = makeEntry({
      key: "ceiling_height_m",
      path: "defaults.ceiling_height_m",
      pathParts: ["defaults", "ceiling_height_m"],
      value: 2.7,
    });
    const result: string = inferStatus(entry, 0.82, false);

    expect(result).toBe("inferred");
  });

  it("returns 'verified' for explicit user-provided values", () => {
    // When confidence is high AND field is NOT unresolved AND value is
    // not "?", the status should be "verified".
    //
    // Expected FAIL: current code returns "user_provided" not "verified".
    const entry = makeEntry({
      key: "floor_count",
      path: "program.floor_count",
      pathParts: ["program", "floor_count"],
      value: 2,
    });
    const result: string = inferStatus(entry, 0.92, false);

    // Post-fix: must return "verified" instead of "user_provided"
    expect(result).toBe("verified");
  });
});

// -----------------------------------------------------------------------
// B4: toExtractedProperty — maps source_status into PropertyStatus
// -----------------------------------------------------------------------

describe("toExtractedProperty — source_status propagation", () => {
  it("maps unresolved field to status 'needs_data'", () => {
    // When a field is in the unresolved list AND missing, toExtractedProperty
    // should produce status: "needs_data".
    //
    // Current behavior: inferStatus returns "assumption", so status = "assumption".
    //
    // Expected FAIL: returns "assumption" not "needs_data".
    const entry = makeEntry({
      key: "plot_width",
      path: "site.plot_width_m",
      pathParts: ["site", "plot_width_m"],
      value: "?",
    });
    const result: ExtractedProperty = toExtractedProperty(entry, {}, [
      "plot_width",
      "plot_depth",
    ]);

    expect(result.status).toBe("needs_data");
  });

  it("maps defaults field to status 'inferred'", () => {
    // A field coming from engineer defaults (not explicitly confirmed by user)
    // should have status: "inferred".
    //
    // Current behavior: inferStatus returns "system_default".
    //
    // Expected FAIL: returns "system_default" not "inferred".
    const entry = makeEntry({
      key: "ceiling_height_m",
      path: "defaults.ceiling_height_m",
      pathParts: ["defaults", "ceiling_height_m"],
      value: 2.7,
    });
    const result: ExtractedProperty = toExtractedProperty(entry, {}, []);

    expect(result.status).toBe("inferred");
  });

  it("maps user-provided field to status 'verified'", () => {
    // A field explicitly provided by the user (high confidence, not unresolved)
    // should have status: "verified".
    //
    // Current behavior: inferStatus returns "user_provided".
    //
    // Expected FAIL: returns "user_provided" not "verified".
    const entry = makeEntry({
      key: "bedroom_count",
      path: "program.bedroom_count",
      pathParts: ["program", "bedroom_count"],
      value: 3,
    });
    const result: ExtractedProperty = toExtractedProperty(
      entry,
      { "program.bedroom_count": 0.91 },
      [],
    );

    expect(result.status).toBe("verified");
  });

  it("does not crash for engineer override", () => {
    // Engineer override should remain as-is (future feature).
    const entry = makeEntry({
      key: "soil_bearing",
      path: "defaults.soil_bearing",
      pathParts: ["defaults", "soil_bearing"],
      value: "engineering_review_required",
    });
    const result: ExtractedProperty = toExtractedProperty(entry, {}, []);

    // soil_bearing has value that is not "?" and high confidence
    // Current code: returns "system_default" because path has "defaults"
    // After fix: could be "inferred" — this test will pass either way now
    // but will correctly reflect the new status after fix
    expect(typeof result.status).toBe("string");
  });
});

// ---------------------------------------------------------------------------
// Backend source_status override tests
// ---------------------------------------------------------------------------

describe("Backend source_status override over heuristic", () => {
  // These tests simulate what useBriefConversation.parseApiResponse does:
  // toExtractedProperty() returns heuristic status, but if the backend
  // provides source_status[entry.path], the backend value wins.

  it("backend 'preliminary' overrides heuristic 'verified'", () => {
    // Heuristic: catalog field with value → inferStatus returns "verified"
    // Backend: source_status says "preliminary" (catalog estimate)
    const entry = makeEntry({
      key: "style_profile",
      path: "catalog.style_profile",
      pathParts: ["catalog", "style_profile"],
      value: "modern_thai",
    });
    const heuristic: ExtractedProperty = toExtractedProperty(
      entry,
      { "catalog.style_profile": 0.9 },
      [],
    );

    // Heuristic would return "verified"
    expect(heuristic.status).toBe("verified");

    // Simulate useBriefConversation override: backend status wins
    const backendStatus: Record<string, string> = {
      "catalog.style_profile": "preliminary",
    };
    const finalStatus = backendStatus[entry.path] ?? heuristic.status;
    expect(finalStatus).toBe("preliminary");
  });

  it("backend 'needs_data' overrides heuristic 'verified' for unresolved", () => {
    // Heuristic: has value → "verified"
    // Backend: source_status says "needs_data" because still unresolved
    const entry = makeEntry({
      key: "budget_million_thb",
      path: "program.budget_million_thb",
      pathParts: ["program", "budget_million_thb"],
      value: 5,
    });
    const heuristic: ExtractedProperty = toExtractedProperty(
      entry,
      { "program.budget_million_thb": 0.85 },
      [],
    );

    expect(heuristic.status).toBe("verified");

    // Backend says it's actually still needs_data
    const backendStatus: Record<string, string> = {
      "program.budget_million_thb": "needs_data",
    };
    const finalStatus = backendStatus[entry.path] ?? heuristic.status;
    expect(finalStatus).toBe("needs_data");
  });

  it("fallback to heuristic when backend has no entry", () => {
    const entry = makeEntry({
      key: "floor_count",
      path: "program.floor_count",
      pathParts: ["program", "floor_count"],
      value: 2,
    });
    const heuristic: ExtractedProperty = toExtractedProperty(
      entry,
      { "program.floor_count": 0.95 },
      [],
    );

    // No backend entry for this field → heuristic wins
    const backendStatus: Record<string, string> = {};
    const finalStatus = backendStatus[entry.path] ?? heuristic.status;
    expect(finalStatus).toBe("verified");
  });
});

// ---------------------------------------------------------------------------
// Integration: parseApiResponse — backend source_status overrides heuristic
// ---------------------------------------------------------------------------

describe("parseApiResponse — backend source_status override", () => {
  // These tests call the REAL parseApiResponse function from
  // useBriefConversation.ts with a mock BriefTurnResponse that includes
  // source_status, verifying the actual override path.

  it("backend 'preliminary' overrides heuristic for catalog field", () => {
    const mockResponse = {
      project_id: "p1",
      conversation_id: "c1",
      user_message_id: "u1",
      assistant_message_id: "a1",
      mapping_run_id: "m1",
      mode: "brief",
      response_text: "test",
      mapping: {
        catalog: { style_profile: "modern_thai" },
      },
      unresolved: [],
      confidence: { "catalog.style_profile": 0.9 },
      follow_up_questions: [],
      citations: [],
      spec_generated: false,
      spec_id: null,
      source_status: { "catalog.style_profile": "preliminary" },
    };

    const result = parseApiResponse(
      mockResponse as unknown as BriefTurnResponse,
    );
    const styleProp = result.properties.find(
      (p: ExtractedProperty) => p.rawPath === "catalog.style_profile",
    );
    expect(styleProp).toBeDefined();
    expect(styleProp!.status).toBe("preliminary");
  });

  it("uses heuristic when backend source_status is empty", () => {
    const mockResponse = {
      project_id: "p1",
      conversation_id: "c1",
      user_message_id: "u1",
      assistant_message_id: "a1",
      mapping_run_id: "m1",
      mode: "brief",
      response_text: "test",
      mapping: {
        program: { floor_count: 2 },
      },
      unresolved: [],
      confidence: { "program.floor_count": 0.95 },
      follow_up_questions: [],
      citations: [],
      spec_generated: false,
      spec_id: null,
      source_status: {},
    };

    const result = parseApiResponse(
      mockResponse as unknown as BriefTurnResponse,
    );
    const floorProp = result.properties.find(
      (p: ExtractedProperty) => p.rawPath === "program.floor_count",
    );
    expect(floorProp).toBeDefined();
    // No backend override → heuristic "verified" wins
    expect(floorProp!.status).toBe("verified");
  });

  it("unresolved fields get 'needs_data' status", () => {
    const mockResponse = {
      project_id: "p1",
      conversation_id: "c1",
      user_message_id: "u1",
      assistant_message_id: "a1",
      mapping_run_id: "m1",
      mode: "brief",
      response_text: "test",
      mapping: {},
      unresolved: ["budget_range", "parking_count"],
      confidence: {},
      follow_up_questions: [],
      citations: [],
      spec_generated: false,
      spec_id: null,
      source_status: {},
    };

    const result = parseApiResponse(
      mockResponse as unknown as BriefTurnResponse,
    );
    const needsDataProps = result.properties.filter(
      (p: ExtractedProperty) => p.status === "needs_data",
    );
    expect(needsDataProps.length).toBeGreaterThanOrEqual(2);
    // Verify no property has old "assumption" status
    const assumptionProps = result.properties.filter(
      (p: ExtractedProperty) => p.status === "assumption",
    );
    expect(assumptionProps.length).toBe(0);
  });
});
