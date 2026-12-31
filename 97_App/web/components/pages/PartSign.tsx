"use client";

import type { CSSProperties, ReactNode } from "react";

// The factory's own parts and machines as small models, the ones Production Control shows: all on one picture (app/parts.webp,
// public/brand/parts.webp there), six across and four down. A picture stands beside its name and says nothing alone.

const AT = {
  core: [0, 0], cover: [1, 0], tank: [2, 0], cable: [3, 0], mono: [4, 0], arrester: [5, 0], fins: [0, 1], sheet: [3, 2], transformer: [4, 2], laser: [0, 3],
} as const;
export type PartDrawing = keyof typeof AT;

const ASSEMBLY: Record<string, PartDrawing> = { TN: "tank", TC: "cover", CF: "core", CB: "cable", MB: "mono", AB: "arrester", FN: "fins" };

/** The picture of an assembly by its letters (TN, CB, TC, CF…), if it has one. */
export const signOf = (assy: string): PartDrawing | undefined => ASSEMBLY[assy];

export function PartSign({ of, size = 26 }: { of: PartDrawing; size?: number }) {
  const [column, row] = AT[of];
  return <span aria-hidden className="part-sign" style={{ "--size": `${size}px`, "--column": column, "--row": row } as CSSProperties} />;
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
