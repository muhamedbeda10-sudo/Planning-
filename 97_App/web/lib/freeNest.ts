// #378 Free nesting (ADR 0039): the list of parts to nest, as the page keeps it. The server takes the same lines and adds
// a part given twice the same way (core/free_nest.lines_value); the engine reads every figure.
import type { FreeJob, FreeLine, FreePart, FreeTotals } from "./api.ts";

/** A part's identity: model, plan group, part name, thickness, material, sheet size. */
export const lineKey = (l: Pick<FreeLine, "model" | "assy" | "part" | "thk" | "mat" | "size">) => [l.model, l.assy, l.part, l.thk, l.mat, l.size].join("|");

export const MAX_QTY = 10000, MAX_UNITS = 1000;     // core/free_nest.py MAX_QTY, MAX_UNITS

/** lines + more: a part already listed takes the pieces of the new line; two whole-unit lines add their units, with loose
 *  pieces the line is loose. Pieces over MAX_QTY are kept: the server refuses them with the part's name. */
export function addLines(lines: FreeLine[], more: FreeLine[]): FreeLine[] {
  const out = lines.map((l) => ({ ...l }));
  const at = new Map(out.map((l, i) => [lineKey(l), i])), chosen = new Map(sheetGroups(lines).map((g) => [g.key, g.sheet]));
  for (const given of more) {
    const sheet = given.sheet ?? chosen.get(groupKey(given)), m = sheet ? { ...given, sheet } : given;      // what is added goes on the sheet chosen for its thickness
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

// ---------------------------------------------------------------- the trials: those of the same parts stand together, the best figure of each marked

/** {job: the name of its group}: jobs of the same parts in the same numbers; two groups that read the same are told apart by a number */
export function trialGroups(jobs: Pick<FreeJob, "id" | "same" | "what">[]): Record<string, string> {
  const name = new Map<string, string>(), used = new Map<string, number>();
  for (const j of jobs) if (!name.has(j.same)) { const n = (used.get(j.what) ?? 0) + 1; used.set(j.what, n); name.set(j.same, n > 1 ? `${j.what} (other parts, ${n})` : j.what); }
  return Object.fromEntries(jobs.map((j) => [j.id, name.get(j.same)!]));
}
export type Figure = "sheets" | "layouts" | "use_pct" | "cut_m" | "pierces";
/** it has the best figure of the finished trials of its parts, and they differ in it. One that left pieces out is not compared: fewer sheets are no wonder */
export function isBest(j: FreeJob, all: FreeJob[], k: Figure): boolean {
  const whole = (x: FreeJob): x is FreeJob & { totals: FreeTotals } => x.state === "done" && !!x.totals && !x.missing && x.totals.placed >= x.totals.pieces;
  if (!whole(j) || j.totals[k] == null) return false;
  const of = all.filter((x) => x.same === j.same).filter(whole).map((x) => x.totals[k]).filter((v): v is number => v != null);
  return new Set(of).size > 1 && j.totals[k] === (k === "use_pct" ? Math.max(...of) : Math.min(...of));
}

// ---------------------------------------------------------------- the sheet to nest on, one choice for a material and thickness

/** the sheets the operator has cut; another one is typed */
export const SHEETS = ["1220x2440", "1500x3000", "1220x2600"];
/** a typed sheet as the server takes it, the short side first ("3000 × 1500" is 1500x3000), else null (core/free_nest._sheet) */
export function sheetValue(v: string): string | null {
  const m = /^(\d{3,4})[x×*](\d{3,4})$/i.exec(v.replace(/\s/g, ""));
  if (!m) return null;
  const [a, b] = [Number(m[1]), Number(m[2])].sort((x, y) => x - y);
  return a >= 300 && b <= 6500 ? `${a}x${b}` : null;
}
export interface SheetGroup { key: string; mat: string; thk: number; plan: string[]; sheet: string | null }
const groupKey = (l: Pick<FreeLine, "mat" | "thk">) => `${l.mat}|${l.thk}`;
/** the materials and thicknesses in the list: the plan's sheets of each, and the sheet chosen for all of it */
export function sheetGroups(lines: FreeLine[]): SheetGroup[] {
  const out = new Map<string, SheetGroup>();
  for (const l of lines) {
    const g = out.get(groupKey(l)) ?? { key: groupKey(l), mat: l.mat, thk: l.thk, plan: [], sheet: l.sheet ?? null };
    if (!g.plan.includes(l.size)) g.plan.push(l.size);
    out.set(g.key, { ...g, sheet: g.sheet === (l.sheet ?? null) ? g.sheet : null });
  }
  return [...out.values()].sort((a, b) => a.mat.localeCompare(b.mat) || a.thk - b.thk);
}
/** the lines of a material and thickness on another sheet; null = the plan's own again */
export const onSheet = (lines: FreeLine[], key: string, sheet: string | null): FreeLine[] =>
  lines.map((l) => (groupKey(l) === key ? { ...l, sheet: sheet ?? undefined } : l));
