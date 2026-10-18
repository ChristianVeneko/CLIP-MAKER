import { describe, expect, it } from "vitest";
import { parseHash, routeHash } from "./useHashRoute";

describe("parseHash", () => {
  it("keeps the existing clip routes", () => {
    expect(parseHash("")).toEqual({ name: "create" });
    expect(parseHash("#/job/abcdef123456")).toEqual({ name: "job", id: "abcdef123456" });
    expect(parseHash("#/job/nope")).toEqual({ name: "create" });
  });
  it("adds the reels section and reel jobs", () => {
    expect(parseHash("#/reels")).toEqual({ name: "reels" });
    expect(parseHash("#/reels/abcdef123456")).toEqual({ name: "reel", id: "abcdef123456" });
  });
  it("round-trips through routeHash", () => {
    for (const r of [{ name: "create" }, { name: "reels" }, { name: "job", id: "abcdef123456" }, { name: "reel", id: "abcdef123456" }] as const) {
      expect(parseHash(routeHash(r))).toEqual(r);
    }
  });
});
