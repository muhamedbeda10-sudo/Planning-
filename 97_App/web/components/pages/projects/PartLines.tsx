"use client";

import { useCallback, useRef, useState } from "react";
import { BoxSelect, PenLine, Scissors, Trash2, Undo2 } from "lucide-react";
import { Button, Dialog, Failed, Loading, Status, Zoomable } from "hadi-ui";
import { projects } from "@/lib/api";
import { curvePath, offText, partLine, viewOf, type Off, type Part, type PartLine, type View } from "@/lib/projects";
import { useApi } from "@/lib/useApi";

// The lines of one part, large: press a hole, a letter or a line of the outline, then delete it or have it marked without being cut. The
// drawing itself stays as it was uploaded: every line can be brought back. Nothing is saved before Save.

interface Props { view: View; part: Part; busy: boolean; onClose: () => void; onSave: (seen: number, lines: Off) => Promise<void> }

export function PartLines({ view, part, ...rest }: Props) {
  const [why, setWhy] = useState("");      // a refusal stands over the reading that follows it: another screen changed this part
  const read = useApi(`project-lines:${view.model}:${view.version}:${part.key}:${part.seen}`, () => projects.lines(view.model, view.version, part.key));
  if (read.data && !read.loading) return <Lines key={read.data.seen} part={part} data={read.data} why={why} setWhy={setWhy} {...rest} />;
  return <Dialog open wide onClose={rest.onClose} title="Lines of this part">{read.error ? <Failed title="The lines could not be read" onRetry={read.reload}>{read.error}</Failed> : <Loading rows={6} label="Reading the lines" />}</Dialog>;
}

