"use client";

import { Sign, type SignName } from "hadi-ui";
import type { CSSProperties, ReactNode } from "react";

// The factory's own parts and machines, as the signs of the library (hadi-ui 0.26.8). A sign stands beside its name and says nothing alone.

const OF = {
  core: "core-frame", cover: "top-cover", tank: "tank", cable: "cable-box", mono: "mono-box", arrester: "arrester", fins: "fins", sheet: "sheet", transformer: "transformer", laser: "machine",
} as const satisfies Record<string, SignName>;
export type PartDrawing = keyof typeof OF;

const ASSEMBLY: Record<string, PartDrawing> = { TN: "tank", TC: "cover", CF: "core", CB: "cable", MB: "mono", AB: "arrester", FN: "fins" };

/** The picture of an assembly by its letters (TN, CB, TC, CF…), if it has one. */
export const signOf = (assy: string): PartDrawing | undefined => ASSEMBLY[assy];

export function PartSign({ of, size = 26 }: { of: PartDrawing; size?: number }) {
  return <Sign name={OF[of]} size={size} className="part-sign" />;
}
/** The assembly a part belongs to: its picture, then its letters. One without a picture keeps the place, so the names stand in one line. */
export function Assembly({ of, children }: { of: string; children?: ReactNode }) {
  const sign = ASSEMBLY[of];
  return <span className="pg-named">{sign ? <PartSign of={sign} /> : <span aria-hidden className="part-none" />}<span>{children ?? of}</span></span>;
}

/** A part of a page: a line over it in its colour, its picture, its name, one quiet line, and what it offers at the end. */
export function Part({ sign, title, note, end, hue, className, children }: { sign: PartDrawing; title: string; note?: ReactNode; end?: ReactNode; /** One of the library's five; left out, the brand's */ hue?: 1 | 2 | 3 | 4 | 5; className?: string; children: ReactNode }) {
  return (
    <section className={`pg-part${className ? ` ${className}` : ""}`} aria-label={title} style={hue ? { "--accent": `var(--hd-hue-${hue})` } as CSSProperties : undefined}>
      <header><PartSign of={sign} size={32} /><h2>{title}</h2>{note && <p>{note}</p>}{end && <div>{end}</div>}</header>
      {children}
    </section>
  );
}

/** A figure to be read from a step away: a card with its colour on top, how much of its whole as a bar under it. */
export function BigFigure({ label, value, note, share, tone, hue, sign }: { label: string; /** What it counts, as a picture beside it */ sign?: PartDrawing; value: ReactNode; note?: ReactNode; /** 0 to 1: how much of its whole */ share?: number | null; tone?: "warning" | "success" | "danger"; hue?: 1 | 2 | 3 | 4 | 5 }) {
  return (
    <li className="pg-big" data-tone={tone} style={hue ? { "--accent": `var(--hd-hue-${hue})` } as CSSProperties : undefined}>
      <span>{label}</span>{sign ? <span className="pg-big-sign"><b>{value}</b><PartSign of={sign} size={40} /></span> : <b>{value}</b>}
      {share != null && <i aria-hidden><u style={{ inlineSize: `${Math.max(0, Math.min(1, share)) * 100}%` }} /></i>}
      {note && <small>{note}</small>}
    </li>
  );
}
