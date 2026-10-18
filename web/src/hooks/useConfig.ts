import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { AppConfig } from "../api/types";

export function useConfig() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(() => {
    api.config().then(
      (c) => {
        setConfig(c);
        setError(null);
      },
      (e: Error) => setError(e.message),
    );
  }, []);
  useEffect(reload, [reload]);
  return { config, error, reload };
}
