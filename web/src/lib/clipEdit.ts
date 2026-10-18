import type { ClipEditBody, ClipEditLimits, ClipWord, Job } from "../api/types";

const EPS = 1e-6;
/** Seconds of context shown around the clip in the trim slider. */
export const WINDOW_PAD = 60;

/** Client-side mirror of the server range validation (the server stays authoritative). */
export function rangeError(start: number, end: number, limits: ClipEditLimits): string | null {
  if (!Number.isFinite(start) || !Number.isFinite(end)) return "El inicio y el final deben ser números válidos.";
  if (start < 0) return "El inicio no puede ser negativo.";
  if (start >= end) return "El inicio debe ser antes del final.";
  const length = end - start;
  if (length < limits.min_duration) return `El clip debe durar al menos ${limits.min_duration} s.`;
  if (length > limits.max_duration + EPS) return `El clip no puede durar más de ${limits.max_duration} s.`;
  if (limits.bounds) {
    const [lo, hi] = limits.bounds;
    if (lo > 0 && start < lo - EPS) return "El clip queda fuera del fragmento procesado del video.";
    if (end > hi + EPS) return `El final supera la duración del video (${hi.toFixed(1)} s).`;
  }
  return null;
}

const ms = (v: number) => Math.round(v * 1000) / 1000;

/** Request body: the new range plus only the words whose text changed. */
export function buildEditBody(
  start: number,
  end: number,
  words: ClipWord[],
  drafts: Record<number, string>,
): ClipEditBody {
  const changed = words
    .filter((w) => drafts[w.i] !== undefined && drafts[w.i] !== w.text)
    .map((w) => ({ i: w.i, text: drafts[w.i] }));
  return { start: ms(start), end: ms(end), words: changed };
}

/** Slider range: the clip plus some context, clamped to the source bounds. */
export function editWindow(start: number, end: number, bounds: [number, number] | null): [number, number] {
  const lo = Math.max(bounds ? bounds[0] : 0, Math.floor(start - WINDOW_PAD));
  const hi = Math.ceil(end + WINDOW_PAD);
  return [lo, bounds ? Math.min(bounds[1], hi) : hi];
}

/** True while any clip of the job is being re-rendered (keeps the job polling). */
export function hasActiveEdits(job: Job): boolean {
  return (job.clips ?? []).some((c) => c.edit?.status === "queued" || c.edit?.status === "running");
}
