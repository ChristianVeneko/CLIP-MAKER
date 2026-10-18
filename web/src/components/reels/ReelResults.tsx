import type { Job } from "../../api/types";
import { ReelCard } from "./ReelCard";

export function ReelResults({ job }: { job: Job }) {
  return (
    <section aria-label="Reels generados">
      <div className="results-head">
        <h2 className="panel-title">
          {job.clips.length} {job.clips.length === 1 ? "reel listo" : "reels listos"}
        </h2>
        <p className="muted">{job.source.title}</p>
      </div>
      {job.clips.length === 0 ? (
        <p className="muted">Este lote no produjo reels.</p>
      ) : (
        <div className="clip-grid">
          {job.clips.map((c) => (
            <ReelCard key={c.index} reel={c} />
          ))}
        </div>
      )}
    </section>
  );
}
