/**
 * BriefPreviewPanel — engineer review action tests
 *
 * Contract:
 *   - Button disabled when latestSpec.generated === false
 *   - Button enabled when latestSpec.generated === true
 *   - Click calls onEngineerReview when spec is generated
 *   - No enabled no-op button ever rendered
 *   - data-testid="brief-engineer-review-button" always present
 */
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BriefPreviewPanel } from "../BriefPreviewPanel";
import type { BriefStats } from "../briefMappingAdapter";
import type { ExtractedProperty } from "../types";

const baseStats: BriefStats = {
  floorCount: 2,
  bedroomCount: 3,
  bathroomCount: 2,
  landAreaSqw: 50,
  occupantCount: 4,
  parkingCount: 1,
  budgetMB: 2.5,
  orientation: "north",
  totalAreaM2: 142,
};

const noSpec = { generated: false, specId: null };
const hasSpec = { generated: true, specId: "spec-001" };

function renderPanel(
  overrides: Partial<{
    latestSpec: { generated: boolean; specId: string | null };
    onEngineerReview: () => void;
    isReadyForCanvas: boolean;
  }> = {},
) {
  const onEngineerReview = overrides.onEngineerReview ?? vi.fn();
  const result = render(
    <BriefPreviewPanel
      stats={baseStats}
      isPending={false}
      properties={[] as ExtractedProperty[]}
      latestUnresolvedLabels={[]}
      latestSpec={overrides.latestSpec ?? noSpec}
      isReadyForCanvas={overrides.isReadyForCanvas ?? true}
      canvasHref="/projects/p1/canvas"
      onConfirmAll={vi.fn()}
      onFocusInput={vi.fn()}
      onEngineerReview={onEngineerReview}
    />,
  );
  return { onEngineerReview, ...result };
}

describe("BriefPreviewPanel — engineer review action", () => {
  afterEach(cleanup);

  it("renders the engineer review button with testid", () => {
    renderPanel();
    const button = screen.getByTestId("brief-engineer-review-button");
    expect(button).toBeTruthy();
  });

  it("is disabled when spec is not generated", () => {
    renderPanel({ latestSpec: noSpec });
    const button = screen.getByTestId(
      "brief-engineer-review-button",
    ) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
  });

  it("shows disabled tooltip when spec is not generated", () => {
    renderPanel({ latestSpec: noSpec });
    const button = screen.getByTestId("brief-engineer-review-button");
    expect(button.title).toContain("Generate a spec");
  });

  it("is enabled when spec is generated", () => {
    renderPanel({ latestSpec: hasSpec });
    const button = screen.getByTestId(
      "brief-engineer-review-button",
    ) as HTMLButtonElement;
    expect(button.disabled).toBe(false);
  });

  it("shows open tooltip when spec is generated", () => {
    renderPanel({ latestSpec: hasSpec });
    const button = screen.getByTestId("brief-engineer-review-button");
    expect(button.title).toContain("Open the engineer review page");
  });

  it("calls onEngineerReview when clicked and spec is generated", async () => {
    const onEngineerReview = vi.fn();
    renderPanel({ latestSpec: hasSpec, onEngineerReview });
    const button = screen.getByTestId("brief-engineer-review-button");
    await userEvent.click(button);
    expect(onEngineerReview).toHaveBeenCalledTimes(1);
  });

  it("does NOT call onEngineerReview when clicked and spec is NOT generated", async () => {
    const onEngineerReview = vi.fn();
    renderPanel({ latestSpec: noSpec, onEngineerReview });
    const button = screen.getByTestId(
      "brief-engineer-review-button",
    ) as HTMLButtonElement;
    // disabled buttons don't fire click, but verify explicitly
    expect(button.disabled).toBe(true);
    // Attempting click on disabled button should not call handler
    try {
      await userEvent.click(button);
    } catch {
      // userEvent may refuse to click disabled buttons — that's expected
    }
    expect(onEngineerReview).not.toHaveBeenCalled();
  });

  it("displays 'Open engineer review' label (not 'Send to engineer')", () => {
    renderPanel({ latestSpec: hasSpec });
    const button = screen.getByTestId("brief-engineer-review-button");
    expect(button.textContent).toContain("Open engineer review");
    expect(button.textContent).not.toContain("Send to engineer");
  });
});
