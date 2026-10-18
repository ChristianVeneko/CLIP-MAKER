import type { Job } from "../../api/types";
import { useElapsed } from "../../hooks/useElapsed";
import { STATUS_LABELS } from "../../lib/labels";
import { formatDuration } from "../../lib/time";
import { StageStepper } from "./StageStepper";

interface Props {
  job: Job;
  onRetry?: () => void;
  title?: string;
}

export function ProgressView({ job, onRetry, title = "Generando tus clips" }: Props) {
  const failed = job.status === "failed";
  const elapsed = useElapsed(job.stage, job.status === "running");
  return (
    <section className="panel progress" aria-live="polite">
      <div className="progress-head">
        <div>
          <h2 className="panel-title">{failed ? "No se pudo generar" : title}</h2>
          <p className="muted">{job.source.title ?? "Video"}</p>
        </div>
        <span className={`status-pill is-${job.status}`}>{STATUS_LABELS[job.status]}</span>
      </div>
      <StageStepper stages={job.stages} failed={failed} />
      <div
        className="bar"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={job.percent}
        aria-label="Progreso"
      >
        <div className={`bar-fill${failed ? " is-failed" : ""}`} style={{ width: `${job.percent}%` }} />
      </div>
      <div className="progress-foot">
        <span className="muted">{failed ? "Se detuvo el proceso" : job.status === "running" && elapsed >= 5 ? `${job.message} · ${formatDuration(elapsed)}` : job.message}</span>
        <strong>{job.percent}%</strong>
      </div>
      {failed && (
        <div className="banner banner-error" role="alert">
          <span aria-hidden>⚠</span>
          <div>{job.error ?? "Ocurrió un error inesperado."}</div>
          {onRetry && (
            <button className="btn btn-sm" onClick={onRetry}>
              Reintentar
            </button>
          )}
        </div>
      )}
    </section>
  );
}
