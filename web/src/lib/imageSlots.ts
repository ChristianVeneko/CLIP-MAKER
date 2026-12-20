import type { ImageSlot } from "../api/types";

export const MAX_IMAGE_SLOTS = 6;
const MIN_SECONDS = 0.2 - 1e-6;

export function googleImagesUrl(query: string): string {
  return `https://www.google.com/search?${new URLSearchParams({ tbm: "isch", q: query })}`;
}

export function imageAt(slots: ImageSlot[], time: number): string | null {
  return slots.find((s) => s.image && time >= s.start && time < s.end)?.image ?? null;
}

export function slotError(slots: ImageSlot[], start: number, end: number): string | null {
  let previousEnd = start;
  for (const slot of [...slots].sort((a, b) => a.start - b.start)) {
    if (!Number.isFinite(slot.start) || !Number.isFinite(slot.end) ||
        slot.start < start || slot.end > end || slot.end - slot.start < MIN_SECONDS) {
      return "Cada imagen debe durar al menos 0,2 s y quedar dentro del recorte.";
    }
    if (slot.start < previousEnd) return "Los espacios de imagen no pueden superponerse.";
    previousEnd = slot.end;
  }
  return null;
}

export function freeImageSlot(slots: ImageSlot[], at: number, start: number, end: number): ImageSlot | null {
  if (slots.length >= MAX_IMAGE_SLOTS || slotError(slots, start, end)) return null;
  for (const initial of [Math.max(start, at), start]) {
    let cursor = initial;
    for (const slot of [...slots, { start: end, end }].sort((a, b) => a.start - b.start)) {
      if (slot.end < cursor) continue;
      if (slot.start - cursor >= MIN_SECONDS) {
        return { start: cursor, end: Math.min(slot.start, cursor + 2.5), query: "", image: null };
      }
      cursor = Math.max(cursor, slot.end);
    }
  }
  return null;
}

export function jobImageUrl(jobId: string, image: string): string {
  return `/api/jobs/${encodeURIComponent(jobId)}/media/${encodeURIComponent(image)}`;
}
