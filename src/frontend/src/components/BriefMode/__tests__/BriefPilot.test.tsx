import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { BriefConfigurator } from "../BriefConfigurator";
import type { CardPreview } from "../../../services/scaffoldApi";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it.each(["SC-1F-MUJI", "SC-2F-HIP"] as const)(
  "keeps %s image-only and clears consent after changes",
  async (id) => {
    const original = Object.getOwnPropertyDescriptor(
      HTMLDialogElement.prototype,
      "showModal",
    );
    const close = Object.getOwnPropertyDescriptor(
      HTMLDialogElement.prototype,
      "close",
    );
    Object.defineProperty(HTMLDialogElement.prototype, "showModal", {
      configurable: true,
      value: function (this: HTMLDialogElement) {
        this.open = true;
      },
    });
    Object.defineProperty(HTMLDialogElement.prototype, "close", {
      configurable: true,
      value: function (this: HTMLDialogElement) {
        this.open = false;
      },
    });
    try {
      const pilot = {
        archetype_id: id,
        catalog_version: "1.0.1",
        frame_study: "fixed-frame-1217-v1",
        footprint_width_m: 10.5,
        footprint_depth_m: 10.5,
      } as const;
      const preview: CardPreview = {
        rows: [],
        area: null,
        conflicts: [],
        unresolved: [],
        review: {
          required: 0,
          confirmed: [],
          missing: [],
          draft: [],
          questions: [],
          effects: [],
          preliminary: true,
          pilot,
        },
      };
      const submit = vi.fn();
      render(
        <BriefConfigurator
          inputValue="test"
          isPending={false}
          previewCards={async () => preview}
          submitCards={submit}
        />,
      );
      const click = (name: string) =>
        fireEvent.click(screen.getByRole("button", { name }));
      click("ปรับแบบด้วยการ์ด");
      await waitFor(() =>
        expect(
          (
            screen.getByRole("button", {
              name: "ทวนผลกระทบ",
            }) as HTMLButtonElement
          ).disabled,
        ).toBe(false),
      );
      click("ทวนผลกระทบ");
      const off = () =>
        screen.getByRole("radio", {
          name: "ใช้ภาพอ้างอิงเท่านั้น",
        }) as HTMLInputElement;
      expect(off().checked).toBe(true);
      expect(
        screen.getByText(/PRELIMINARY \/ NOT FOR CONSTRUCTION/),
      ).toBeTruthy();
      expect(Boolean(screen.queryByText(/170\.50/))).toBe(id === "SC-2F-HIP");
      fireEvent.click(screen.getByRole("radio", { name: /จอดซ้าย/ }));
      click("กลับไปแก้");
      click("ทวนผลกระทบ");
      expect(off().checked).toBe(true);
      expect(submit).not.toHaveBeenCalled();
      fireEvent.click(screen.getByRole("radio", { name: /จอดขวา/ }));
      click("ยืนยันส่งร่าง");
      expect(submit).toHaveBeenCalledOnce();
      expect(submit.mock.calls[0]?.[4]).toEqual({
        ...pilot,
        area_policy: "measured_preliminary",
        mirror_x: true,
      });
    } finally {
      cleanup();
      if (original)
        Object.defineProperty(
          HTMLDialogElement.prototype,
          "showModal",
          original,
        );
      else Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal");
      if (close)
        Object.defineProperty(HTMLDialogElement.prototype, "close", close);
      else Reflect.deleteProperty(HTMLDialogElement.prototype, "close");
    }
  },
);
