import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { AspectRatio, Clip, ClipEditBody, ClipWordsResponse } from "../api/types";
import { ClipEditor } from "../components/job/ClipEditor";
import { buildEditBody, editWindow, rangeError } from "../lib/clipEdit";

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
  const bounds = data?.bounds ?? null;
  const base = useMemo(() => editWindow(clip.start, clip.end, bounds), [clip.start, clip.end, bounds?.[0], bounds?.[1]]);
  // Typed values may go past the default window; widen it so the slider thumbs stay visible.
  const sliderWindow: [number, number] = [
    Number.isFinite(start) ? Math.min(base[0], Math.floor(start)) : base[0],
    Number.isFinite(end) ? Math.max(base[1], Math.ceil(end)) : base[1],
  ];

  const submit = async () => {
    if (error) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      await onSubmit(clip.index, buildEditBody(start, end, data?.words ?? [], drafts));
      onClose();
    } catch (e) {
      setSubmitError((e as Error).message);
      setSubmitting(false);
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
      submitting={submitting}
      submitError={submitError}
      onSubmit={submit}
      onClose={onClose}
    />
  );
}
