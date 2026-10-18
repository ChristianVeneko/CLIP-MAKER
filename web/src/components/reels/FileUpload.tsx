import { useId, useRef } from "react";

interface Item {
  id: string;
  filename: string;
}

interface Props {
  items: Item[];
  accept: string;
  multiple?: boolean;
  busy: boolean;
  error: string | null;
  buttonLabel: string;
  removeLabel: string;
  hint?: string;
  onFiles: (files: File[]) => void;
  onRemove: (id: string) => void;
}

export function FileUpload({ items, accept, multiple, busy, error, buttonLabel, removeLabel, hint, onFiles, onRemove }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const hintId = useId();
  const canAdd = multiple || items.length === 0;
  return (
    <div className="srt">
      {items.length > 0 && (
        <ul className="file-list">
          {items.map((it) => (
            <li key={it.id} className="file-chip">
              <span aria-hidden>🎞</span>
              <span className="file-name">{it.filename}</span>
              <button type="button" aria-label={`${removeLabel}: ${it.filename}`} onClick={() => onRemove(it.id)}>
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
      {canAdd && (
        <button
          type="button"
          className="btn btn-sm"
          disabled={busy}
          aria-describedby={hint ? hintId : undefined}
          onClick={() => input.current?.click()}
        >
          {busy ? "Subiendo…" : buttonLabel}
        </button>
      )}
      <input
        ref={input}
        type="file"
        accept={accept}
        multiple={multiple}
        hidden
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          if (files.length) onFiles(files);
          e.target.value = "";
        }}
      />
      {hint && (
        <p className="field-hint" id={hintId}>
          {hint}
        </p>
      )}
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
