interface Props {
  onConfigure: () => void;
}

export function NoKeyBanner({ onConfigure }: Props) {
  return (
    <div className="banner" role="status">
      <span aria-hidden>⚠</span>
      <div>
        <strong>Falta la clave de OpenAI.</strong> La selección automática de momentos la necesita. Sin ella solo puedes
        generar clips escribiendo rangos explícitos (por ejemplo <code>10:30-11:15</code>) en “Momentos específicos”.
      </div>
      <button className="btn btn-sm" onClick={onConfigure}>
        Configurar clave
      </button>
    </div>
  );
}
