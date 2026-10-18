import { useState } from "react";
import { ProgressView } from "../components/job/ProgressView";
import { ResultsGallery } from "../components/job/ResultsGallery";
import { useJob } from "../hooks/useJob";
import { ClipEditorContainer } from "./ClipEditorContainer";

interface Props {
  id: string;
  onBack: () => void;
}

export function JobContainer({ id, onBack }: Props) {
  const { job, error, retry, editClip } = useJob(id);
  const [editing, setEditing] = useState<number | null>(null);
  const editingClip = job?.clips.find((c) => c.index === editing) ?? null;
  return (
    <main className="container">
      <button className="btn btn-sm btn-ghost back" onClick={onBack}>
        ← Nuevo video
      </button>
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      {!job && !error && <p className="muted">Cargando…</p>}
      {job && job.status !== "done" && <ProgressView job={job} onRetry={retry} />}
      {job && job.status === "done" && <ResultsGallery job={job} onEdit={setEditing} />}
      {job && editingClip && (
        <ClipEditorContainer
          jobId={job.id}
          clip={editingClip}
          aspect={job.options.aspect_ratio}
          onSubmit={editClip}
          onClose={() => setEditing(null)}
        />
      )}
    </main>
  );
}
