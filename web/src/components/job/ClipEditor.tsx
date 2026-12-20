import { useEffect, useRef } from "react";
import type { ComponentProps } from "react";
import type { AspectRatio, Clip, ClipEditLimits, ClipWord } from "../../api/types";
import { formatClock, formatDuration } from "../../lib/time";
import { RangeSlider } from "../settings/RangeSlider";
import { ClipImageSlots } from "./ClipImageSlots";

interface Props {
  clip: Clip;
  aspect: AspectRatio;
  limits: ClipEditLimits | null;
  window: [number, number];
  start: number;
  end: number;
  onRange: (start: number, end: number) => void;
  words: ClipWord[];
  wordsAvailable: boolean;
  wordsLoading: boolean;
  wordsError: string | null;
  drafts: Record<number, string>;
  onWordChange: (i: number, text: string) => void;
  rangeError: string | null;
  previewImage: string | null;
  onPreviewTime: (time: number) => void;
  images: Omit<ComponentProps<typeof ClipImageSlots>, "onSeek">;
  imageSaveBlocked: boolean;
  submitting: boolean;
  submitError: string | null;
  onSubmit: () => void;
  onClose: () => void;
}

const MAX_WORD_CHARS = 40;

export function ClipEditor(p: Props) {
  const startRef = useRef<HTMLInputElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  useEffect(() => startRef.current?.focus(), []);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape" && !p.submitting) {
      e.stopPropagation();
      p.onClose();
    }
  };
  const num = (v: string) => (v.trim() === "" ? Number.NaN : Number(v));
  const minGap = p.limits?.min_duration ?? 1;

  return (
    <div className="modal-backdrop" onClick={p.submitting ? undefined : p.onClose}>
      <form
        className="modal editor"
        role="dialog"
        aria-modal="true"
        aria-labelledby="editor-title"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={onKeyDown}
        onSubmit={(e) => {
          e.preventDefault();
          p.onSubmit();
        }}
      >
        <h2 id="editor-title">Editar clip: {p.clip.title}</h2>
        <p className="modal-status">Recorta, corrige los subtítulos y agrega imágenes. Solo se vuelve a renderizar este clip.</p>

        <div className="editor-body">
          <div className="editor-preview" style={{ aspectRatio: p.aspect.replace(":", " / ") }}>
            <video
              ref={videoRef}
              key={p.clip.video_url}
              src={p.clip.video_url}
              poster={p.clip.thumbnail_url}
              controls
              preload="metadata"
              playsInline
              onTimeUpdate={(e) => p.onPreviewTime(e.currentTarget.currentTime)}
              aria-label="Vista previa del clip actual"
            />
            {p.previewImage && <img className="editor-image-preview" src={p.previewImage} alt="Vista previa de imagen de apoyo" />}
          </div>

          <div className="editor-fields">
            <fieldset className="editor-group" disabled={p.images.pending}>
              <legend className="modal-label">Recorte</legend>
              <div className="editor-times">
                <div>
                  <label className="field-label" htmlFor="editor-start">
                    Inicio (segundos)
                  </label>
                  <input
                    ref={startRef}
                    id="editor-start"
                    className="modal-input"
                    type="number"
                    inputMode="decimal"
                    step={0.1}
                    min={0}
                    value={Number.isFinite(p.start) ? p.start : ""}
                    aria-describedby="editor-range-hint"
                    onChange={(e) => p.onRange(num(e.target.value), p.end)}
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="editor-end">
                    Final (segundos)
                  </label>
                  <input
                    id="editor-end"
                    className="modal-input"
                    type="number"
                    inputMode="decimal"
                    step={0.1}
                    min={0}
                    value={Number.isFinite(p.end) ? p.end : ""}
                    aria-describedby="editor-range-hint"
                    onChange={(e) => p.onRange(p.start, num(e.target.value))}
                  />
                </div>
              </div>
              {Number.isFinite(p.start) && Number.isFinite(p.end) && p.end > p.start && (
                <RangeSlider
                  min={p.window[0]}
                  max={p.window[1]}
                  step={0.1}
                  minGap={minGap}
                  value={[p.start, p.end]}
                  onChange={([a, b]) => p.onRange(a, b)}
                />
              )}
              <p id="editor-range-hint" className="modal-hint">
                Original: {formatClock(p.clip.start)}–{formatClock(p.clip.end)} ({formatDuration(p.clip.duration)})
                {p.limits && ` · máximo ${formatDuration(p.limits.max_duration)}`}
              </p>
              {p.rangeError && (
                <p className="error-text" role="alert">
                  {p.rangeError}
                </p>
              )}
            </fieldset>

            <fieldset className="editor-group" disabled={p.images.pending}>
              <legend className="modal-label">Subtítulos</legend>
              {p.wordsLoading && <p className="muted" role="status">Cargando palabras…</p>}
              {p.wordsError && (
                <p className="error-text" role="alert">
                  {p.wordsError}
                </p>
              )}
              {!p.wordsLoading && !p.wordsError && !p.wordsAvailable && (
                <p className="modal-hint">
                  Este trabajo es anterior al editor: guarda primero el recorte y luego podrás corregir las palabras.
                </p>
              )}
              {p.wordsAvailable && !p.wordsError && p.words.length === 0 && !p.wordsLoading && (
                <p className="modal-hint">No hay palabras habladas en este rango.</p>
              )}
              {p.words.length > 0 && (
                <div className="editor-words">
                  {p.words.map((w, n) => {
                    const value = p.drafts[w.i] ?? w.text;
                    const changed = value !== w.original;
                    return (
                      <input
                        key={w.i}
                        className={`word-input${changed ? " is-changed" : ""}`}
                        value={value}
                        maxLength={MAX_WORD_CHARS}
                        spellCheck
                        size={Math.max(3, value.length + 1)}
                        aria-label={`Palabra ${n + 1} en ${formatClock(w.start)}${changed ? ` (original: ${w.original})` : ""}`}
                        title={changed ? `Original: ${w.original}` : formatClock(w.start)}
                        onChange={(e) => p.onWordChange(w.i, e.target.value)}
                      />
                    );
                  })}
                </div>
              )}
              <p className="modal-hint">Deja una palabra vacía para ocultarla. Los tiempos de cada palabra se conservan.</p>
            </fieldset>
            <ClipImageSlots {...p.images} onSeek={(at) => {
              const video = videoRef.current;
              if (video && Number.isFinite(at) && Number.isFinite(video.duration)) {
                video.currentTime = Math.max(0, Math.min(at - p.clip.start, video.duration));
              }
            }} />
          </div>
        </div>

        {p.submitError && (
          <p className="error-text" role="alert">
            {p.submitError}
          </p>
        )}
        <div className="modal-actions">
          <span className="modal-spacer" />
          <button type="button" className="btn" onClick={p.onClose} disabled={p.submitting}>
            Cancelar
          </button>
          <button type="submit" className="btn btn-primary" disabled={p.submitting || !!p.rangeError || p.imageSaveBlocked}>
            {p.submitting ? "Enviando…" : "Guardar y re-renderizar"}
          </button>
        </div>
      </form>
    </div>
  );
}
