import type { AppConfig, ReelSettings, ReelsConfig } from "../../api/types";
import { VOICE_LABELS, languageLabel } from "../../lib/labels";
import { WEB_SOURCES_HINT } from "../../lib/reels";
import { CaptionGallery } from "../settings/CaptionGallery";
import { Field } from "../settings/Field";
import { Segmented } from "../settings/Segmented";
import { Stepper } from "../settings/Stepper";
import { BackgroundPicker } from "./BackgroundPicker";
import { FileUpload } from "./FileUpload";

interface Uploads {
  busy: boolean;
  error: string | null;
}

interface Props {
  config: AppConfig;
  reels: ReelsConfig;
  settings: ReelSettings;
  clips: Uploads;
  music: Uploads;
  onChange: (patch: Partial<ReelSettings>) => void;
  onAddClips: (files: File[]) => void;
  onRemoveClip: (id: string) => void;
  onMusicFile: (file: File) => void;
  onRemoveMusic: () => void;
}

export function ReelsForm({ config, reels, settings, clips, music, onChange, onAddClips, onRemoveClip, onMusicFile, onRemoveMusic }: Props) {
  const languages = config.languages.filter((l) => l.code !== "auto");
  const topicLength = settings.topic.trim().length;
  return (
    <section className="panel" aria-labelledby="reels-settings-title">
      <h2 className="panel-title" id="reels-settings-title">
        Configura tus reels
      </h2>
      <div className="settings-grid">
        <Field
          label="Tema"
          id="reel-topic"
          wide
          hint={`${topicLength}/${reels.topic_max} caracteres. Ejemplo: “datos curiosos sobre el océano profundo”.`}
        >
          <textarea
            id="reel-topic"
            className="textarea"
            rows={2}
            maxLength={reels.topic_max}
            placeholder="¿De qué tratan tus reels?"
            value={settings.topic}
            onChange={(e) => onChange({ topic: e.target.value })}
          />
        </Field>
        <Field label="Cantidad de reels" hint="Se generan uno tras otro; si se interrumpe, al reintentar se omiten los ya terminados.">
          <Stepper value={settings.count} min={1} max={reels.max_count} label="Cantidad de reels" onChange={(count) => onChange({ count })} />
        </Field>
        <Field label="Idioma de la voz" id="reel-language">
          <select id="reel-language" className="select" value={settings.language} onChange={(e) => onChange({ language: e.target.value })}>
            {languages.map((l) => (
              <option key={l.code} value={l.code}>
                {languageLabel(l.code, l.name)}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Voz" id="reel-voice" hint="Voces de OpenAI TTS.">
          <select id="reel-voice" className="select" value={settings.voice} onChange={(e) => onChange({ voice: e.target.value })}>
            {reels.voices.map((v) => (
              <option key={v} value={v}>
                {VOICE_LABELS[v] ?? v}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Modelo del guion">
          <Segmented
            label="Modelo del guion"
            value={settings.model_tier}
            onChange={(model_tier) => onChange({ model_tier })}
            options={[
              { value: "powerful", label: "Potente", sub: config.models.powerful },
              { value: "light", label: "Ligero", sub: config.models.light },
            ]}
          />
        </Field>
        <Field label="Fondo" wide hint={settings.background === "web" ? WEB_SOURCES_HINT : undefined}>
          <BackgroundPicker
            value={settings.background}
            options={reels.backgrounds}
            pexelsKeyPresent={reels.pexels_key_present}
            onChange={(background) => onChange({ background })}
          />
        </Field>
        {settings.background === "uploads" && (
          <Field label="Tus clips" wide>
            <FileUpload
              items={settings.clips}
              accept={reels.clip_exts.join(",")}
              multiple
              busy={clips.busy}
              error={clips.error}
              buttonLabel="Subir clips"
              removeLabel="Quitar clip"
              hint={`Se recortan a 1080×1920 y se alternan en cada corte. Máximo ${reels.max_clip_mb} MB por archivo.`}
              onFiles={onAddClips}
              onRemove={onRemoveClip}
            />
          </Field>
        )}
        <Field label="Música de fondo (opcional)" wide>
          <FileUpload
            items={settings.music ? [settings.music] : []}
            accept={reels.music_exts.join(",")}
            busy={music.busy}
            error={music.error}
            buttonLabel="Subir música"
            removeLabel="Quitar música"
            hint={`Se mezcla por debajo de la voz (unos −22 dB). Usa música con licencia. Máximo ${reels.max_music_mb} MB.`}
            onFiles={(files) => onMusicFile(files[0])}
            onRemove={onRemoveMusic}
          />
        </Field>
        <Field label="Subtítulos" wide>
          <CaptionGallery presets={config.caption_presets} value={settings.caption_style} onChange={(caption_style) => onChange({ caption_style })} />
        </Field>
      </div>
    </section>
  );
}
