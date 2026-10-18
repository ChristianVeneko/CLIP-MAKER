import type { ReelSettings, ReelsConfig } from "../api/types";

export function defaultReelSettings(cfg: ReelsConfig): ReelSettings {
  return {
    topic: "",
    count: 3,
    language: "es",
    voice: cfg.default_voice,
    caption_style: "mozi",
    model_tier: "powerful",
    background: "web",
    clips: [],
    music: null,
  };
}

export const WEB_SOURCES_HINT =
  "Busca en YouTube momentos reales de cada idea y fotos en Wikimedia Commons (si falta algo, usa Pexels o un degradado). Los videos de YouTube tienen derechos de autor: úsalos para ti; si los publicas pueden silenciarlos o retirarlos.";

export const NO_PEXELS_MESSAGE =
  "Sin PEXELS_API_KEY no hay videos de stock: usa tus propios clips o un fondo generado (degradado o color sólido).";

/** Returns a Spanish reason why the reels cannot be generated yet, or null when they can. */
export function reelBlocker(s: ReelSettings, cfg: ReelsConfig): string | null {
  if (!cfg.openai_key_present) {
    return "Los reels necesitan la clave de OpenAI para escribir el guion y generar la voz. Configúrala en Ajustes.";
  }
  const topic = s.topic.trim();
  if (topic.length < cfg.topic_min) return `Escribe un tema de al menos ${cfg.topic_min} caracteres.`;
  if (topic.length > cfg.topic_max) return `El tema no puede superar los ${cfg.topic_max} caracteres.`;
  if (!Number.isInteger(s.count) || s.count < 1 || s.count > cfg.max_count) {
    return `Elige entre 1 y ${cfg.max_count} reels.`;
  }
  if (s.background === "stock" && !cfg.pexels_key_present) return NO_PEXELS_MESSAGE;
  if (s.background === "uploads" && s.clips.length === 0) return "Sube al menos un clip para usar tus propios videos.";
  return null;
}

/** Maps the UI state to the body of POST /api/reels. */
export function buildCreateReelsBody(s: ReelSettings) {
  return {
    topic: s.topic.trim(),
    count: s.count,
    language: s.language,
    voice: s.voice,
    caption_style: s.caption_style,
    model_tier: s.model_tier,
    background: s.background,
    clip_upload_ids: s.background === "uploads" ? s.clips.map((c) => c.id) : [],
    music_upload_id: s.music?.id ?? null,
  };
}

/** Client-side check before uploading (the server validates again). */
export function checkReelUpload(file: { name: string; size: number }, kind: "clip" | "music", cfg: ReelsConfig): string | null {
  const exts = kind === "clip" ? cfg.clip_exts : cfg.music_exts;
  const maxMb = kind === "clip" ? cfg.max_clip_mb : cfg.max_music_mb;
  const dot = file.name.lastIndexOf(".");
  const ext = dot >= 0 ? file.name.slice(dot).toLowerCase() : "";
  if (!exts.includes(ext)) return `Formato no admitido. Usa: ${exts.join(", ")}`;
  if (file.size > maxMb * 1024 * 1024) return `El archivo supera el límite de ${maxMb} MB.`;
  return null;
}
