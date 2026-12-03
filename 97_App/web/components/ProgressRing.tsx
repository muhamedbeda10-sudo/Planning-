/* A progress ring (Production-Control components/ProgressRing): a plain SVG
   donut whose circumference is exactly 100, so the dash array IS the share. */

const R = 15.9155;

function ringColor(pct: number | null): string {
  if (pct === null) return "var(--border-strong)";
  if (pct >= 1) return "var(--ok-fg)";
  if (pct >= 0.5) return "var(--warn-fg)";
  return "var(--bad-fg)";
}

export function Ring({ pct, size = 40, color }: { pct: number | null; size?: number; color?: string }) {
  const f = pct === null ? 0 : Math.max(0, Math.min(1, pct));
  const c = color ?? ringColor(pct);
  return (
    <svg viewBox="0 0 40 40" width={size} height={size} className="shrink-0" role="img" aria-label={pct === null ? "no data" : `${Math.round(f * 100)}%`}>
      <circle cx="20" cy="20" r={R} fill="none" stroke="var(--border)" strokeWidth="4" />
      {pct !== null && (
        <circle cx="20" cy="20" r={R} fill="none" stroke={c} strokeWidth="4" strokeLinecap="round"
          strokeDasharray={`${f * 100} 100`} transform="rotate(-90 20 20)" className="transition-[stroke-dasharray] duration-500" />
      )}
      <text x="20" y="20" textAnchor="middle" dominantBaseline="central" className="tabnum font-extrabold"
        style={{ fontSize: f >= 0.995 ? 8.5 : 9.5, fill: pct === null ? "var(--muted)" : c }}>
        {pct === null ? "—" : `${Math.round(f * 100)}%`}
      </text>
    </svg>
  );
}
