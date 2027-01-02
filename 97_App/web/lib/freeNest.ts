// #378 Nest (ADR 0039): the list of parts to nest, as the page keeps it. The server takes the same lines and adds
// a part given twice the same way (core/free_nest.lines_value); the engine reads every figure.
import type { CountedSheet, FreeFirst, FreeJob, FreeLine, FreeMix, FreeOrder, FreePart, FreePartRef, FreeTotals, FreeWish, OperatorProgram, OrderLine } from "./api.ts";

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
export function startBody(lines: FreeLine[], asked?: Asked, edges: Edges = EDGES) {
  const draft = Object.fromEntries(lines.filter((l) => l.draft).map((l) => [l.model, l.draft!]));
  return { lines: lines.map((l) => ({ ...l, draft: undefined })), ...(Object.keys(draft).length ? { draft } : {}), ...(asked ? askedBody(asked, edges) : {}) };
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

// ---------------------------------------------------------------- the sheets that are there (D261)

/** the counted sheets of each thickness and material in the list; none = nobody counted one */
export const countedOf = (lines: FreeLine[], counted: CountedSheet[]) => stocksOf(lines).map((key) => ({ key, sheets: counted.filter((x) => stockKey(x) === key) }));
export const countedText = (x: CountedSheet) => `${x.sheet}: ${x.free} there${x.kept ? ` (${x.have} counted, ${x.kept} kept for accepted plans)` : ""}`;
export const sheetsWord = (n: number) => `${n} sheet${n === 1 ? "" : "s"}`;
/** whose pieces were left out: "2: 12006E19M15 (14 pcs)" */
export function leftOrders(x: { parts: { model: string; mo: string; order: number | null; qty: number }[] }): string[] {
  const n = new Map<string, number>();
  for (const p of x.parts) { const k = [p.order === null ? "" : `${p.order + 1}:`, p.model, p.mo].filter(Boolean).join(" "); n.set(k, (n.get(k) ?? 0) + p.qty); }
  return [...n].map(([k, q]) => `${k} (${q} pcs)`);
}

// ---------------------------------------------------------------- orders, what matters first, wishes (D256)

/** what is asked beside the loose lines; `sheets` = the sheet chosen for a thickness and material of the orders */
export interface Asked { orders: FreeOrder[]; mix: FreeMix; first: FreeFirst[]; wishes: FreeWish[]; sheets: Record<string, string>; /** the two other ways of mixing too, as trials of their own */ ways?: boolean; /** false: as if every sheet were there; otherwise the nest stops at the counted ones (D261) */ stock?: boolean; /** what is kept free at the sheet's edge, where it is not the usual: one trial with it, or beside one with the usual edge */ edge?: "least" | "both" }
/** the library's usual sheet edge and its least one, mm */
export interface Edges { usual: number; least: number }
export const EDGES: Edges = { usual: 3, least: 0.5 };
export const edgeName = (mm: number) => `${mm} mm at the edge`;
export const FIRSTS: FreeFirst[] = ["sheets", "programs", "clean", "due"];
export const FIRST_NAME: Record<FreeFirst, string> = { sheets: "Fewest sheets", programs: "Fewest programs", clean: "A clean piece left", due: "The earliest order" };
export const MIXES: { value: FreeMix; label: string }[] = [{ value: "saves", label: "When it saves a sheet" }, { value: "always", label: "Always" }, { value: "never", label: "Never" }];
export const NOTHING_ASKED: Asked = { orders: [], mix: "saves", first: FIRSTS, wishes: [], sheets: {} };

/** [mat, thk] of a stock key */
export const stockOf = (key: string) => { const [t, mat] = key.split("|"); return { mat, thk: Number(t) }; };
/** what of a nest's settings is not as usual, for the head of the folded settings: nothing that is asked stays out of sight */
export function settingsText(lines: FreeLine[], a: Asked, edges: Edges): string {
  const other = sheetGroups(lines).filter((g) => g.sheet && !(g.plan.length === 1 && g.plan[0] === g.sheet));
  return [
    ...other.map((g) => `${stockName(g.key)} on ${g.sheet}`),
    a.stock === false && "more sheets than are there",
    a.mix !== "saves" && `orders on one sheet ${a.mix}`,
    a.ways && "all ways of mixing",
    a.first.join() !== FIRSTS.join() && `first: ${FIRST_NAME[a.first[0]].toLowerCase()}`,
    a.edge && (a.edge === "both" ? `${edges.usual} and ${edges.least} mm at the edge` : edgeName(edges.least)),
    a.wishes.length > 0 && `${a.wishes.length} wish${a.wishes.length === 1 ? "" : "es"}`,
  ].filter(Boolean).join(", ") || "as usual";
}
function askedBody(a: Asked, edges: Edges) {
  const mixes = a.ways ? [a.mix, ...MIXES.map((m) => m.value).filter((m) => m !== a.mix)] : [null], sides = a.edge === "both" ? [edges.usual, edges.least] : [null];
  const variants = mixes.flatMap((mix) => sides.map((edge) => ({ ...(mix ? { mix } : {}), ...(edge !== null ? { edge } : {}), name: [mix && MIX_NAME[mix], edge !== null && edgeName(edge)].filter(Boolean).join(", ") })));
  const usual = a.first.join() === FIRSTS.join();
  return { orders: a.orders, mix: a.mix, ...(usual ? {} : { first: a.first }), wishes: a.wishes, ...(a.stock === false ? { stock: false } : {}), sheets: Object.entries(a.sheets).map(([key, sheet]) => ({ ...stockOf(key), sheet })),
    ...(a.edge === "least" ? { edge: edges.least } : {}), ...(variants.length > 1 ? { variants } : {}) };
}
const MIX_NAME: Record<FreeMix, string> = { saves: "Mixed when it saves a sheet", always: "Always mixed", never: "Never mixed" };

/** an order is known by its MO; one without, by its SO */
export const orderKey = (o: Pick<FreeOrder, "model" | "mo" | "so">) => `${o.model}|${o.mo || (o.so ? `SO ${o.so}` : "")}`;
/** the units of an order as they are read: "5", or "TN 5, CF 3" where the assemblies differ */
export const unitsOf = (o: Pick<FreeOrder, "units">) => (typeof o.units === "number" ? String(o.units) : Object.entries(o.units).filter(([, n]) => n).map(([a, n]) => `${a} ${n}`).join(", "));
const GROUPS = ["CB", "CF", "TC", "TN"];
/** units typed for an order: 5, or some assemblies alone, "TN 3, CB 2"; null = not taken */
export function unitsTyped(v: string): FreeOrder["units"] | null {
  const whole = countValue(v, MAX_UNITS); if (whole !== null) return whole;
  const each = v.split(/[,;]/).map((x) => /^\s*([a-z]{2})\s*[:=]?\s*(\d+)\s*$/i.exec(x)), got = each.map((m) => [m?.[1].toUpperCase() ?? "", countValue(m?.[2] ?? "", MAX_UNITS)] as const);
  return got.every(([a, n]) => GROUPS.includes(a) && n !== null) && new Set(got.map(([a]) => a)).size === got.length ? Object.fromEntries(got) as Record<string, number> : null;
}
/** whole units of a model as an order: a second time the same model and MO adds its units */
export function addOrder(orders: FreeOrder[], o: FreeOrder): FreeOrder[] {
  const i = orders.findIndex((x) => orderKey(x) === orderKey(o)), was = orders[i];
  if (i < 0) return [...orders, o];
  const each = (u: FreeOrder["units"], a: string) => (typeof u === "number" ? u : (u as Record<string, number>)[a] ?? 0);
  const units = typeof was.units === "number" && typeof o.units === "number" ? was.units + o.units : Object.fromEntries(GROUPS.map((a) => [a, each(was.units, a) + each(o.units, a)]).filter(([, n]) => n));
  return orders.map((x, k) => (k === i ? { ...x, units } : x));
}
/** an order line of the week's file as an order; null = nothing of it is open */
export function weekOrder(l: OrderLine, role: FreeOrder["role"]): FreeOrder | null {
  const open = Object.entries(l.units).filter(([, n]) => n > 0), n = open.length === 4 && new Set(open.map(([, x]) => x)).size === 1 ? open[0][1] : null;
  return open.length ? { model: l.model, so: l.so, mo: l.mo, due: l.oven_days[0] ?? "", units: n ?? Object.fromEntries(open), role } : null;
}
/** the lines an order stands for, to choose sheets and wishes from; the server counts them itself */
export function orderLines(orders: FreeOrder[], parts: Record<string, FreePart[]>, sheets: Record<string, string>): FreeLine[] {
  return orders.flatMap((o) => (parts[o.model] ?? []).flatMap((p) => {
    const n = typeof o.units === "number" ? o.units : (o.units as Record<string, number>)[p.assy] ?? 0, sheet = sheets[stockKey(p)];
    return n ? [{ ...partLine(p, p.per_unit * n), units: n, ...(sheet ? { sheet } : {}) }] : [];
  }));
}
/** one goal put first; the others keep their order */
export const putFirst = (all: FreeFirst[], f: FreeFirst): FreeFirst[] => [f, ...all.filter((x) => x !== f)];

const partName = (p: FreePartRef) => `${p.model} ${p.part}`;
export function wishText(w: FreeWish): string {
  if ("parts" in w) return `${w.parts.map(partName).join(", ")}: ${w.want === "alone" ? "alone on its sheets" : "together"}`;
  const stock = stockName(stockKey(w));
  return w.want === "per_sheet" ? `${w.model}, ${stock}: ${w.n} unit${w.n === 1 ? "" : "s"} on a sheet` : `${stock}: ${w.n} mm of the last sheet left whole`;
}
/** the wishes that still name something of what is to be nested */
export const wishesLeft = (wishes: FreeWish[], lines: FreeLine[]): FreeWish[] => wishes.flatMap((w): FreeWish[] => {
  if (w.want === "per_sheet") return lines.some((l) => l.model === w.model && stockKey(l) === stockKey(w)) ? [w] : [];
  if (w.want === "clean_end") return lines.some((l) => stockKey(l) === stockKey(w)) ? [w] : [];
  const has = (p: FreePartRef) => lines.some((l) => l.model === p.model && l.assy === p.assy && l.part === p.part && stockKey(l) === stockKey(p));
  const parts = w.parts.filter(has);
  return parts.length ? [{ ...w, parts }] : [];
});

/** One sheet for a stock, whoever asked for it: the sheet chosen for an order's thickness holds for the loose parts of it, and the other
 * way round, as the server lays them together. known: the parts of the orders are read; until then a remembered sheet stays. */
export function oneSheet(lines: FreeLine[], ofOrders: FreeLine[], chosen: Record<string, string>, known: boolean): { lines: FreeLine[]; sheets: Record<string, string> } {
  const mine = new Set(ofOrders.map(stockKey)), all: Record<string, string> = {};
  for (const l of lines) if (l.sheet) all[stockKey(l)] ??= l.sheet;
  for (const [k, v] of Object.entries(chosen)) if (!known || mine.has(k)) all[k] = v;      // a sheet chosen for an order that went goes with it
  return { lines: lines.map((l) => (all[stockKey(l)] ? { ...l, sheet: all[stockKey(l)] } : l)), sheets: known ? Object.fromEntries(Object.entries(all).filter(([k]) => mine.has(k))) : chosen };
}

/** The trial shown when none is opened: the last one, and of the ways tried in one press the one with the fewest sheets, then programs. */
export function bestOfLast(jobs: FreeJob[]): string | null {
  const last = jobs.find((j) => j.state === "done"); if (!last) return null;
  const by = (j: FreeJob) => (j.missing || !j.totals || j.totals.placed < j.totals.pieces ? Infinity : j.totals.sheets * 1000 + j.totals.layouts);
  const near = jobs.filter((j) => j.state === "done" && j.same === last.same && Math.abs(Date.parse(j.created) - Date.parse(last.created)) < 60_000);
  return near.reduce((a, j) => (by(j) <= by(a) ? j : a), last).id;      // newest first: of equal ones the first way asked for
}
