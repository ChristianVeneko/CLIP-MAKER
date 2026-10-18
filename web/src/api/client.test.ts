import { describe, expect, it } from "vitest";

import { defaultSettings } from "../lib/validation";
import { buildCreateJobBody } from "./client";
import type { VideoSource } from "./types";

const upload: VideoSource = { kind: "upload", uploadId: "u1", title: "t", duration: 60, thumbnail: "" };

describe("buildCreateJobBody", () => {
  it("sends the selected vertical layout", () => {
    const body = buildCreateJobBody(upload, { ...defaultSettings(), layout: "split" });
    expect(body.layout).toBe("split");
  });

  it("keeps the aspect ratio field", () => {
    expect(buildCreateJobBody(upload, defaultSettings()).aspect_ratio).toBe(defaultSettings().aspect_ratio);
  });
});
