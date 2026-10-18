interface Props {
  openaiKeyPresent: boolean;
  pexelsKeyPresent: boolean;
  onConfigureKey: () => void;
}

/** Honest explanations of what does not work without each key (degraded mode). */
export function ReelsNotices({ openaiKeyPresent, pexelsKeyPresent, onConfigureKey }: Props) {
  return (
    <>
      {!openaiKeyPresent && (
        <div className="banner" role="status">
          <span aria-hidden>⚠</span>
          <div>
            <strong>Falta la clave de OpenAI.</strong> Los reels la necesitan para escribir el guion y generar la voz;
            sin ella no se pueden crear.
          </div>
          <button className="btn btn-sm" onClick={onConfigureKey}>
            Configurar clave
          </button>
        </div>
      )}
      {!pexelsKeyPresent && (
        <div className="banner" role="status">
          <span aria-hidden>ℹ</span>
          <div>
            <strong>Modo sin Pexels.</strong> No hay <code>PEXELS_API_KEY</code>, así que no se buscan videos de stock.
            Puedes usar «Internet» (YouTube + fotos), subir tus propios clips o usar un fondo generado. Añade la clave a tu
            entorno o a <code>.env</code> y reinicia para activar los videos de stock.
          </div>
        </div>
      )}
    </>
  );
}
