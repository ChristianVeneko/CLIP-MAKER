import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import type { AspectRatio, Clip, ClipEditBody, ClipWordsResponse, ImageSlot } from "../api/types";
import { ClipEditor } from "../components/job/ClipEditor";
import type { DraftImageSlot } from "../components/job/ClipImageSlots";
import { buildEditBody, editWindow, rangeError } from "../lib/clipEdit";
import { freeImageSlot, imageAt, jobImageUrl, MAX_IMAGE_SLOTS, slotError } from "../lib/imageSlots";

interface Props {
  jobId: string;
  clip: Clip;
  aspect: AspectRatio;
  onSubmit: (index: number, body: ClipEditBody) => Promise<void>;
  onClose: () => void;
}

const WORDS_DEBOUNCE_MS = 350;

export function ClipEditorContainer({ jobId, clip, aspect, onSubmit, onClose }: Props) {
  const [start, setStart] = useState(clip.start);
  const [end, setEnd] = useState(clip.end);
  const [drafts, setDrafts] = useState<Record<number, string>>({});
  const [data, setData] = useState<ClipWordsResponse | null>(null);
  const [wordsLoading, setWordsLoading] = useState(true);
  const [wordsError, setWordsError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [slots, setSlots] = useState<DraftImageSlot[]>(() => (clip.image_slots ?? []).map((slot, id) => ({ ...slot, id })));
  const nextSlotId = useRef(clip.image_slots?.length ?? 0);
  const [previewTime, setPreviewTime] = useState(clip.start);
  const [imagePending, setImagePending] = useState(false);
  const [imageMessage, setImageMessage] = useState<string | null>(null);
  const [imageNotice, setImageNotice] = useState<string | null>(null);

  // Restore focus to whatever opened the editor (the clip's "Editar" button).
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    return () => opener?.focus?.();
  }, []);

  // Reload the words for the current range (debounced while dragging the slider).
  useEffect(() => {
    if (!(Number.isFinite(start) && Number.isFinite(end) && end > start)) return;
    let cancelled = false;
    setWordsLoading(true);
    const timer = setTimeout(async () => {
      try {
        const next = await api.clipWords(jobId, clip.index, [start, end]);
        if (cancelled) return;
        setData(next);
        setWordsError(null);
      } catch (e) {
        if (!cancelled) setWordsError((e as Error).message);
      } finally {
        if (!cancelled) setWordsLoading(false);
      }
    }, WORDS_DEBOUNCE_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [jobId, clip.index, start, end]);

  const limits = data && { bounds: data.bounds, min_duration: data.min_duration, max_duration: data.max_duration };
  const error = limits ? rangeError(start, end, limits) : null;
  const imageError = slotError(slots, start, end);
  const previewImage = imageAt(slots, previewTime);
  const bounds = data?.bounds ?? null;
  const base = useMemo(() => editWindow(clip.start, clip.end, bounds), [clip.start, clip.end, bounds?.[0], bounds?.[1]]);
  // Typed values may go past the default window; widen it so the slider thumbs stay visible.
  const sliderWindow: [number, number] = [
    Number.isFinite(start) ? Math.min(base[0], Math.floor(start)) : base[0],
    Number.isFinite(end) ? Math.max(base[1], Math.ceil(end)) : base[1],
  ];

  const submit = async () => {
    if (error || imageError || imagePending) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const body = buildEditBody(start, end, data?.words ?? [], drafts);
      if (slots.length || clip.image_slots !== undefined) {
        body.image_slots = slots.map(({ start, end, query, image }) => ({ start, end, query, image }));
      }
      await onSubmit(clip.index, body);
      onClose();
    } catch (e) {
      setSubmitError((e as Error).message);
      setSubmitting(false);
    }
  };

  const updateSlot = (id: number, update: Partial<ImageSlot>) => {
    setSlots((current) => current.map((slot) => slot.id === id ? { ...slot, ...update } : slot));
  };

  const addSlot = () => {
    const slot = freeImageSlot(slots, previewTime, start, end);
    setImageNotice(null);
    setImageMessage(slot ? null : "No queda espacio libre en este recorte.");
    if (slot) setSlots([...slots, { ...slot, id: nextSlotId.current++ }]);
  };

  const suggest = async () => {
    if (wordsLoading || imagePending) return;
    setImagePending(true);
    setImageMessage(null);
    setImageNotice(null);
    try {
      const proposed = await api.suggestClipImages(jobId, clip.index, buildEditBody(start, end, data?.words ?? [], drafts));
      const next = [...slots];
      for (const slot of proposed) {
        if (next.length >= MAX_IMAGE_SLOTS) break;
        if (!slotError([...next, slot], start, end)) next.push({ ...slot, id: nextSlotId.current++ });
      }
      setSlots(next);
      if (next.length === slots.length) setImageNotice("No hay sugerencias nuevas para los espacios libres de este recorte.");
    } catch (e) {
      setImageMessage((e as Error).message);
    } finally {
      setImagePending(false);
    }
  };

  const upload = async (id: number, file: File) => {
    if (imagePending) return;
    setImagePending(true);
    setImageMessage(null);
    setImageNotice(null);
    try {
      const result = await api.uploadClipImage(jobId, clip.index, file);
      updateSlot(id, { image: result.image });
    } catch (e) {
      setImageMessage((e as Error).message);
    } finally {
      setImagePending(false);
    }
  };

  return (
    <ClipEditor
      clip={clip}
      aspect={aspect}
      limits={limits}
      window={sliderWindow}
      start={start}
      end={end}
      onRange={(a, b) => {
        setStart(a);
        setEnd(b);
      }}
      words={data?.words ?? []}
      wordsAvailable={data?.available ?? true}
      wordsLoading={wordsLoading}
      wordsError={wordsError}
      drafts={drafts}
      onWordChange={(i, text) => setDrafts((d) => ({ ...d, [i]: text }))}
      rangeError={error}
      previewImage={previewImage ? jobImageUrl(jobId, previewImage) : null}
      onPreviewTime={(time) => setPreviewTime(clip.start + time)}
      images={{
        jobId, slots, start, end, pending: imagePending || submitting, disabled: !limits || !!error,
        error: imageError || imageMessage, notice: imageNotice, onSuggest: suggest, onAdd: addSlot,
        onUpdate: updateSlot, onUpload: upload, onRemove: (id) => setSlots((current) => current.filter((slot) => slot.id !== id)),
      }}
      imageSaveBlocked={imagePending || !!imageError}
      submitting={submitting}
      submitError={submitError}
      onSubmit={submit}
      onClose={onClose}
    />
  );
}
