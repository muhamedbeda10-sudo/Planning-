import type { HandBlock, HandNow, HandOpen, HandSheet, MadePiece, MadeSheet } from "./api";
import type { Part, Piece, Point, Ring } from "./handGeo";

// Changing a nest by hand (D255): what the page works out of the server's answer. Every change itself is a call (api.handDo).

/** Which drawing the page opens on: its number, and the program of the saved nest where the drawing is one of that. */
export interface Drawn { layout: number; program?: number }
/** The page's address; with no drawing it opens on the first program. */
export const handHref = (nest: string, block: string, d?: Drawn) => `/nest-sheet/?nest=${encodeURIComponent(nest)}&block=${encodeURIComponent(block)}${d ? `&layout=${d.layout}${d.program ? `&program=${d.program}` : ""}` : ""}`;

const spots = (s: { pieces: (Piece | MadePiece)[] }) => s.pieces.map((p) => [p[0], p[1].toFixed(1), p[2].toFixed(1), Math.round(p[3])].join());
/** Which program (from 0) of the sheets on the page a drawing is. A drawing of the nest as made: the sheet that stands for it (drawings that are the
 *  same sheet are one program). Of a saved nest, also one put back as it was made: the program it names; a save made before they did opens the first. When a draft changed the sheets since,
 *  it is the one with the most pieces still where the drawing has them. */
export function programOf(o: Pick<HandOpen, "plan" | "sheets" | "versions"> & { block: { sheets: MadeSheet[] } }, sheets: HandSheet[], d?: Drawn): number {
  if (!d) return 0;
  if (!o.plan && !d.program && o.versions.length > 0 && !o.versions[0].original) return 0;
  const from = d.program ? o.sheets : o.block.sheets, i = d.program ? d.program - 1 : from.findIndex((s) => s.lay?.includes(d.layout - 1));
  if (!from[i]) return 0;
  const was = new Set(spots(from[i])), same = sheets.map((s) => spots(s).filter((x) => was.has(x)).length), most = Math.max(0, ...same);
  return same[i] === most ? i : same.indexOf(most);
}

const ring = (r: Ring) => `M${r.map((p) => p.join(" ")).join("L")}Z`;
/** A part's outline as an SVG path; `whole`: with its holes. */
export function pathOf(p: Part, whole = true): string {
  return ring(p.out) + (whole ? p.holes.map(ring).join("") + p.circles.map(([x, y, r]) => `M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0Z`).join("") : "");
}
/** The colour of each part: one for a type, the biggest first. */
export function colours(b: HandBlock): string[] {
  const nos = [...new Set([...b.parts].sort((p, q) => q.area - p.area).map((p) => p.no))];
  return b.parts.map((p) => `var(--viz-${(nos.indexOf(p.no) % 8) + 1})`);
}
export const sizeOf = (p: Part): [number, number] => { const x = p.out.map((q) => q[0]), y = p.out.map((q) => q[1]); return [Math.max(...x) - Math.min(...x), Math.max(...y) - Math.min(...y)]; };

/** The pieces where they stand on the screen: the server's places and the moves it has not answered yet. */
export function placed(s: HandSheet | undefined, moves: ReadonlyMap<number, Point>[]): Piece[] {
  if (!s) return [];
  return moves.length ? s.pieces.map((p) => moves.reduce<Piece>((q, m) => { const v = m.get(q[4].id); return v ? [q[0], q[1] + v[0], q[2] + v[1], q[3], q[4]] : q; }, p)) : s.pieces;
}

/** On a narrow screen the sheet stands on its end, its left end up: an arrow's way on the screen as a way on the sheet. */
export type Way = "left" | "right" | "up" | "down";
export const wayOf = (key: Way, upright: boolean): Way => (upright ? ({ down: "right", up: "left", left: "down", right: "up" } as const)[key] : key);
export const VECTOR: Record<Way, Point> = { right: [1, 0], left: [-1, 0], down: [0, 1], up: [0, -1] };

/** What stands in the way of saving, in words; null when nothing does. */
export function unready(now: HandNow): string | null {
  const wrong = now.programs.filter((p) => p.fault);
  if (wrong.length) return `Program ${wrong.map((p) => p.program).join(", ")}: ${wrong[0].fault}`;
  const off = now.off.reduce((n, o) => n + Math.max(0, o.pieces), 0);
  return off ? `${off} piece${off === 1 ? "" : "s"} off the sheets` : null;
}
/** Whether a figure moved for the better or the worse against the nest as it was made. */
export function against(now: number | undefined, before: number | undefined, digits = 0, more: "good" | "bad" = "bad"): "success" | "warning" | undefined {
  if (now === undefined || before === undefined || Math.abs(now - before) < 0.5 / 10 ** digits) return undefined;
  return now > before === (more === "good") ? "success" : "warning";
}
