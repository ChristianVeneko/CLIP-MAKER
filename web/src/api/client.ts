import { buildCreateReelsBody } from "../lib/reels";
import type {
  AppConfig,
  Clip,
  ClipEditBody,
  ClipWordsResponse,
  ImageSlot,
  Job,
  JobSettings,
  JobSummary,
  KeyStatus,
  ProbeResult,
  ReelSettings,
  ReelsConfig,
  UploadedMusic,
  UploadedReelClip,
  UploadedSrt,
  UploadedVideo,
  VideoSource,
} from "./types";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch {
    throw new ApiError("No se pudo conectar con el servidor.", 0);
  }
  if (!res.ok) {
    let detail = `Error ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) detail = body.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {
      /* keep the generic message */
    }
    throw new ApiError(detail, res.status);
  }
  return (await res.json()) as T;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

function fileForm(file: File): RequestInit {
  const form = new FormData();
  form.append("file", file);
  return { method: "POST", body: form };
}

/** Maps the UI state to the body of POST /api/jobs. */
export function buildCreateJobBody(source: VideoSource, s: JobSettings) {
  return {
    source:
      source.kind === "url"
        ? {
            type: "url",
            url: source.url,
            title: source.title,
            thumbnail: source.thumbnail,
            duration: source.duration,
            platform: source.platform,
            uploader: source.uploader,
          }
        : { type: "upload", upload_id: source.uploadId, title: source.title, duration: source.duration },
    model_tier: s.model_tier,
    genre: s.genre,
    clip_length: s.clip_length,
    max_clips: s.max_clips,
    auto_zoom: s.auto_zoom,
    clip_effects: s.clip_effects,
    specific_moments: s.specific_moments,
    time_range: s.time_range,
    aspect_ratio: s.aspect_ratio,
    layout: s.layout,
    language: s.language,
    srt_upload_id: s.srt?.id ?? null,
    caption_style: s.caption_style,
  };
}

export const api = {
  saveOpenAiKey: (key: string) =>
    request<KeyStatus>("/api/settings/openai-key", { ...json({ key }), method: "PUT" }),
  deleteOpenAiKey: () => request<KeyStatus>("/api/settings/openai-key", { method: "DELETE" }),
  config: () => request<AppConfig>("/api/config"),
  probe: (url: string) => request<ProbeResult>("/api/probe", json({ url })),
  uploadVideo: (file: File) => request<UploadedVideo>("/api/uploads/video", fileForm(file)),
  uploadSrt: (file: File) => request<UploadedSrt>("/api/uploads/srt", fileForm(file)),
  createJob: (source: VideoSource, settings: JobSettings) =>
    request<Job>("/api/jobs", json(buildCreateJobBody(source, settings))),
  job: (id: string) => request<Job>(`/api/jobs/${id}`),
  retryJob: (id: string) => request<Job>(`/api/jobs/${id}/retry`, { method: "POST" }),
  jobs: () => request<JobSummary[]>("/api/jobs"),
  clips: (id: string) => request<Clip[]>(`/api/jobs/${id}/clips`),
  clipWords: (id: string, index: number, range?: [number, number]) =>
    request<ClipWordsResponse>(
      `/api/jobs/${id}/clips/${index}/words` + (range ? `?start=${range[0]}&end=${range[1]}` : ""),
    ),
  editClip: (id: string, index: number, body: ClipEditBody) =>
    request<Job>(`/api/jobs/${id}/clips/${index}/edit`, json(body)),
  uploadClipImage: (id: string, index: number, file: File) =>
    request<{ image: string }>(`/api/jobs/${id}/clips/${index}/images`, fileForm(file)),
  suggestClipImages: (id: string, index: number, body: ClipEditBody) =>
    request<ImageSlot[]>(`/api/jobs/${id}/clips/${index}/image-suggestions`, json(body)),
  reelsConfig: () => request<ReelsConfig>("/api/reels/config"),
  uploadReelClip: (file: File) => request<UploadedReelClip>("/api/reels/uploads/clip", fileForm(file)),
  uploadReelMusic: (file: File) => request<UploadedMusic>("/api/reels/uploads/music", fileForm(file)),
  createReels: (settings: ReelSettings) => request<Job>("/api/reels", json(buildCreateReelsBody(settings))),
  reels: () => request<JobSummary[]>("/api/reels"),
};
