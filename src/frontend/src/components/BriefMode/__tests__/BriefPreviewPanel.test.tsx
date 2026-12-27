/**
 * BriefPreviewPanel — engineer review & design model action tests
 *
 * Engineer review contract:
 *   - Button disabled when latestSpec.generated === false
 *   - Button enabled when latestSpec.generated === true
 *   - Click calls onEngineerReview when spec is generated
 *   - No enabled no-op button ever rendered
 *   - data-testid="brief-engineer-review-button" always present
 *
 * Design model contract:
 *   - Button disabled when latestSpec.generated === false
 *   - Button enabled when latestSpec.generated === true AND onRunDesignModel is present (required prop)
 *   - Click calls onRunDesignModel when button is enabled
 *   - onRunDesignModel is a required prop — handler absence is a compile-time error
 *   - Running and error states are visible and announced
 */
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BriefPreviewPanel } from "../BriefPreviewPanel";
import type { BriefStats } from "../briefMappingAdapter";
import type { ExtractedProperty } from "../types";
import type { RunConflictCode } from "../useBriefConversation";

const baseStats: BriefStats = {
  floorCount: 2,
  bedroomCount: 3,
  bathroomCount: 2,
  landAreaSqw: 50,
  parkingCount: 1,
  budgetMillion: 2.5,
  orientation: "north",
};

const noSpec = { generated: false, specId: null };
const hasSpec = { generated: true, specId: "spec-001" };

function renderPanel(
  overrides: Partial<{
    latestSpec: { generated: boolean; specId: string | null };
    onEngineerReview: () => void;
    onRunDesignModel: () => void;
    isReadyForCanvas: boolean;
    isRunningDesignModel: boolean;
    designRunError: string | null;
    runConflict: RunConflictCode | null;
  }> = {},
) {
  const onEngineerReview = overrides.onEngineerReview ?? vi.fn();
  const onRunDesignModel = overrides.onRunDesignModel ?? vi.fn();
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
      onRunDesignModel={onRunDesignModel}
      onEngineerReview={onEngineerReview}
      isRunningDesignModel={overrides.isRunningDesignModel ?? false}
      designRunError={overrides.designRunError ?? null}
      runConflict={overrides.runConflict ?? null}
    />,
  );
  return { onEngineerReview, onRunDesignModel, ...result };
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
    expect(screen.getByText(/Generate a spec before running/i)).toBeTruthy();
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

  it("disables the design model action when no spec exists", () => {
    renderPanel({ latestSpec: noSpec });
    const button = screen.getByTestId(
      "brief-run-design-model-button",
    ) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    expect(button.title).toContain("Generate a spec");
  });

  it("runs the design model through the provided handler when spec exists", async () => {
    const onRunDesignModel = vi.fn();
    renderPanel({ latestSpec: hasSpec, onRunDesignModel });
    const button = screen.getByTestId("brief-run-design-model-button");
    await userEvent.click(button);
    expect(onRunDesignModel).toHaveBeenCalledTimes(1);
  });

  it("renders enabled design model button with correct label when spec exists and handler is present", () => {
    renderPanel({ latestSpec: hasSpec, onRunDesignModel: vi.fn() });
    const button = screen.getByTestId(
      "brief-run-design-model-button",
    ) as HTMLButtonElement;
    expect(button.disabled).toBe(false);
    expect(button.textContent).toContain("คำนวณแบบร่าง");
  });

  it("shows a running state while the design model request is pending", () => {
    renderPanel({ latestSpec: hasSpec, isRunningDesignModel: true });
    const button = screen.getByTestId(
      "brief-run-design-model-button",
    ) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    expect(button.getAttribute("aria-busy")).toBe("true");
    expect(button.textContent).toContain("กำลังคำนวณ");
  });

  it("renders design run errors as an alert", () => {
    renderPanel({
      latestSpec: hasSpec,
      designRunError:
        "สร้าง design model ไม่สำเร็จค่ะ โปรดตรวจว่ามี spec ล่าสุดและลองอีกครั้ง",
    });
    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain("สร้าง design model ไม่สำเร็จ");
  });

  it("offers the current design in a new tab only after a plan conflict", () => {
    const link = () =>
      screen.queryByRole("link", { name: "เปิดรุ่นปัจจุบันในแท็บใหม่" });
    const run = () => screen.getByTestId("brief-run-design-model-button");
    renderPanel({ latestSpec: hasSpec, designRunError: "ลองอีกครั้ง" });
    expect(link()).toBeNull();
    expect(run()).toBeEnabled();
    cleanup();

    // A replaced revision cannot be calculated, but a changed plan can be tried again.
    for (const [runConflict, blocked] of [
      ["SPEC_REVISION_SUPERSEDED", true],
      ["PLAN_CHANGED_DURING_RUN", false],
    ] as const) {
      renderPanel({
        latestSpec: hasSpec,
        // The link must not depend on the panel being ready for the canvas.
        isReadyForCanvas: false,
        runConflict,
      });
      expect(link()).toHaveAttribute("href", "/projects/p1/canvas");
      expect(link()).toHaveAttribute("target", "_blank");
      expect((run() as HTMLButtonElement).disabled).toBe(blocked);
      cleanup();
    }
  });
});
