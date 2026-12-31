"use client";

import { memo, useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type PointerEvent as Press, type ReactNode } from "react";
import { Maximize2, ZoomIn, ZoomOut } from "lucide-react";
import { IconButton } from "hadi-ui";
import { moved, turn, type Geometry, type Piece, type Point, type Rules } from "@/lib/handGeo";
import { wayOf, type Way } from "@/lib/handNest";

// The sheet a person works on: its pieces to scale, dragged with a mouse or a finger. While one moves it snaps to what is near and says in red
// where it cannot lie; let go, the move is one call and the server's answer is what stands. On a narrow screen the sheet stands on its end.

export type Tool = "move" | "fill" | "measure";
/** A piece on its way from the list of those off the sheets: the shape, and where the pointer is. */
export interface Fresh { k: number; x: number; y: number }
interface View { x: number; y: number; w: number; h: number }
type Hand =
  | { kind: "drag"; from: Point; set: Piece[]; rest: Piece[]; alone: boolean; went: boolean }
  | { kind: "pan"; from: Point; view: View; tap: boolean }
  | { kind: "box"; from: Point; add: boolean }
  | { kind: "pinch"; gap: number; mid: Point; view: View };
interface Drag { by: Point; ids: ReadonlySet<number>; bad: ReadonlySet<number>; shared: number[][] }

const NARROW = 620, NEAREST = 160, FARTHEST = 9000;