function Lines({ part, data, why, setWhy, busy, onClose, onSave }: Omit<Props, "view"> & { data: { seen: number; off: Off; lines: PartLine[]; box: Part["box"] }; why: string; setWhy: (why: string) => void }) {
  const [steps, setSteps] = useState<Off[]>([data.off]);
  const [on, setOn] = useState<string[]>([]);
  const [size, setSize] = useState<[number, number]>([700, 420]);
  const measure = useCallback((el: SVGSVGElement | null) => {
    if (!el) return;
    const watch = new ResizeObserver(([e]) => setSize([Math.round(e.contentRect.width) || 700, Math.round(e.contentRect.height) || 420]));
    watch.observe(el);
    return () => watch.disconnect();
  }, []);
  const down = useRef<[number, number]>([0, 0]);
  const [boxing, setBoxing] = useState(false);
  const [frame, setFrame] = useState<[number, number, number, number] | null>(null);      // the box being drawn: from, to (in the drawing's mm)
  const spot = (e: React.PointerEvent<SVGSVGElement>): [number, number] => { const q = new DOMPoint(e.clientX, e.clientY).matrixTransform(e.currentTarget.getScreenCTM()!.inverse()); return [q.x, q.y]; };
  /** what lies whole in the box is picked too */
  const boxed = (svg: SVGSVGElement) => {
    if (frame && Math.hypot(frame[2] - frame[0], frame[3] - frame[1]) > 5 * px) {
      const [x0, x1, y0, y1] = [Math.min(frame[0], frame[2]), Math.max(frame[0], frame[2]), Math.min(frame[1], frame[3]), Math.max(frame[1], frame[3])];
      const some = [...svg.querySelectorAll<SVGGElement>("[data-line]")].filter((g) => { const b = g.getBBox(); return b.x >= x0 && b.y >= y0 && b.x + b.width <= x1 && b.y + b.height <= y1; }).map((g) => g.dataset.line!);
      setOn((s) => [...new Set([...s, ...some])]);
    }
    setFrame(null);
  };
  const off = steps[steps.length - 1], dirty = JSON.stringify(off) !== JSON.stringify(data.off);
  const picked = data.lines.filter((l) => on.includes(l.id));
  const step = (next: Off) => { setSteps((s) => [...s, next]); setOn([]); setWhy(""); };
  /** another line of the outline is deleted or comes back: what was joined straight is asked again */
  const without = (keys: string[]) => Object.fromEntries(Object.entries(off).filter(([k]) => !keys.includes(k) && (k !== "join" || !picked.some((l) => l.where === "outline")))) as Off;
  const take = (how: "gone" | "mark") => step({ ...without(on), ...Object.fromEntries(on.map((k) => [k, how])) });
  const toggle = (id: string) => setOn((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));
  const box = viewOf([data.box], 0.06), px = Math.max(box[2] / size[0], box[3] / size[1]);
  const press = (id: string) => (e: React.MouseEvent) => { if (Math.hypot(e.clientX - down.current[0], e.clientY - down.current[1]) < 5) toggle(id); };
  const save = async () => { try { await onSave(data.seen, off); onClose(); } catch (e) { setWhy(e instanceof Error ? e.message : String(e)); } };
  const state = (l: PartLine): "cut" | "gone" | "mark" => (off[l.id] as "gone" | "mark" | undefined) ?? "cut";
  const word = { cut: "cut", gone: "deleted", mark: "marked, not cut" };
  return (
    <Dialog open wide onClose={onClose} dirty={dirty} title={`Lines of ${partLine(part)}`} actions={<>
      <Button icon={<Undo2 />} disabled={busy || steps.length < 2} onClick={() => { setSteps((s) => s.slice(0, -1)); setOn([]); }}>Undo</Button>
      <Button disabled={busy || !Object.keys(off).length} onClick={() => step({})}>Bring all back</Button>
      <Button variant="main" busy={busy} disabled={!dirty} onClick={() => void save()}>Save</Button>
    </>}>
      <div className="pg-line-edit">
        <Zoomable label="The part" min={1} max={12} height="var(--pg-lines-box)">
          <svg ref={measure} className="pg-part-lines" viewBox={box.join(" ")} preserveAspectRatio="xMidYMid meet" aria-label="The lines of the part" data-boxing={boxing || undefined}
            onPointerDown={(e) => { down.current = [e.clientX, e.clientY]; if (boxing) { e.stopPropagation(); const [x, y] = spot(e); setFrame([x, y, x, y]); } }}
            onPointerMove={(e) => { if (!frame) return; e.stopPropagation(); if (!e.currentTarget.hasPointerCapture(e.pointerId) && Math.hypot(e.clientX - down.current[0], e.clientY - down.current[1]) > 5) e.currentTarget.setPointerCapture(e.pointerId); const [x, y] = spot(e); setFrame([frame[0], frame[1], x, y]); }}
            onPointerUp={(e) => boxed(e.currentTarget)} onPointerCancel={() => setFrame(null)}>
            {[...data.lines].sort((a, b) => Number(b.where === "outline") - Number(a.where === "outline")).map((l) => {
              const d = curvePath(l), what = `${l.where === "outline" ? "Line of the outline" : l.where === "letters" ? "Inside of a letter" : "Hole"}, ${word[state(l)]}`;
              return (
                <g key={l.id} data-line={l.id} data-state={state(l)} data-on={on.includes(l.id) || undefined} role="button" tabIndex={0} aria-label={what} aria-pressed={on.includes(l.id)} onClick={press(l.id)}
                  onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(l.id); } }}>
                  <path d={d} className="pg-l-hit" data-closed={l.where !== "outline" || undefined} strokeWidth={12 * px} />
                  <path d={d} className="pg-l-line"><title>{what}</title></path>
                </g>
              );
            })}
            {frame && <rect className="pg-l-box" x={Math.min(frame[0], frame[2])} y={Math.min(frame[1], frame[3])} width={Math.abs(frame[2] - frame[0])} height={Math.abs(frame[3] - frame[1])} />}
          </svg>
        </Zoomable>
        <p className="pg-legend">
          <span><i className="pg-l-key" />Cut</span><span><i className="pg-l-key" data-state="mark" />Marked, not cut</span><span><i className="pg-l-key" data-state="gone" />Deleted</span>
        </p>
        <div className="pg-picked-part">
          <span className="hd-grow" role="status">{picked.length ? `${picked.length} ${picked.length > 1 ? "lines" : "line"} picked` : offText(off) || <span className="hd-muted">{boxing ? "Draw a box round the lines" : "Press a line, a hole or a letter"}</span>}</span>
          <Button icon={<BoxSelect />} aria-pressed={boxing} variant={boxing ? undefined : "quiet"} onClick={() => setBoxing(!boxing)}>Pick with a box</Button>
          {on.length > 0 && <Button variant="quiet" onClick={() => setOn([])}>Pick none</Button>}
          <Button icon={<Trash2 />} disabled={busy || !picked.some((l) => state(l) !== "gone")} onClick={() => take("gone")}>Delete</Button>
          <Button icon={<PenLine />} disabled={busy || !picked.length || picked.some((l) => l.where === "outline")} onClick={() => take("mark")}>Mark, do not cut</Button>
          <Button icon={<Scissors />} disabled={busy || !picked.some((l) => state(l) !== "cut")} onClick={() => step(without(on))}>Cut it again</Button>
        </div>
        {why && <p role="alert"><Status tone="danger">{why}</Status></p>}
      </div>
    </Dialog>
  );
}
