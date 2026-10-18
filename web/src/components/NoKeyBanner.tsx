interface Props {
  onConfigure: () => void;
}

export function NoKeyBanner({ onConfigure }: Props) {
  return (
    <div className="banner" role="status">
      <span aria-hidden>⚠</span>
      <div>
        <strong>Falta la clave de OpenAI.</strong> La selección automática de momentos la necesita. Sin ella la app
        sigue funcionando en modo limitado: la transcripción, el encuadre y los subtítulos se hacen en tu equipo, y
        generas clips escribiendo rangos explícitos (por ejemplo <code>10:30-11:15</code>) en “Momentos específicos”.
        Los videos cortos se convierten en un solo clip sin necesidad de clave.
      </div>
      <button className="btn btn-sm" onClick={onConfigure}>
        Configurar clave
      </button>
    </div>
  );
}
