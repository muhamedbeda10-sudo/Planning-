"use client";

import { useEffect, useRef } from "react";
import { Plus } from "lucide-react";
import type { HandNow } from "@/lib/api";
import type { Plate } from "@/lib/handGeo";

/** The programs of the block, a small drawing each: a press opens one, and a piece let go over one goes there. */
export function Strip({ now, n, plate, outlines, fills, still, onOpen, onNew }: { now: HandNow; n: number; plate: Plate; outlines: string[]; fills: string[]; still: boolean; onOpen: (n: number) => void; onNew: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = box.current, c = el?.children[n] as HTMLElement | undefined;
    if (el && c && (c.offsetLeft < el.scrollLeft || c.offsetLeft + c.offsetWidth > el.scrollLeft + el.clientWidth)) el.scrollLeft = c.offsetLeft - 60;
  }, [n]);
  return (
    <div className="pg-hand-strip" ref={box} role="group" aria-label="Programs of this block">
      {now.sheets.map((s, i) => (
        <button key={i} type="button" aria-pressed={i === n} data-drop={i === n ? undefined : `program:${i + 1}`} data-bad={now.programs[i]?.fault ? true : undefined} onClick={() => onOpen(i)} aria-label={`Program ${i + 1}, cut ${s.runs} times, ${s.pieces.length} pieces${now.programs[i]?.fault ? ", something is wrong" : ""}`}>
          <svg viewBox={`0 0 ${plate.W} ${plate.H}`} aria-hidden><rect width={plate.W} height={plate.H} className="pg-hand-plate" />{s.pieces.map((p) => <path key={p[4].id} d={outlines[p[0]]} transform={`translate(${p[1]} ${p[2]}) rotate(${p[3]})`} style={{ "--piece": fills[p[0]] } as React.CSSProperties} />)}</svg>
          <span>Program {i + 1} <b>x {s.runs}</b></span>
        </button>
      ))}
      <button type="button" className="pg-hand-new" disabled={still} onClick={onNew} title="An empty sheet, to be filled by hand or by Complete the rest"><Plus aria-hidden /><span>New sheet</span></button>
    </div>
  );
}
