"use client";

import type { KeyboardEvent } from "react";
import { splitDay } from "@/lib/plan";

/** A plan's days, one button each: the weekday and date, a short figure under it. The arrow keys go along. */
export function DayPicker({ days, value, onChange, sub, label = "Days" }: {
  days: string[]; value: string | undefined; onChange: (d: string) => void; sub?: (d: string) => string; label?: string;
}) {
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const at = days.indexOf(value ?? ""), step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!step || at < 0) return;
    e.preventDefault();
    const to = Math.min(days.length - 1, Math.max(0, at + step));
    onChange(days[to]);
    (e.currentTarget.children[to] as HTMLElement).focus();
  };
  return (
    <div className="pg-days" role="group" aria-label={label} dir="ltr" onKeyDown={onKey}>
      {days.map((d) => {
        const s = splitDay(d);
        return (
          <button key={d} type="button" aria-pressed={d === value} onClick={() => onChange(d)}>
            <b>{s.wd ? `${s.wd} ${s.date}` : d}</b>{sub && <small>{sub(d)}</small>}
          </button>
        );
      })}
    </div>
  );
}
