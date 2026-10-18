import { describe, expect, it } from "vitest";
import type { Clip, ClipWord, Job } from "../api/types";
import { buildEditBody, editWindow, hasActiveEdits, rangeError } from "./clipEdit";

const LIMITS = { bounds: [0, 600] as [number, number], min_duration: 1, max_duration: 90 };

describe("rangeError", () => {
  it("accepts a valid range", () => {
    expect(rangeError(10, 40, LIMITS)).toBeNull();
  });
  it("rejects invalid ranges with Spanish messages", () => {
    expect(rangeError(Number.NaN, 40, LIMITS)).toMatch(/números/);
    expect(rangeError(-1, 40, LIMITS)).toMatch(/negativo/);
    expect(rangeError(40, 40, LIMITS)).toMatch(/antes del final/);
    expect(rangeError(10, 10.5, LIMITS)).toMatch(/al menos 1 s/);
    expect(rangeError(0, 120, LIMITS)).toMatch(/90 s/);
    expect(rangeError(590, 620, LIMITS)).toMatch(/duración del video/);
  });
  it("skips the bounds check when the source length is unknown", () => {
    expect(rangeError(1000, 1030, { ...LIMITS, bounds: null })).toBeNull();
  });
});

describe("buildEditBody", () => {
  const words: ClipWord[] = [
    { i: 4, text: "hola", original: "hola", start: 10, end: 10.5 },
    { i: 5, text: "mundo", original: "mundo", start: 10.5, end: 11 },
    { i: 6, text: "era", original: "es", start: 11, end: 11.5 },
  ];
  it("sends only words whose text differs from the stored text", () => {
    const drafts = { 4: "hola", 5: "planeta", 6: "era" };
    expect(buildEditBody(10, 12, words, drafts)).toEqual({ start: 10, end: 12, words: [{ i: 5, text: "planeta" }] });
  });
  it("rounds times to milliseconds", () => {
    expect(buildEditBody(10.12345, 12.98765, [], {})).toEqual({ start: 10.123, end: 12.988, words: [] });
  });
});

describe("editWindow", () => {
  it("pads the clip by a minute inside the source bounds", () => {
    expect(editWindow(30, 60, [0, 600])).toEqual([0, 120]);
    expect(editWindow(300, 330, [0, 350])).toEqual([240, 350]);
    expect(editWindow(300, 330, null)).toEqual([240, 390]);
  });
});

describe("hasActiveEdits", () => {
  const clip = (status: string | null) => ({ edit: status ? { status, percent: 0, message: "", error: null } : null }) as Clip;
  it("is true while any clip edit is queued or running", () => {
    expect(hasActiveEdits({ clips: [clip(null), clip("running")] } as Job)).toBe(true);
    expect(hasActiveEdits({ clips: [clip("queued")] } as Job)).toBe(true);
    expect(hasActiveEdits({ clips: [clip("done"), clip("failed")] } as Job)).toBe(false);
    expect(hasActiveEdits({} as Job)).toBe(false);
  });
});
