/** Returns a Spanish reason why the key cannot be saved, or null when it looks valid. */
export function validateApiKey(raw: string): string | null {
  const key = raw.trim();
  if (!key) return "Escribe tu clave de OpenAI.";
  if (!key.startsWith("sk-")) return "La clave de OpenAI debe empezar por “sk-”.";
  if (/\s/.test(key)) return "La clave no puede contener espacios.";
  return null;
}
