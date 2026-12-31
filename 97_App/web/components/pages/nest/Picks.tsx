"use client";

import type { ReactNode } from "react";

/** A few things to switch on and off, under one name, all in sight. */
export function Picks({ label, items, off, onChange }: { label: string; items: { id: string; text: ReactNode }[]; /** those switched off */ off: string[]; onChange: (off: string[]) => void }) {
  return (
    <div role="group" aria-label={label} className="pg-picks">
      <span className="hd-label" aria-hidden>{label}</span>
      <div>
        {items.map((x) => <button key={x.id} type="button" aria-pressed={!off.includes(x.id)} onClick={() => onChange(off.includes(x.id) ? off.filter((o) => o !== x.id) : [...off, x.id])}>{x.text}</button>)}
      </div>
    </div>
  );
}
