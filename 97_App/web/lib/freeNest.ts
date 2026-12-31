// #378 Nest (ADR 0039): the list of parts to nest, as the page keeps it. The server takes the same lines and adds
// a part given twice the same way (core/free_nest.lines_value); the engine reads every figure.
import type { FreeJob, FreeLine, FreePart, FreeTotals, OperatorProgram } from "./api.ts";

/** A part's identity: model, plan group, part name, thickness, material, sheet size. */
export const lineKey = (l: Pick<FreeLine, "model" | "assy" | "part" | "thk" | "mat" | "size">) => [l.model, l.assy, l.part, l.thk, l.mat, l.size].join("|");

export const MAX_QTY = 10000, MAX_UNITS = 1000;     // core/free_nest.py MAX_QTY, MAX_UNITS

/** lines + more: a part already listed takes the pieces of the new line; two whole-unit lines add their units, with loose
 *  pieces the line is loose. Pieces over MAX_QTY are kept: the server refuses them with the part's name. */
export function addLines(lines: FreeLine[], more: FreeLine[]): FreeLine[] {
  const out = lines.map((l) => ({ ...l }));
  const at = new Map(out.map((l, i) => [lineKey(l), i])), chosen = new Map(sheetGroups(lines).map((g) => [g.key, g.sheet]));
  for (const given of more) {
    const sheet = given.sheet ?? chosen.get(stockKey(given)), m = sheet ? { ...given, sheet } : given;      // what is added goes on the sheet chosen for its thickness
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

// ---------------------------------------------------------------- a drawing that is not confirmed (R23)

/** what is sent: the lines, and for each model counted from a drawing that is not confirmed the sign of that list */
export function startBody(lines: FreeLine[]) {
  const draft = Object.fromEntries(lines.filter((l) => l.draft).map((l) => [l.model, l.draft!]));
  return { lines: lines.map((l) => ({ ...l, draft: undefined })), ...(Object.keys(draft).length ? { draft } : {}) };
}
/** lines with the sign of the list they were counted from, by model */
export const withDraft = (lines: FreeLine[], signs: Record<string, string> = {}): FreeLine[] => lines.map((l) => (signs[l.model] ? { ...l, draft: signs[l.model] } : l));
/** the lines of these models that were counted from another list: a trial takes a model from one list, so they give way to what is added */
export const otherList = (lines: FreeLine[], more: FreeLine[]) => { const from = new Map(more.map((l) => [l.model, l.draft])); return lines.filter((l) => from.has(l.model) && from.get(l.model) !== l.draft); };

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
  const rivals = all.filter((x) => x.same === j.same).filter(whole);
  if (k === "sheets" && new Set(rivals.map((x) => x.settings ?? "")).size > 1) return false;      // sheets of other sizes: their number says little
  const of = rivals.map((x) => x.totals[k]).filter((v): v is number => v != null);
  return new Set(of).size > 1 && j.totals[k] === (k === "use_pct" ? Math.max(...of) : Math.min(...of));
}

// ---------------------------------------------------------------- more settings: which thicknesses and assemblies

/** a thickness and material: "3|MS HR", and how it reads */
export const stockKey = (l: Pick<FreeLine, "thk" | "mat">) => `${l.thk}|${l.mat}`;
export const stockName = (key: string) => { const [t, m] = key.split("|"); return `${t} mm ${m}`; };
const byStock = (a: string, b: string) => parseFloat(a) - parseFloat(b) || a.localeCompare(b);
export const stocksOf = (lines: Pick<FreeLine, "thk" | "mat">[]) => [...new Set(lines.map(stockKey))].sort(byStock);
export const assembliesOf = (parts: Pick<FreePart, "assy">[]) => [...new Set(parts.map((p) => p.assy))].sort();

/** the parts of a model that whole units are added of: the thicknesses and assemblies switched off are left out */
export const pickedParts = (parts: FreePart[], offStocks: readonly string[], offAssy: readonly string[]) =>
  parts.filter((p) => !offStocks.includes(stockKey(p)) && !offAssy.includes(p.assy));

// ---------------------------------------------------------------- the sheet to nest on, one choice for a thickness and material

/** the sheets the operator has cut; another one is typed */
export const SHEETS = ["1220x2440", "1500x3000", "1220x2600"];
/** a typed sheet as the server takes it, the short side first ("3000 × 1500" is 1500x3000), else null (core/free_nest._sheet) */
export function sheetValue(v: string): string | null {
  const m = /^(\d{3,4})[x×*](\d{3,4})$/i.exec(v.replace(/\s/g, ""));
  if (!m) return null;
  const [a, b] = [Number(m[1]), Number(m[2])].sort((x, y) => x - y);
  return a >= 300 && b <= 6500 ? `${a}x${b}` : null;
}
export interface SheetGroup { key: string; plan: string[]; sheet: string | null }
/** the thicknesses and materials in the list: the plan's sheets of each, and the sheet chosen for all of it */
export const sheetGroups = (lines: FreeLine[]): SheetGroup[] => stocksOf(lines).map((key) => {
  const of = lines.filter((l) => stockKey(l) === key), chosen = new Set(of.map((l) => l.sheet ?? null));
  return { key, plan: [...new Set(of.map((l) => l.size))], sheet: chosen.size === 1 ? [...chosen][0] : null };
});
/** the lines of a thickness and material on another sheet; null = the plan's own again */
export const onSheet = (lines: FreeLine[], key: string, sheet: string | null): FreeLine[] =>
  lines.map((l) => (stockKey(l) === key ? { ...l, sheet: sheet ?? undefined } : l));

// ---------------------------------------------------------------- trials side by side

export const COMPARED: { id: Figure; name: string; better: "less" | "more"; digits: number }[] = [
  { id: "sheets", name: "Sheets", better: "less", digits: 0 },
  { id: "layouts", name: "Programs", better: "less", digits: 0 },
  { id: "use_pct", name: "Plate used %", better: "more", digits: 1 },
  { id: "cut_m", name: "Cut (m)", better: "less", digits: 1 },
  { id: "pierces", name: "Pierces", better: "less", digits: 0 },
];
/** the operator's programs of several trials, those of a model that more than one trial names once: two alike inside one answer are two programs */
export function programsOf(answers: OperatorProgram[][]): OperatorProgram[] {
  const all = new Map<string, OperatorProgram>();
  for (const programs of answers) {
    const nth = new Map<string, number>();
    for (const p of programs) { const k = JSON.stringify(p), n = (nth.get(k) ?? 0) + 1; nth.set(k, n); all.set(`${k}${n}`, p); }
  }
  return [...all.values()];
}
/** the plate a trial takes in square metres, and the sheet sizes of its thicknesses in one word */
export const plateOf = (r: { blocks: { block?: string; material: string; thk: number; size: string; sheets: number }[] }) => ({
  area: r.blocks.reduce((a, b) => { const [w, l] = b.size.split("x").map(Number); return a + (b.sheets * w * l) / 1e6; }, 0),
  sizes: [...new Set(r.blocks.map((b) => `${b.thk}|${b.material}|${b.size}`))].sort().join(),
});
/** which of these values are the best; none where they are all the same, one that is not known is never best */
export function bestOf(values: (number | null | undefined)[], better: "less" | "more"): boolean[] {
  const known = values.filter((v): v is number => v != null);
  const best = better === "more" ? Math.max(...known) : Math.min(...known);
  return values.map((v) => new Set(known).size > 1 && v === best);
}
