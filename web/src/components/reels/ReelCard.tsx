import type { Clip } from "../../api/types";
import { formatDuration } from "../../lib/time";

export function ReelCard({ reel }: { reel: Clip }) {
  return (
    <article className="clip">
      <div className="clip-media" style={{ aspectRatio: "9 / 16" }}>
        <video src={reel.video_url} poster={reel.thumbnail_url} controls preload="none" playsInline aria-label={reel.title} />
      </div>
      <div className="clip-body">
        <div className="clip-top">
          <span className="muted">{formatDuration(reel.duration)}</span>
        </div>
        <h3 className="clip-title">{reel.title}</h3>
        {reel.hook && <p className="clip-hook">{reel.hook}</p>}
        {reel.credits && reel.credits.length > 0 && (
          <p className="reel-credits">
            Videos de{" "}
            <a href="https://www.pexels.com" target="_blank" rel="noreferrer">
              Pexels
            </a>
            :{" "}
            {reel.credits.map((url, i) => (
              <a key={url} href={url} target="_blank" rel="noreferrer">
                {i + 1}
              </a>
            ))}
          </p>
        )}
        <a className="btn btn-sm" href={reel.download_url} download>
          Descargar
        </a>
      </div>
    </article>
  );
}
