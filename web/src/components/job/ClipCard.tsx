import type { AspectRatio, Clip } from "../../api/types";
import { formatClock, formatDuration } from "../../lib/time";
import { ScoreBadge } from "./ScoreBadge";

interface Props {
  clip: Clip;
  aspect: AspectRatio;
  onEdit?: () => void;
}

export function ClipCard({ clip, aspect, onEdit }: Props) {
  const edit = clip.edit;
  const busy = edit?.status === "queued" || edit?.status === "running";
  return (
    <article className="clip">
      <div className="clip-media" style={{ aspectRatio: aspect.replace(":", " / ") }}>
        <video key={clip.video_url} src={clip.video_url} poster={clip.thumbnail_url} controls preload="none" playsInline />
      </div>
      <div className="clip-body">
        <div className="clip-top">
          <ScoreBadge score={clip.score} />
          <span className="muted">
            {formatDuration(clip.duration)} · {formatClock(clip.start)}–{formatClock(clip.end)}
          </span>
        </div>
        <h3 className="clip-title">{clip.title}</h3>
        {clip.hook && <p className="clip-hook">{clip.hook}</p>}
        {busy && (
          <div className="clip-edit-status" role="status" aria-live="polite">
            <div
              className="bar"
              role="progressbar"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={edit.percent}
              aria-label="Progreso de la edición"
            >
              <div className="bar-fill" style={{ width: `${edit.percent}%` }} />
            </div>
            <span className="muted">
              {edit.status === "queued" ? "En cola…" : edit.message || "Re-renderizando…"} · {edit.percent}%
            </span>
          </div>
        )}
        {edit?.status === "failed" && (
          <p className="error-text" role="alert">
            No se pudo editar el clip: {edit.error}
          </p>
        )}
        {edit?.status === "done" && (
          <p className="ok-text clip-edit-ok" role="status">
            Clip actualizado
          </p>
        )}
        <div className="clip-actions">
          <a className="btn btn-sm" href={clip.download_url} download>
            Descargar
          </a>
          {onEdit && (
            <button type="button" className="btn btn-sm btn-ghost" onClick={onEdit} disabled={busy}>
              {busy ? "Editando…" : "Editar"}
            </button>
          )}
        </div>
      </div>
    </article>
  );
}
