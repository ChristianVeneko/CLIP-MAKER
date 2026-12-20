import { describe, expect, it } from "vitest";
import { freeImageSlot, googleImagesUrl, imageAt, slotError } from "./imageSlots";

const slot = { start: 10, end: 13, image: "photo.jpg", query: "Anuel AA + concierto" };

describe("clip image slots", () => {
  it("opens only Google Images with the suggested query encoded", () => {
    const url = new URL(googleImagesUrl(slot.query));
    expect(url.origin).toBe("https://www.google.com");
    expect(url.searchParams.get("tbm")).toBe("isch");
    expect(url.searchParams.get("q")).toBe(slot.query);
  });

  it("previews only filled slots within their half-open source intervals", () => {
    expect(imageAt([slot], 9.9)).toBeNull();
    expect(imageAt([slot], 10)).toBe("photo.jpg");
    expect(imageAt([slot], 13)).toBeNull();
    expect(imageAt([{ ...slot, image: null }], 11)).toBeNull();
  });

  it("adds into a free range and rejects overlapping or out-of-range timings", () => {
    expect(freeImageSlot([slot], 11, 10, 20)).toEqual({ start: 13, end: 15.5, query: "", image: null });
    expect(slotError([slot, { ...slot, start: 12, end: 15 }], 10, 20)).toMatch(/superponerse/);
    expect(slotError([slot], 11, 20)).toMatch(/recorte/);
    expect(slotError([slot, { ...slot, start: 13, end: 20 }], 10, 20)).toBeNull();
  });
});
