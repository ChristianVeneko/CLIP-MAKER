import { describe, expect, it } from "vitest";
import { LAYOUT_OPTIONS, layoutApplies, layoutHint } from "./layout";
import { defaultSettings } from "./validation";

describe("layout", () => {
  it("defaults to auto", () => {
    expect(defaultSettings().layout).toBe("auto");
  });
  it("offers auto, single and split", () => {
    expect(LAYOUT_OPTIONS.map((o) => o.value)).toEqual(["auto", "single", "split"]);
  });
  it("only applies to 9:16", () => {
    expect(layoutApplies("9:16")).toBe(true);
    for (const a of ["1:1", "4:5", "16:9"] as const) {
      expect(layoutApplies(a)).toBe(false);
      expect(layoutHint(a)).toMatch(/Solo aplica a 9:16/);
    }
  });
});
