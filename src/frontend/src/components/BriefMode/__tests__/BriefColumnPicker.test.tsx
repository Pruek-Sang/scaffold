import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BriefColumnPicker } from "../BriefColumnPicker";

describe("BriefColumnPicker", () => {
  afterEach(cleanup);

  it("defaults to auto preliminary placement without rendering grid buttons", () => {
    render(<BriefColumnPicker floorCount={2} onApplySelection={vi.fn()} />);
    expect(screen.getByTestId("brief-column-picker")).toBeTruthy();
    expect(screen.getByText(/Auto preliminary layout/i)).toBeTruthy();
    expect(screen.queryByTestId("brief-col-node-C2")).toBeNull();
  });

  it("allows toggling column grid heads and submits selection to brief", async () => {
    const onApply = vi.fn();
    render(<BriefColumnPicker floorCount={2} onApplySelection={onApply} />);

    await userEvent.click(
      screen.getByTestId("brief-column-picker-mode-toggle"),
    );
    expect(screen.getByTestId("brief-col-node-C2")).toBeTruthy();

    // Add C2 -> 5 columns selected (C1, C2, C3, C4, C6).
    await userEvent.click(screen.getByTestId("brief-col-node-C2"));
    expect(screen.getByText(/5 columns picked/i)).toBeTruthy();

    await userEvent.click(screen.getByTestId("brief-column-picker-apply"));
    expect(onApply).toHaveBeenCalledTimes(1);
    const [instruction, ids] = onApply.mock.calls[0] ?? [];
    expect(instruction).toContain("C1, C2, C3, C4, C6");
    expect(ids).toEqual(["C1", "C2", "C3", "C4", "C6"]);
  });

  it("enforces minimum 4 bearing columns when deselecting", async () => {
    render(<BriefColumnPicker floorCount={2} onApplySelection={vi.fn()} />);
    await userEvent.click(
      screen.getByTestId("brief-column-picker-mode-toggle"),
    );
    // Initially 4 columns selected; clicking C1 must not drop below 4.
    await userEvent.click(screen.getByTestId("brief-col-node-C1"));
    expect(screen.getByText(/4 columns picked/i)).toBeTruthy();
  });
});
