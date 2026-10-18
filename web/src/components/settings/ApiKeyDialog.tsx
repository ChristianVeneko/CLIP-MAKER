import { useState } from "react";

interface Props {
  hasKey: boolean;
  hint: string;
  busy: boolean;
  error: string | null;
  notice: string | null;
  onSave: (key: string) => Promise<boolean>;
  onRemove: () => void;
  onClose: () => void;
}

export function ApiKeyDialog({ hasKey, hint, busy, error, notice, onSave, onRemove, onClose }: Props) {
  const [value, setValue] = useState("");

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (await onSave(value)) setValue("");
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <form
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="apikey-title"
        onClick={(e) => e.stopPropagation()}
        onSubmit={submit}
      >
        <h2 id="apikey-title">Clave de OpenAI</h2>
        <p className="modal-status" role="status">
          {hasKey ? (
            <>
              Clave configurada <code>{hint}</code>
            </>
          ) : (
            "No hay ninguna clave configurada."
          )}
        </p>
        <label className="modal-label" htmlFor="apikey-input">
          {hasKey ? "Reemplazar clave" : "Pegar clave"}
        </label>
        <input
          id="apikey-input"
          className="modal-input"
          type="password"
          autoComplete="off"
          spellCheck={false}
          placeholder="sk-..."
          value={value}
          onChange={(e) => setValue(e.target.value)}
        />
        <p className="modal-hint">
          Se guarda solo en este equipo (archivo local con permisos restringidos) y nunca se muestra completa.
        </p>
        {error && (
          <p className="error-text" role="alert">
            {error}
          </p>
        )}
        {notice && !error && <p className="ok-text">{notice}</p>}
        <div className="modal-actions">
          {hasKey && (
            <button type="button" className="btn btn-ghost" disabled={busy} onClick={onRemove}>
              Eliminar clave
            </button>
          )}
          <span className="modal-spacer" />
          <button type="button" className="btn" onClick={onClose}>
            Cerrar
          </button>
          <button type="submit" className="btn btn-primary" disabled={busy || !value.trim()}>
            {busy ? "Guardando…" : "Guardar"}
          </button>
        </div>
      </form>
    </div>
  );
}
