"use client";

import { splitDay } from "@/lib/plan";

/** One chip a day: its date, weekday and a short figure under it. Arrow keys move along. */
export function DayChips({ days, value, onChange, sub, label = "Days" }: {
  days: string[]; value: string | undefined; onChange: (d: string) => void; sub?: (d: string) => string; label?: string;
}) {
  const onKey = (e: React.KeyboardEvent<HTMLDivElement>) => {
    const i = days.indexOf(value ?? "");
    const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;   // LTR: right = next
    if (!step || i < 0) return;
    e.preventDefault();
    const next = days[Math.min(days.length - 1, Math.max(0, i + step))];
    onChange(next);
    (e.currentTarget.querySelector(`[data-day="${CSS.escape(next)}"]`) as HTMLElement | null)?.focus();
  };
  return (
    <div className="day-chips" role="group" aria-label={label} onKeyDown={onKey}>
      {days.map((d) => {
        const s = splitDay(d);
        return (
          <button key={d} data-day={d} type="button" className="day-chip" aria-pressed={d === value} onClick={() => onChange(d)} title={d}>
            <span className="d ltr">{s.wd ? `${s.wd} ${s.date}` : d}</span>
            {sub && <span className="s ltr tabnum">{sub(d)}</span>}
          </button>
        );
      })}
    </div>
  );
}
