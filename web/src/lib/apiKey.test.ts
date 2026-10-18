import { describe, expect, it } from "vitest";
import { validateApiKey } from "./apiKey";

describe("validateApiKey", () => {
  it("accepts a trimmed sk- key", () => {
    expect(validateApiKey("  sk-abc123  ")).toBeNull();
  });
  it("rejects empty input", () => {
    expect(validateApiKey("   ")).toMatch(/clave/i);
  });
  it("rejects keys without the sk- prefix", () => {
    expect(validateApiKey("abc123")).toMatch(/sk-/);
  });
  it("rejects keys containing whitespace", () => {
    expect(validateApiKey("sk-abc 123")).toMatch(/espacios/i);
  });
});
