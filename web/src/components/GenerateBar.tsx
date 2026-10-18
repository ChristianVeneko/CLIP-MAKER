interface Props {
  blocker: string | null;
  busy: boolean;
  error: string | null;
  onGenerate: () => void;
  label?: string;
}

export function GenerateBar({ blocker, busy, error, onGenerate, label = "Generar clips" }: Props) {
  return (
    <div className="generate-bar">
      <button className="btn btn-primary btn-lg" disabled={!!blocker || busy} onClick={onGenerate}>
        {busy ? "Enviando…" : label}
      </button>
      {blocker && <p className="field-hint">{blocker}</p>}
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
