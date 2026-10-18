import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { ReelsConfig } from "../api/types";

/** Loads the reels config; reloads when ``refreshKey`` changes (e.g. after saving the OpenAI key). */
export function useReelsConfig(refreshKey: unknown) {
  const [config, setConfig] = useState<ReelsConfig | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(() => {
    setError(null);
    api.reelsConfig().then(setConfig, (e: Error) => setError(e.message));
  }, []);
  useEffect(reload, [reload, refreshKey]);
  return { config, error, reload };
}
