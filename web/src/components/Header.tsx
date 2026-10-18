export type Section = "clips" | "reels";

interface Props {
  section: Section;
  onHome: () => void;
  onOpenSettings: () => void;
}

const SECTIONS: { id: Section; label: string; href: string }[] = [
  { id: "clips", label: "Clips", href: "#/" },
  { id: "reels", label: "Reels", href: "#/reels" },
];

export function Header({ section, onHome, onOpenSettings }: Props) {
  return (
    <header className="header container">
      <button className="brand" onClick={onHome} aria-label="Ir al inicio">
        <span className="brand-mark" aria-hidden>
          <svg width="14" height="14" viewBox="0 0 14 14">
            <path d="M3 1.5l9 5.5-9 5.5z" fill="#fff" />
          </svg>
        </span>
        ClipMaker
      </button>
      <nav className="nav-tabs" aria-label="Secciones">
        {SECTIONS.map((s) => (
          <a
            key={s.id}
            href={s.href}
            className={`nav-tab${s.id === section ? " is-active" : ""}`}
            aria-current={s.id === section ? "page" : undefined}
          >
            {s.label}
          </a>
        ))}
      </nav>
      <div className="header-actions">
        <button className="btn btn-ghost btn-sm" onClick={onOpenSettings}>
          Ajustes
        </button>
      </div>
    </header>
  );
}
