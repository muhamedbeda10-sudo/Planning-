"use client";

import { useCallback, useMemo, useRef, useState, type CSSProperties } from "react";
import { Zoomable } from "hadi-ui";
import { curvePath, linePath, partLine, partPath, shapeLabel, stockId, stocksOf, viewOf, type Box, type View } from "@/lib/projects";

// A project's drawing in one SVG, drawn from the server's curves (mm, y up): the parts in the colour of their thickness, which
// also stands in them in figures, what was left out in grey, an outline that does not close marked at its place. What is asked
// about is ringed, never smaller than the eye can find in a drawing many metres wide. `closer` shows that place alone.

export function Drawing({ view, lit, closer, onPick }: { view: View; lit: string[]; closer: boolean; onPick: (id: string | null) => void }) {
  const [size, setSize] = useState<[number, number]>([700, 300]);
  const measure = useCallback((el: SVGSVGElement | null) => {
    if (!el) return;
    const watch = new ResizeObserver(([e]) => setSize([Math.round(e.contentRect.width) || 700, Math.round(e.contentRect.height) || 300]));
    watch.observe(el);
    return () => watch.disconnect();
  }, []);
  const down = useRef<[number, number]>([0, 0]);

  const shapes = useMemo(() => {
    const colors = new Map(stocksOf(view.parts).map((s) => [s.id, s.color]));
    return {
      parts: view.parts.map((p) => ({ p, d: partPath(p), color: colors.get(stockId(p)) ?? null })),
      out: view.out.map((p) => ({ p, d: partPath(p) })),
      aside: view.aside.map((a) => ({ a, d: a.lines.map(linePath).join("") })),
      boxes: new Map<string, Box>([...[...view.parts, ...view.out].map((p): [string, Box] => [p.key, p.box]), ...view.aside.map((a): [string, Box] => [a.id, a.box])]),
    };
  }, [view]);
  const open = new Set(view.questions.flatMap((q) => (q.kind === "gap" || q.kind === "mark" ? q.items.map((i) => i.key) : [])));
  const all = viewOf([...shapes.boxes.values(), ...view.headings.map((h): Box => [h.at[0], h.at[1], h.at[0], h.at[1]])]);
  const asked = lit.map((id) => shapes.boxes.get(id)).filter((b) => b !== undefined);
  const box = closer && asked.length ? viewOf(asked, 0.5, all[2] / 15) : all;
  const px = Math.max(box[2] / size[0], box[3] / size[1]);      // drawing units in one pixel of the screen
  const font = 10 * px;
  const head = closer ? 0 : 1.4 * font;      // a heading stands above its point: room for the topmost one
  const fits = ([x0, y0, x1, y1]: Box, text: string) => x1 - x0 > text.length * font * 0.65 && y1 - y0 > font;
  const press = (id: string | null) => (e: React.MouseEvent) => {
    e.stopPropagation();
    if (Math.hypot(e.clientX - down.current[0], e.clientY - down.current[1]) < 5) onPick(id);      // the end of a drag is no press
  };
  const on = new Set(lit);
  const drawnAside = ({ a, d }: (typeof shapes.aside)[number]) => (
    <g key={a.id} data-aside={a.id} data-lit={on.has(a.id) || undefined} data-open={open.has(a.id) || undefined} onClick={press(a.id)}>
      <path d={d} className="pg-d-hit" />
      <path d={d} className="pg-d-left" />
    </g>
  );

  return (
    <Zoomable key={closer ? lit.join() : "whole"} label="The drawing" min={1} max={4} height="var(--pg-draw-box)">
      <svg ref={measure} className="pg-drawing" viewBox={[box[0], box[1] - head, box[2], box[3] + head].join(" ")} preserveAspectRatio="xMidYMid meet" role="img"
        aria-label={`The drawing: ${view.parts.length} parts`} onPointerDown={(e) => { down.current = [e.clientX, e.clientY]; }} onClick={press(null)}>
        {shapes.aside.map((x) => x.a.kind !== "mark" && drawnAside(x))}
        {shapes.out.map(({ p, d }) => <path key={p.key} d={d} fillRule="evenodd" className="pg-d-out" data-part={p.key} data-lit={on.has(p.key) || undefined} onClick={press(p.key)}><title>{`Not a part: ${partLine(p)}`}</title></path>)}
        {shapes.parts.map(({ p, d, color }) => (
          <path key={p.key} d={d} fillRule="evenodd" className="pg-d-part" data-part={p.key} data-none={color === null || undefined} data-lit={on.has(p.key) || undefined}
            style={color === null ? undefined : { "--pg-part": `var(--viz-${color})` } as CSSProperties} onClick={press(p.key)}><title>{partLine(p)}</title></path>
        ))}
        {view.parts.flatMap((p) => (p.erased ?? []).map((e) => <path key={`${p.key} ${e.id}`} d={curvePath(e)} className="pg-d-erased" data-how={e.how} />))}
        {shapes.aside.map((x) => x.a.kind === "mark" && drawnAside(x))}      {/* what lies on a part is seen on it */}
        {shapes.parts.map(({ p }) => fits(p.box, shapeLabel(p)) && (
          <text key={p.key} x={(p.box[0] + p.box[2]) / 2} y={-(p.box[1] + p.box[3]) / 2} fontSize={font} className="pg-d-label">{shapeLabel(p)}</text>
        ))}
        {view.headings.map((h, i) => <text key={i} x={h.at[0]} y={-h.at[1]} fontSize={font} className="pg-d-heading">{h.text}</text>)}
        {view.aside.map((a) => a.at && open.has(a.id) && <circle key={a.id} cx={a.at[0]} cy={-a.at[1]} r={7 * px} className="pg-d-gap" data-gap={a.id} onClick={press(a.id)} />)}
        {asked.map(([x0, y0, x1, y1], i) => {
          const w = Math.max(x1 - x0 + 10 * px, 30 * px), h = Math.max(y1 - y0 + 10 * px, 30 * px);
          return <rect key={i} x={(x0 + x1 - w) / 2} y={-(y0 + y1 + h) / 2} width={w} height={h} rx={8 * px} className="pg-d-ring" />;
        })}
      </svg>
    </Zoomable>
  );
}

/** What the colours and signs say, in words too. */
export function Legend({ view }: { view: View }) {
  const gaps = view.questions.some((q) => q.kind === "gap"), how = new Set(view.parts.flatMap((p) => p.erased?.map((e) => e.how) ?? []));
  return (
    <p className="pg-legend">
      {stocksOf(view.parts).map((s) => (
        <span key={s.id}><i className="pg-dot" data-none={s.color === null || undefined} style={s.color === null ? undefined : { background: `var(--viz-${s.color})` }} />{s.text} · {s.count}</span>
      ))}
      {(view.aside.length > 0 || view.out.length > 0) && <span><i className="pg-dot pg-dot-left" />Left out</span>}
      {how.has("gone") && <span><i className="pg-l-key" data-state="gone" />Deleted</span>}
      {how.has("mark") && <span><i className="pg-l-key" data-state="mark" />Marked, not cut</span>}
      {gaps && <span><i className="pg-dot pg-dot-gap" />Does not close</span>}
    </p>
  );
}
