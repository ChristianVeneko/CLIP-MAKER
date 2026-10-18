import { useState } from "react";
import { api } from "../api/client";
import type { AppConfig, ReelsConfig } from "../api/types";
import { GenerateBar } from "../components/GenerateBar";
import { ReelsForm } from "../components/reels/ReelsForm";
import { ReelsNotices } from "../components/reels/ReelsNotices";
import { useReelSettings } from "../hooks/useReelSettings";
import { useReelsConfig } from "../hooks/useReelsConfig";
import { reelBlocker } from "../lib/reels";
import { RecentJobsContainer } from "./RecentJobsContainer";

interface Props {
  config: AppConfig;
  onCreated: (id: string) => void;
  onConfigureKey: () => void;
}

export function ReelsContainer({ config, onCreated, onConfigureKey }: Props) {
  const reels = useReelsConfig(config.openai_key_present);
  return (
    <main className="container">
      <section className="hero reels-hero">
        <h1>
          Reels <em>sin rostro</em>
        </h1>
        <p>Escribe un tema y obtén videos verticales con guion, voz, subtítulos y fondo, listos para publicar.</p>
      </section>
      {reels.error && (
        <div className="banner banner-error" role="alert">
          <span aria-hidden>⚠</span>
          <div>No se pudo cargar la configuración de reels: {reels.error}</div>
          <button className="btn btn-sm" onClick={reels.reload}>
            Reintentar
          </button>
        </div>
      )}
      {!reels.config && !reels.error && <p className="muted">Cargando…</p>}
      {reels.config && (
        <>
          <ReelsNotices
            openaiKeyPresent={reels.config.openai_key_present}
            pexelsKeyPresent={reels.config.pexels_key_present}
            onConfigureKey={onConfigureKey}
          />
          <CreateReels config={config} reels={reels.config} onCreated={onCreated} />
        </>
      )}
      <RecentJobsContainer onOpen={onCreated} load={api.reels} noun="reels" emptyText="Aún no has creado reels." />
    </main>
  );
}

function CreateReels({ config, reels, onCreated }: { config: AppConfig; reels: ReelsConfig; onCreated: (id: string) => void }) {
  const form = useReelSettings(reels);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const blocker = reelBlocker(form.settings, reels);

  const generate = async () => {
    setSubmitting(true);
    setSubmitError(null);
    try {
      const job = await api.createReels(form.settings);
      onCreated(job.id);
    } catch (e) {
      setSubmitError((e as Error).message);
      setSubmitting(false);
    }
  };

  return (
    <>
      <ReelsForm
        config={config}
        reels={reels}
        settings={form.settings}
        clips={form.clips}
        music={form.music}
        onChange={form.update}
        onAddClips={form.clips.add}
        onRemoveClip={form.clips.remove}
        onMusicFile={form.music.set}
        onRemoveMusic={form.music.remove}
      />
      <GenerateBar
        blocker={blocker}
        busy={submitting || form.clips.busy || form.music.busy}
        error={submitError}
        onGenerate={generate}
        label={form.settings.count === 1 ? "Generar reel" : `Generar ${form.settings.count} reels`}
      />
    </>
  );
}
