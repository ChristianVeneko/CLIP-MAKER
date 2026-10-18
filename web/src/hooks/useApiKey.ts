import { useState } from "react";
import { api } from "../api/client";
import { validateApiKey } from "../lib/apiKey";

/** Saves or removes the OpenAI key; `onChanged` lets the caller refresh the app config. */
export function useApiKey(onChanged: () => void) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const run = async (action: () => Promise<unknown>, done: string) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await action();
      setNotice(done);
      onChanged();
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const save = async (raw: string) => {
    const invalid = validateApiKey(raw);
    if (invalid) {
      setError(invalid);
      setNotice(null);
      return false;
    }
    return run(() => api.saveOpenAiKey(raw.trim()), "Clave guardada.");
  };

  const remove = () => run(() => api.deleteOpenAiKey(), "Clave eliminada.");

  return { busy, error, notice, save, remove };
}
