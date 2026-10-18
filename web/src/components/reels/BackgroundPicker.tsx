import type { ReelBackground } from "../../api/types";
import { BACKGROUND_LABELS } from "../../lib/labels";

interface Props {
  value: ReelBackground;
  options: ReelBackground[];
  pexelsKeyPresent: boolean;
  onChange: (value: ReelBackground) => void;
}

export function BackgroundPicker({ value, options, pexelsKeyPresent, onChange }: Props) {
  return (
    <div className="segmented" role="radiogroup" aria-label="Fondo del video">
      {options.map((o) => {
        const disabled = o === "stock" && !pexelsKeyPresent;
        const meta = BACKGROUND_LABELS[o] ?? { label: o, sub: "" };
        return (
          <button
            key={o}
            type="button"
            role="radio"
            aria-checked={o === value}
            disabled={disabled}
            className={`segment${o === value ? " is-active" : ""}`}
            onClick={() => onChange(o)}
          >
            <span>{meta.label}</span>
            <small>{disabled ? "Requiere PEXELS_API_KEY" : meta.sub}</small>
          </button>
        );
      })}
    </div>
  );
}
