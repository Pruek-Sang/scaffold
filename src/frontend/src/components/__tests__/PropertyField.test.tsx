// Tests for PropertyField component rendering with various status values.
//
// These tests verify that PropertyField renders without crashing when
// property.status includes the new source status values: "needs_data",
// "inferred", and "preliminary".
//
// Expected to FAIL against current code because:
//   - PropertyStatus type in PropertyField.tsx (line 79-84) only allows:
//     "confirmed" | "default" | "unknown" | "engineer_only" | "calculated"
//   - PROPERTY_STATUS_META (line 140-166) has no entries for
//     "needs_data", "inferred", or "preliminary"
//   - Attempting to pass "needs_data" as a status will cause:
//     1) A TypeScript type error at compile time
//     2) A runtime TypeError accessing PROPERTY_STATUS_META[property.status]
//        which will be undefined

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { PropertyField } from "../PropertyField";
import type { Property, PropertyStatus } from "../PropertyField";

describe("PropertyField — new status rendering", () => {
  afterEach(() => {
    cleanup();
  });

  it("renders without crashing when status is 'needs_data'", () => {
    // PropertyStatus type does not include "needs_data" so this will
    // cause a TypeScript error at compile time.
    //
    // Expected FAIL: TypeScript compilation error — TS2322:
    // Type '"needs_data"' is not assignable to type 'PropertyStatus'.
    const property: Property<number> = {
      value: 0,
      status: "needs_data" as PropertyStatus,  // cast to bypass TS — will runtime fail
      source: "system_default",
      confidence: 0.3,
    };

    render(
      <PropertyField
        label="Plot Width"
        property={property}
        unit="m"
      />,
    );

    // If we get past type check and render, check it shows something
    expect(screen.getByText(/Plot Width/i)).toBeInTheDocument();
  });

  it("renders without crashing when status is 'inferred'", () => {
    // Same issue — "inferred" is not in PropertyStatus.
    //
    // Expected FAIL: TypeScript compilation error OR
    // runtime TypeError because PROPERTY_STATUS_META["inferred"] is undefined.
    const property: Property<number> = {
      value: 2.7,
      status: "inferred" as PropertyStatus,  // cast to bypass TS
      source: "system_default",
      confidence: 0.82,
    };

    render(
      <PropertyField
        label="Ceiling Height"
        property={property}
        unit="m"
      />,
    );

    expect(screen.getByText(/Ceiling Height/i)).toBeInTheDocument();
  });

  it("renders without crashing when status is 'preliminary'", () => {
    // Same issue — "preliminary" is not in PropertyStatus.
    //
    // Expected FAIL: TypeScript compilation error OR
    // runtime TypeError because PROPERTY_STATUS_META["preliminary"] is undefined.
    const property: Property<number> = {
      value: 50,
      status: "preliminary" as PropertyStatus,  // cast to bypass TS
      source: "user",
      confidence: 0.6,
    };

    render(
      <PropertyField
        label="Land Area"
        property={property}
        unit="sq.wah"
      />,
    );

    expect(screen.getByText(/Land Area/i)).toBeInTheDocument();
  });

  it("renders tooltip with aria-label for 'needs_data'", () => {
    // After the fix, PROPERTY_STATUS_META should have an entry for
    // "needs_data" and the tooltip should display it.
    //
    // Expected FAIL: Either type error or runtime error in
    // getStatusDescription() accessing PROPERTY_STATUS_META["needs_data"].
    const property: Property<number> = {
      value: 0,
      status: "needs_data" as PropertyStatus,
      source: "system_default",
      confidence: 0.3,
    };

    render(
      <PropertyField
        label="Plot Width"
        property={property}
        unit="m"
      />,
    );

    // The button with the aria-label contains the status description
    const tooltipButton = screen.getByRole("button");
    expect(tooltipButton).toBeInTheDocument();
    const ariaLabel = tooltipButton.getAttribute("aria-label") ?? "";
    expect(ariaLabel.toLowerCase()).toContain("confidence");
  });

  it("allows editing when status is 'needs_data'", () => {
    // Fields with status "needs_data" should be editable (user needs
    // to provide the data). Current code allows editing only if
    // status !== "engineer_only".
    //
    // Expected FAIL: Potentially a type error, but if it passes type check
    // this test should run and verify editability.
    const property: Property<number> = {
      value: 0,
      status: "needs_data" as PropertyStatus,
      source: "system_default",
      confidence: 0.3,
    };

    render(
      <PropertyField
        label="Plot Width"
        property={property}
        unit="m"
        editable={true}
        onChange={() => {}}
      />,
    );

    // Should render an input (editable) since needs_data means the
    // user needs to fill this in. type="number" inputs have role "spinbutton".
    const input = screen.getByRole("spinbutton");
    expect(input).toBeInTheDocument();
    expect(input).not.toBeDisabled();
  });
});
