export type ModelTier = "powerful" | "light";
export type AspectRatio = "9:16" | "1:1" | "4:5" | "16:9";
/** Vertical (9:16) framing; other aspect ratios ignore it. */
export type Layout = "auto" | "single" | "split";

export interface CaptionPreset {
  id: string;
  name: string;
  font_family: string;
  font_file: string;
  font_url: string;
  uppercase: boolean;
  italic: boolean;
  fill_mode: "active" | "progressive" | "none";
  box: "none" | "line" | "word";
  max_lines: number;
  max_words: number;
  size_ratio: number;
  outline_ratio: number;
  shadow_ratio: number;
  pop: string;
  colors: { text?: string; active?: string; outline?: string; box?: string; line2?: string };
}

export interface LanguageOption {
  code: string;
  name: string;
}

export interface KeyStatus {
  openai_key_present: boolean;
  openai_key_hint: string;
}

export interface AppConfig {
  openai_key_present: boolean;
  /** Masked hint such as “…abcd”; empty when no key is set. The full key is never returned. */
  openai_key_hint: string;
  models: Record<ModelTier, string>;
  caption_presets: CaptionPreset[];
  genres: string[];
  clip_lengths: string[];
  aspect_ratios: AspectRatio[];
  languages: LanguageOption[];
}

export interface ProbeResult {
  id: string;
  title: string;
  duration: number;
  thumbnail: string;
  platform: "youtube" | "twitch" | "kick" | "other";
  kind: "clip" | "vod";
  uploader: string;
}

export interface UploadedVideo {
  id: string;
  title: string;
  duration: number;
  thumbnail: string;
}

export interface UploadedSrt {
  id: string;
  filename: string;
}

/** The video the user picked, either by URL or by uploading a file. */
export type VideoSource =
  | {
      kind: "url";
      url: string;
      title: string;
      duration: number;
      thumbnail: string;
      platform: ProbeResult["platform"];
      contentKind: ProbeResult["kind"];
      uploader: string;
    }
  | { kind: "upload"; uploadId: string; title: string; duration: number; thumbnail: string };

export interface JobSettings {
  model_tier: ModelTier;
  genre: string;
  clip_length: string;
  max_clips: number;
  auto_zoom: boolean;
  clip_effects: "off" | "podcast" | "podcast-bold";
  specific_moments: string;
  /** Selected window in seconds; null means the whole video. */
  time_range: [number, number] | null;
  aspect_ratio: AspectRatio;
  layout: Layout;
  language: string;
  srt: UploadedSrt | null;
  caption_style: string;
}

export type JobStatus = "queued" | "running" | "done" | "failed";
export type StageId = "download" | "transcribe" | "select" | "render" | "script" | "reels";
export type StageStatus = "pending" | "running" | "done" | "skipped";

export interface Stage {
  id: StageId;
  status: StageStatus;
}

export interface Clip {
  index: number;
  image_slots?: ImageSlot[];
  title: string;
  score: number;
  hook: string;
  start: number;
  end: number;
  duration: number;
  video_url: string;
  thumbnail_url: string;
  download_url: string;
  /** Reels only: Pexels pages of the stock footage used (attribution). */
  credits?: string[];
  /** Number of successful edits; 0 for the original render. */
  version: number;
  /** State of the latest edit of this clip, or null if it was never edited. */
  edit: ClipEdit | null;
}

export type ClipEditStatus = "queued" | "running" | "done" | "failed";

export interface ClipEdit {
  status: ClipEditStatus;
  percent: number;
  message: string;
  error: string | null;
}

/** One caption word of a clip; ``i`` is its index in the job's transcript. */
export interface ClipWord {
  i: number;
  text: string;
  original: string;
  start: number;
  end: number;
}

export interface ClipEditLimits {
  /** Source-time range a clip may use; null when the source length is unknown. */
  bounds: [number, number] | null;
  min_duration: number;
  max_duration: number;
}

export interface ClipWordsResponse extends ClipEditLimits {
  /** False for jobs made before the editor: words become editable after the first re-render. */
  available: boolean;
  words: ClipWord[];
}

export interface ClipEditBody {
  start: number;
  end: number;
  words: { i: number; text: string }[];
  image_slots?: ImageSlot[];
}

/** Image timing uses seconds on the original source, just like clip and word timing. */
export interface ImageSlot {
  start: number;
  end: number;
  query: string;
  image: string | null;
}

export interface JobSummary {
  id: string;
  /** "clips" (long video -> clips) or "reels" (topic -> reels batch). Older jobs have no kind. */
  kind?: "clips" | "reels";
  status: JobStatus;
  stage: StageId | null;
  percent: number;
  message: string;
  stages: Stage[];
  source: { type: "url" | "upload" | "reels"; title: string | null; thumbnail: string | null; duration: number | null };
  error: string | null;
  created_at: string;
  clip_count: number;
  cover: string | null;
}

export interface Job extends JobSummary {
  clips: Clip[];
  options: { aspect_ratio: AspectRatio; caption_style: string };
}

export type ReelBackground = "web" | "stock" | "uploads" | "solid" | "gradient";

export interface ReelsConfig {
  openai_key_present: boolean;
  pexels_key_present: boolean;
  voices: string[];
  default_voice: string;
  backgrounds: ReelBackground[];
  max_count: number;
  topic_min: number;
  topic_max: number;
  clip_exts: string[];
  music_exts: string[];
  max_clip_mb: number;
  max_music_mb: number;
}

export interface UploadedReelClip {
  id: string;
  filename: string;
  duration: number;
}

export interface UploadedMusic {
  id: string;
  filename: string;
}

export interface ReelSettings {
  topic: string;
  count: number;
  language: string;
  voice: string;
  caption_style: string;
  model_tier: ModelTier;
  background: ReelBackground;
  clips: UploadedReelClip[];
  music: UploadedMusic | null;
}
