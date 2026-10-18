import type { AspectRatio, Layout } from "../api/types";

export const LAYOUT_OPTIONS: { value: Layout; label: string; sub: string }[] = [
  { value: "auto", label: "Automático", sub: "Divide si hay 2 personas" },
  { value: "single", label: "Una persona", sub: "Sigue a quien habla" },
  { value: "split", label: "Pantalla dividida", sub: "Arriba y abajo" },
];

/** The layout only changes the framing of vertical (9:16) clips. */
export function layoutApplies(aspect: AspectRatio): boolean {
  return aspect === "9:16";
}

export function layoutHint(aspect: AspectRatio): string {
  return layoutApplies(aspect)
    ? "En las tomas con dos personas en cámara: una arriba, otra abajo, una franja en medio y los subtítulos centrados."
    : "Solo aplica a 9:16; con esta relación de aspecto se ignora.";
}
