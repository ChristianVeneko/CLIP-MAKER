import { ProgressView } from "../components/job/ProgressView";
import { ReelResults } from "../components/reels/ReelResults";
import { useJob } from "../hooks/useJob";

interface Props {
  id: string;
  onBack: () => void;
}

export function ReelJobContainer({ id, onBack }: Props) {
  const { job, error, retry } = useJob(id);
  return (
    <main className="container">
      <button className="btn btn-sm btn-ghost back" onClick={onBack}>
        ← Nuevos reels
      </button>
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      {!job && !error && <p className="muted">Cargando…</p>}
      {job && job.status !== "done" && <ProgressView job={job} onRetry={retry} title="Generando tus reels" />}
      {job && job.status === "done" && <ReelResults job={job} />}
    </main>
  );
}
