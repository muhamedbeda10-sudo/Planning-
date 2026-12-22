// #378 Free nesting (ADR 0039): the list of parts to nest, as the page keeps it. The server takes the same lines and adds
// a part given twice the same way (core/free_nest.lines_value); the engine reads every figure.
import type { FreeLine, FreePart } from "./api.ts";

/** A part's identity: model, plan group, part name, thickness, material, sheet size. */
export const lineKey = (l: Pick<FreeLine, "model" | "assy" | "part" | "thk" | "mat" | "size">) => [l.model, l.assy, l.part, l.thk, l.mat, l.size].join("|");

export const MAX_QTY = 10000, MAX_UNITS = 1000;     // core/free_nest.py MAX_QTY, MAX_UNITS

/** lines + more: a part already listed takes the pieces of the new line; two whole-unit lines add their units, with loose
 *  pieces the line is loose. Pieces over MAX_QTY are kept: the server refuses them with the part's name. */
export function addLines(lines: FreeLine[], more: FreeLine[]): FreeLine[] {
  const out = lines.map((l) => ({ ...l }));
  const at = new Map(out.map((l, i) => [lineKey(l), i]));
  for (const m of more) {
    const i = at.get(lineKey(m));
    if (i === undefined) { at.set(lineKey(m), out.length); out.push({ ...m }); continue; }
    const o = out[i];
    out[i] = { ...o, qty: o.qty + m.qty, units: o.units && m.units ? o.units + m.units : 0 };
  }
  return out;
}

/** n whole units of a model: every Bodor part of one unit, times n. */
export const unitLines = (parts: FreePart[], n: number): FreeLine[] => parts.map((p) => ({ ...partLine(p, p.per_unit * n), units: n }));

/** loose pieces of one part */
export const partLine = (p: FreePart, qty: number): FreeLine => ({ model: p.model, assy: p.assy, part: p.part, thk: p.thk, mat: p.mat, size: p.size, qty, units: 0 });

/** a whole number from 1 to max typed in a box, else null (not taken): pieces (MAX_QTY) or units (MAX_UNITS) */
export function countValue(v: string, max = MAX_QTY): number | null {
  const n = v.trim() === "" ? NaN : Number(v);
  return Number.isInteger(n) && n >= 1 && n <= max ? n : null;
}
