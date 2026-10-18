import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { ReelSettings, ReelsConfig } from "../api/types";
import { checkReelUpload, defaultReelSettings } from "../lib/reels";

export function useReelSettings(cfg: ReelsConfig) {
  const [settings, setSettings] = useState<ReelSettings>(() => defaultReelSettings(cfg));
  const [clipBusy, setClipBusy] = useState(false);
  const [clipError, setClipError] = useState<string | null>(null);
  const [musicBusy, setMusicBusy] = useState(false);
  const [musicError, setMusicError] = useState<string | null>(null);

  // A Pexels key that disappears (or appears) after the first render moves the default background.
  useEffect(() => {
    setSettings((s) =>
      s.background === "stock" && !cfg.pexels_key_present ? { ...s, background: "gradient" } : s,
    );
  }, [cfg.pexels_key_present]);

  const update = useCallback((patch: Partial<ReelSettings>) => setSettings((s) => ({ ...s, ...patch })), []);

  const addClips = useCallback(
    async (files: File[]) => {
      setClipError(null);
      setClipBusy(true);
      try {
        for (const file of files) {
          const problem = checkReelUpload(file, "clip", cfg);
          if (problem) throw new Error(`${file.name}: ${problem}`);
          const clip = await api.uploadReelClip(file);
          setSettings((s) => ({ ...s, clips: [...s.clips, clip] }));
        }
      } catch (e) {
        setClipError((e as Error).message);
      } finally {
        setClipBusy(false);
      }
    },
    [cfg],
  );

  const removeClip = useCallback(
    (id: string) => setSettings((s) => ({ ...s, clips: s.clips.filter((c) => c.id !== id) })),
    [],
  );

  const setMusicFile = useCallback(
    async (file: File) => {
      setMusicError(null);
      const problem = checkReelUpload(file, "music", cfg);
      if (problem) {
        setMusicError(problem);
        return;
      }
      setMusicBusy(true);
      try {
        const music = await api.uploadReelMusic(file);
        setSettings((s) => ({ ...s, music }));
      } catch (e) {
        setMusicError((e as Error).message);
      } finally {
        setMusicBusy(false);
      }
    },
    [cfg],
  );

  const removeMusic = useCallback(() => setSettings((s) => ({ ...s, music: null })), []);

  return {
    settings,
    update,
    clips: { busy: clipBusy, error: clipError, add: addClips, remove: removeClip },
    music: { busy: musicBusy, error: musicError, set: setMusicFile, remove: removeMusic },
  };
}
