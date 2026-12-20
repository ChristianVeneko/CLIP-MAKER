import type { ImageSlot } from "../../api/types";
import { googleImagesUrl, jobImageUrl, MAX_IMAGE_SLOTS } from "../../lib/imageSlots";

export type DraftImageSlot = ImageSlot & { id: number };

interface Props {
  jobId: string;
  slots: DraftImageSlot[];
  start: number;
  end: number;
  pending: boolean;
  disabled: boolean;
  error: string | null;
  notice: string | null;
  onSuggest: () => void;
  onAdd: () => void;
  onUpdate: (id: number, update: Partial<ImageSlot>) => void;
  onRemove: (id: number) => void;
  onUpload: (id: number, file: File) => void;
  onSeek: (at: number) => void;
}

export function ClipImageSlots(p: Props) {
  const full = p.slots.length >= MAX_IMAGE_SLOTS;
  const timing = (id: number, field: "start" | "end", value: number) => (
    <input
      className="modal-input"
      type="number"
      inputMode="decimal"
      step="any"
      min={p.start}
      max={p.end}
      value={Number.isFinite(value) ? value : ""}
      onChange={(e) => p.onUpdate(id, { [field]: e.currentTarget.valueAsNumber })}
    />
  );
  return (
    <fieldset className="editor-group image-slots" disabled={p.pending}>
      <legend className="modal-label">Imágenes de apoyo</legend>
      <p className="modal-hint">
        Elige y sube tus imágenes (JPEG o PNG, hasta 8 MB). Los espacios vacíos no aparecen en el video.
        Los tiempos se cuentan desde el inicio del video original.
      </p>
      <div className="image-slot-actions">
        <button className="btn" type="button" disabled={p.disabled || full} onClick={p.onSuggest}>
          {p.pending ? "Procesando…" : "Sugerir imágenes"}
        </button>
        <button className="btn" type="button" disabled={p.disabled || full} onClick={p.onAdd}>
          Agregar espacio
        </button>
      </div>
      <p className="modal-hint">Al sugerir imágenes, solo se envía el texto del recorte a OpenAI.</p>
      {p.error && <p role="alert" className="error-text">{p.error}</p>}
      {p.notice && <p role="status" className="modal-hint">{p.notice}</p>}
      {p.slots.map((s, i) => (
        <div className="image-slot" key={s.id}>
          <div className="image-slot-actions">
            <strong>Imagen {i + 1}</strong>
            <button className="btn" type="button" onClick={() => p.onSeek(s.start)}>Ir al momento</button>
            <button className="btn" type="button" onClick={() => p.onRemove(s.id)}>Eliminar espacio</button>
          </div>
          <div className="editor-times">
            <label className="field-label">Inicio (s){timing(s.id, "start", s.start)}</label>
            <label className="field-label">Final (s){timing(s.id, "end", s.end)}</label>
          </div>
          <label className="field-label">
            Qué buscar
            <input className="modal-input" maxLength={160} placeholder="Por ejemplo, Anuel AA en concierto"
              value={s.query} onChange={(e) => p.onUpdate(s.id, { query: e.currentTarget.value })} />
          </label>
          {s.query.trim() &&
            <a href={googleImagesUrl(s.query)} target="_blank" rel="noopener noreferrer">Buscar en Google Imágenes</a>}
          {s.image && (
            <div className="image-slot-actions">
              <img className="image-slot-thumb" src={jobImageUrl(p.jobId, s.image)} alt="Imagen seleccionada" />
              <button className="btn" type="button" onClick={() => p.onUpdate(s.id, { image: null })}>Quitar imagen</button>
            </div>
          )}
          <label className="field-label">
            {s.image ? "Cambiar imagen" : "Elegir imagen"}
            <input type="file" accept="image/jpeg,image/png" onChange={(e) => {
              const file = e.currentTarget.files?.[0];
              if (file) p.onUpload(s.id, file);
              e.currentTarget.value = "";
            }} />
          </label>
        </div>
      ))}
    </fieldset>
  );
}