export function Sheet({ geo, paths, fills, pieces, rules, picked, wrong, tool, many, magnet, fresh, still, label, onPick, onMove, onArea, onDrop, onFresh, onKey, children }: {
  geo: Geometry; paths: string[]; fills: string[]; pieces: Piece[]; rules: Rules; picked: ReadonlySet<number>; wrong: ReadonlySet<number>; tool: Tool; many: boolean; magnet: boolean;
  fresh: Fresh | null; still: boolean; label: string;
  onPick: (ids: number[]) => void; onMove: (ids: number[], by: Point, alone: boolean) => void; onArea: (a: { at: Point } | { area: [number, number, number, number] }) => void;
  onDrop: (ids: number[], to: string) => void; onFresh: (at: Point | null) => void; onKey: (e: React.KeyboardEvent, way: (w: Way) => Way) => void; children: ReactNode;
}) {
  const { W, H } = geo.plate, box = useRef<HTMLDivElement>(null), svg = useRef<SVGSVGElement>(null), hatch = useId();
  const [size, setSize] = useState<{ w: number; h: number } | null>(null), [zoomed, setZoomed] = useState<{ up: boolean; view: View } | null>(null);
  const [drag, setDrag] = useState<Drag | null>(null), [area, setArea] = useState<[Point, Point] | null>(null), [dots, setDots] = useState<Point[]>([]), [ghost, setGhost] = useState<{ p: Piece; bad: boolean } | null>(null);
  const hand = useRef<Hand | null>(null), fingers = useRef(new Map<number, Point>());
  useLayoutEffect(() => {
    const el = box.current!, read = () => setSize((s) => (s && s.w === el.clientWidth && s.h === el.clientHeight ? s : { w: el.clientWidth, h: el.clientHeight })), o = new ResizeObserver(read);
    read(); o.observe(el);
    return () => o.disconnect();
  }, []);
  const up = !!size && size.w < NARROW;
  const whole = useMemo<View>(() => {
    const w = up ? H : W, h = up ? W : H, room = 24, s = size && size.w && size.h ? size : { w: 1000, h: 500 }, k = Math.max((w + 2 * room) / s.w, (h + 2 * room) / s.h);
    return { x: w / 2 - (s.w * k) / 2, y: h / 2 - (s.h * k) / 2, w: s.w * k, h: s.h * k };
  }, [size, up, W, H]);
  const view = zoomed && zoomed.up === up ? zoomed.view : whole, px = view.w / (size?.w || 1000);
  const setView = (v: View) => setZoomed({ up, view: v });
  const screen = (x: number, y: number): Point => (up ? [H - y, x] : [x, y]);
  const at = (e: { clientX: number; clientY: number }): Point => {
    const r = svg.current!.getBoundingClientRect(), u = view.x + (e.clientX - r.left) * px, v = view.y + (e.clientY - r.top) * px;
    return up ? [v, H - u] : [u, v];
  };
  const zoom = useCallback((k: number, cx?: number, cy?: number) => {
    const r = svg.current!.getBoundingClientRect(), fx = cx === undefined ? 0.5 : (cx - r.left) / r.width, fy = cy === undefined ? 0.5 : (cy - r.top) / r.height, w = Math.min(FARTHEST, Math.max(NEAREST, view.w * k)), z = w / view.w;
    setZoomed({ up, view: { x: view.x + view.w * fx * (1 - z), y: view.y + view.h * fy * (1 - z), w, h: view.h * z } });
  }, [view, up]);
  useEffect(() => {      // React's own wheel listener may not stop the page from scrolling
    const el = svg.current!, on = (e: WheelEvent) => { if (!e.ctrlKey && !e.metaKey) return; e.preventDefault(); zoom(e.deltaY > 0 ? 1.18 : 1 / 1.18, e.clientX, e.clientY); };
    el.addEventListener("wheel", on, { passive: false });
    return () => el.removeEventListener("wheel", on);
  }, [zoom]);

  // ---- the hand
  const pull = (set: Piece[], rest: Piece[], by: Point, e: { ctrlKey: boolean; metaKey: boolean; pointerType: string }): Drag => {
    const v = magnet && !e.ctrlKey && !e.metaKey ? geo.magnet(set.map((p) => moved(p, by)), rest, rules, Math.min(70, Math.max(5, (e.pointerType === "touch" ? 20 : 13) * px))) : null;
    const to: Point = v ? [by[0] + v[0], by[1] + v[1]] : by, now = set.map((p) => moved(p, to));
    return { by: to, ids: new Set(set.map((p) => p[4].id)), bad: new Set(now.filter((p) => geo.bad(p, rest, rules)).map((p) => p[4].id)), shared: now.flatMap((p) => rest.flatMap((q) => geo.lines(p, q))) };
  };
  const target = (e: { clientX: number; clientY: number }) => (document.elementFromPoint(e.clientX, e.clientY)?.closest("[data-drop]") as HTMLElement | null)?.dataset.drop;
  const mark = (to?: string) => document.querySelectorAll<HTMLElement>("[data-drop]").forEach((x) => x.toggleAttribute("data-over", !!to && x.dataset.drop === to));
  const down = (e: Press<SVGSVGElement>) => {
    if (e.button > 1) return;
    fingers.current.set(e.pointerId, [e.clientX, e.clientY]);
    svg.current!.setPointerCapture(e.pointerId);
    if (fingers.current.size === 2) {
      const [a, b] = [...fingers.current.values()];
      setDrag(null); setArea(null);
      hand.current = { kind: "pinch", gap: Math.hypot(a[0] - b[0], a[1] - b[1]), mid: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], view };
      return;
    }
    const m = at(e), id = Number((e.target as Element).closest("[data-piece]")?.getAttribute("data-piece")), p = pieces.find((q) => q[4].id === id);
    if (e.button === 1 || (tool === "move" && !p && e.pointerType === "touch")) { hand.current = { kind: "pan", from: [e.clientX, e.clientY], view, tap: true }; return; }
    if (tool === "measure") { const c = geo.corner(m, pieces, 16 * px); setDots((d) => (d.length === 1 ? [d[0], c] : [c])); return; }
    if (tool === "fill" || !p) { hand.current = { kind: "box", from: m, add: e.shiftKey || many }; return; }
    if (many || e.shiftKey) { onPick(picked.has(id) ? [...picked].filter((x) => x !== id) : [...picked, id]); return; }
    const ids = picked.has(id) ? picked : new Set(geo.along(pieces, new Set([id]), true).map((q) => q[4].id)), set = geo.along(pieces, ids, e.altKey);
    if (!picked.has(id)) onPick([...ids]);
    if (!still) hand.current = { kind: "drag", from: m, set, rest: pieces.filter((q) => !set.includes(q)), alone: e.altKey, went: false };
  };
  const move = (e: Press<SVGSVGElement>) => {
    if (fingers.current.has(e.pointerId)) fingers.current.set(e.pointerId, [e.clientX, e.clientY]);
    const h = hand.current;
    if (!h) return;
    if (h.kind === "pinch") {
      if (fingers.current.size < 2) return;
      const [a, b] = [...fingers.current.values()], r = svg.current!.getBoundingClientRect(), s = h.view.w / r.width, mid: Point = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
      const z = Math.min(FARTHEST, Math.max(NEAREST, (h.view.w * h.gap) / Math.max(20, Math.hypot(a[0] - b[0], a[1] - b[1])))) / h.view.w;
      setView({ x: h.view.x + (h.mid[0] - r.left) * s - (mid[0] - r.left) * s * z, y: h.view.y + (h.mid[1] - r.top) * s - (mid[1] - r.top) * s * z, w: h.view.w * z, h: h.view.h * z });
    } else if (h.kind === "pan") {
      if (Math.hypot(e.clientX - h.from[0], e.clientY - h.from[1]) > 8) h.tap = false;
      if (!h.tap) setView({ ...h.view, x: h.view.x - (e.clientX - h.from[0]) * px, y: h.view.y - (e.clientY - h.from[1]) * px });
    } else if (h.kind === "box") setArea([h.from, at(e)]);
    else {
      const m = at(e), by: Point = [m[0] - h.from[0], m[1] - h.from[1]];
      if (!h.went && Math.hypot(...by) < 4 * px) return;
      h.went = true;
      setDrag(pull(h.set, h.rest, by, e)); mark(target(e));
    }
  };
  const drop = (e: Press<SVGSVGElement>) => {
    fingers.current.delete(e.pointerId);
    const h = hand.current, d = drag, b = area;
    if (!h || (h.kind === "pinch" && fingers.current.size)) return;
    hand.current = null; setDrag(null); setArea(null); mark();
    if (e.type === "pointercancel") return;
    if (h.kind === "pan") { if (h.tap && !many) onPick([]); return; }
    if (h.kind === "box") {
      const z: [number, number, number, number] = [Math.min(h.from[0], b?.[1][0] ?? h.from[0]), Math.min(h.from[1], b?.[1][1] ?? h.from[1]), Math.max(h.from[0], b?.[1][0] ?? h.from[0]), Math.max(h.from[1], b?.[1][1] ?? h.from[1])], big = z[2] - z[0] > 25 * px || z[3] - z[1] > 25 * px;
      if (tool === "fill") { onArea(big ? { area: z } : { at: h.from }); return; }
      const inside = big ? pieces.filter((p) => { const q = geo.box(p); return q[0] > z[0] && q[1] > z[1] && q[2] < z[2] && q[3] < z[3]; }).map((p) => p[4].id) : [];
      onPick(h.add ? [...new Set([...picked, ...inside])] : inside);
      return;
    }
    if (h.kind !== "drag" || !h.went || !d) return;
    const to = target(e), ids = h.set.map((p) => p[4].id);
    if (to) onDrop(ids, to);
    else onMove(ids, d.by, h.alone);
  };

  // ---- a piece from the list beside the sheet: it follows the pointer over the page until it is let go
  const over = useRef<{ move: (e: PointerEvent) => void; end: (e: PointerEvent) => void }>({ move: () => {}, end: () => {} });
  const held = (e: PointerEvent): Piece | null => {
    const r = svg.current!.getBoundingClientRect();
    if (!fresh || e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) return null;
    const m = at(e), b = geo.shape(fresh.k, 0).box, p: Piece = [fresh.k, m[0] - (b[0] + b[2]) / 2, m[1] - (b[1] + b[3]) / 2, 0, { id: 0 }];
    return moved(p, pull([p], pieces, [0, 0], e).by);
  };
  useEffect(() => {
    over.current = {
      move: (e) => { const p = held(e); setGhost(p && { p, bad: geo.bad(p, pieces, rules) }); },
      end: (e) => {
        const p = held(e);
        setGhost(null);
        if (p) { const b = geo.box(p); onFresh([b[0], b[1]]); } else onFresh(null);
      },
    };
  });
  useEffect(() => {
    if (!fresh) return;
    const go = (e: PointerEvent) => over.current.move(e), end = (e: PointerEvent) => over.current.end(e), no = () => { setGhost(null); onFresh(null); };
    window.addEventListener("pointermove", go); window.addEventListener("pointerup", end); window.addEventListener("pointercancel", no);
    return () => { window.removeEventListener("pointermove", go); window.removeEventListener("pointerup", end); window.removeEventListener("pointercancel", no); };
  // eslint-disable-next-line react-hooks/exhaustive-deps -- once for each piece taken: what it does is read when it happens
  }, [fresh]);

  const hair = useMemo(() => pieces.flatMap((p, i) => pieces.slice(i + 1).flatMap((q) => geo.lines(p, q, true))), [geo, pieces]);
  const end = pieces.length ? Math.max(...pieces.map((p) => geo.box(p)[2])) : 0, clean = W - end, [cu, cv] = screen(end + clean / 2, H / 2), line = (l: number[]) => `M${l[0]} ${l[1]}L${l[2]} ${l[3]}`;
  const [w, h] = up ? [H, W] : [W, H], e = rules.edge, ruler = tool === "measure" ? dots : [];
  const shown = drag ? [...pieces.filter((p) => !drag.ids.has(p[4].id)), ...pieces.filter((p) => drag.ids.has(p[4].id))] : pieces;      // what moves lies on top
  return (<>
    <div className="pg-hand-sheet" ref={box} dir="ltr">
      <svg ref={svg} role="application" tabIndex={0} aria-label={label} data-tool={tool} viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`} style={{ "--px": px } as React.CSSProperties}
        onPointerDown={down} onPointerMove={move} onPointerUp={drop} onPointerCancel={drop} onKeyDown={(k) => { if (k.key === "0") setZoomed(null); else onKey(k, (x) => wayOf(x, up)); }}>
        <defs><pattern id={hatch} width="26" height="26" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="7" height="26" className="pg-hand-hatch" /></pattern></defs>
        <rect className="pg-hand-plate" width={w} height={h} /><rect className="pg-hand-edge" x={e} y={e} width={Math.max(0, w - 2 * e)} height={Math.max(0, h - 2 * e)} />
        {clean > 170 && pieces.length > 0 && <text className="pg-hand-free" x={cu} y={cv} fontSize={Math.min(66, clean / 7)}>{Math.round(clean)} mm free</text>}
        <g transform={up ? `matrix(0 1 -1 0 ${H} 0)` : undefined}>
          {shown.map((p) => { const id = p[4].id, mine = drag?.ids.has(id); return (
            <One key={id} p={p} d={paths[p[0]]} fill={fills[p[0]]} on={picked.has(id)} bad={mine ? drag!.bad.has(id) : wrong.has(id)} dx={mine ? drag!.by[0] : 0} dy={mine ? drag!.by[1] : 0} hatch={hatch} />
          ); })}
          {ghost && <One p={ghost.p} d={paths[ghost.p[0]]} fill={fills[ghost.p[0]]} on bad={ghost.bad} dx={0} dy={0} hatch={hatch} />}
          <path className="pg-hand-hair" d={drag ? "" : hair.map(line).join("")} /><path className="pg-hand-one" d={(drag?.shared ?? []).map(line).join("")} />
          {area && <path className="pg-hand-area" d={`M${area[0][0]} ${area[0][1]}H${area[1][0]}V${area[1][1]}H${area[0][0]}Z`} />}
          {ruler.map((d, i) => <circle key={i} className="pg-hand-dot" cx={d[0]} cy={d[1]} r={5 * px} />)}
          {ruler.length > 1 && <path className="pg-hand-ruler" d={line([...ruler[0], ...ruler[1]])} />}
        </g>
        {shown.map((p) => { const id = p[4].id, by = drag?.ids.has(id) ? drag.by : [0, 0], [lx, ly, r] = geo.labels[p[0]], [c, s] = turn(p[3]), [u, v] = screen(c * lx - s * ly + p[1] + by[0], s * lx + c * ly + p[2] + by[1]);
          return <text key={id} className="pg-hand-no" x={u} y={v} fontSize={Math.min(64, Math.max(11, r * 1.05))}>{geo.parts[p[0]].no}</text>; })}
        {ruler.length > 1 && (() => { const [u, v] = screen((ruler[0][0] + ruler[1][0]) / 2, (ruler[0][1] + ruler[1][1]) / 2); return <text className="pg-hand-far" x={u} y={v - 10 * px} fontSize={18 * px}>{Math.hypot(ruler[0][0] - ruler[1][0], ruler[0][1] - ruler[1][1]).toFixed(1)} mm</text>; })()}
      </svg>
    </div>
    <div className="pg-hand-under">
      {children}
      <div className="hd-row"><IconButton label="Smaller" icon={<ZoomOut />} onClick={() => zoom(1.4)} /><IconButton label="Larger" icon={<ZoomIn />} onClick={() => zoom(0.7)} /><IconButton label="The whole sheet" icon={<Maximize2 />} onClick={() => setZoomed(null)} /></div>
    </div>
  </>);
}

const One = memo(function One({ p, d, fill, on, bad, dx, dy, hatch }: { p: Piece; d: string; fill: string; on: boolean; bad: boolean; dx: number; dy: number; hatch: string }) {
  const f = p[4];
  return (
    <g data-piece={f.id} className="pg-hand-piece" data-on={on || undefined} data-bad={bad || undefined} data-lock={f.lock} data-apart={f.apart} transform={`translate(${p[1] + dx} ${p[2] + dy}) rotate(${p[3]})`} style={{ "--piece": fill } as React.CSSProperties}>
      <path d={d} fillRule="evenodd" />{f.lock && <path d={d} fillRule="evenodd" style={{ fill: `url(#${hatch})` }} />}
    </g>
  );
});
