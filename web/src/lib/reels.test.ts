import { describe, expect, it } from "vitest";
import type { ReelsConfig } from "../api/types";
import { buildCreateReelsBody, checkReelUpload, defaultReelSettings, reelBlocker } from "./reels";

const cfg: ReelsConfig = {
  openai_key_present: true,
  pexels_key_present: true,
  voices: ["coral", "nova"],
  default_voice: "coral",
  backgrounds: ["web", "stock", "uploads", "solid", "gradient"],
  max_count: 10,
  topic_min: 3,
  topic_max: 200,
  clip_exts: [".mov", ".mp4"],
  music_exts: [".mp3", ".wav"],
  max_clip_mb: 300,
  max_music_mb: 50,
};

const ready = { ...defaultReelSettings(cfg), topic: "datos del espacio" };

describe("defaultReelSettings", () => {
  it("defaults to real web footage, which needs no Pexels key", () => {
    expect(defaultReelSettings(cfg).background).toBe("web");
    expect(defaultReelSettings({ ...cfg, pexels_key_present: false }).background).toBe("web");
    expect(reelBlocker({ ...defaultReelSettings({ ...cfg, pexels_key_present: false }), topic: "datos del espacio" },
      { ...cfg, pexels_key_present: false })).toBeNull();
    expect(defaultReelSettings(cfg)).toMatchObject({ count: 3, language: "es", voice: "coral", caption_style: "mozi" });
  });
});

describe("reelBlocker", () => {
  it("allows a valid request", () => {
    expect(reelBlocker(ready, cfg)).toBeNull();
  });
  it("requires the OpenAI key", () => {
    expect(reelBlocker(ready, { ...cfg, openai_key_present: false })).toMatch(/OpenAI/);
  });
  it("validates the topic length and the count", () => {
    expect(reelBlocker({ ...ready, topic: "  ab " }, cfg)).toMatch(/tema/);
    expect(reelBlocker({ ...ready, topic: "x".repeat(201) }, cfg)).toMatch(/200/);
    expect(reelBlocker({ ...ready, count: 0 }, cfg)).toMatch(/1 y 10/);
    expect(reelBlocker({ ...ready, count: 11 }, cfg)).toMatch(/1 y 10/);
  });
  it("explains the degraded mode without Pexels", () => {
    expect(reelBlocker({ ...ready, background: "stock" }, { ...cfg, pexels_key_present: false })).toMatch(/PEXELS_API_KEY/);
    expect(reelBlocker({ ...ready, background: "gradient" }, { ...cfg, pexels_key_present: false })).toBeNull();
  });
  it("needs at least one clip for the uploads background", () => {
    expect(reelBlocker({ ...ready, background: "uploads" }, cfg)).toMatch(/clip/);
    const clips = [{ id: "abc", filename: "a.mp4", duration: 3 }];
    expect(reelBlocker({ ...ready, background: "uploads", clips }, cfg)).toBeNull();
  });
});

describe("buildCreateReelsBody", () => {
  it("maps settings and only sends clips for the uploads background", () => {
    const clips = [{ id: "abc", filename: "a.mp4", duration: 3 }];
    const music = { id: "def", filename: "m.mp3" };
    expect(buildCreateReelsBody({ ...ready, topic: "  tema  ", clips, music })).toEqual({
      topic: "tema",
      count: 3,
      language: "es",
      voice: "coral",
      caption_style: "mozi",
      model_tier: "powerful",
      background: "web",
      clip_upload_ids: [],
      music_upload_id: "def",
    });
    expect(buildCreateReelsBody({ ...ready, background: "uploads", clips }).clip_upload_ids).toEqual(["abc"]);
  });
});

describe("checkReelUpload", () => {
  it("checks extension and size before uploading", () => {
    expect(checkReelUpload({ name: "a.MP4", size: 10 }, "clip", cfg)).toBeNull();
    expect(checkReelUpload({ name: "a.exe", size: 10 }, "clip", cfg)).toMatch(/\.mp4/);
    expect(checkReelUpload({ name: "m.mp3", size: 51 * 1024 * 1024 }, "music", cfg)).toMatch(/50 MB/);
  });
});
