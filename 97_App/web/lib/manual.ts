// D190 manual plan method (Beda 04-12): the layout Beda edits and the checks the page makes at once, before the engine's
// own check (core/manual_plan.check). Pure functions, tested in manual.test.ts. A layout = per ISO date the order lines
// of that day with their units of each assembly; the list order is the order inside the day.

export const ASSYS = ["CF", "TC", "TN", "CB"] as const;
export type MAssy = (typeof ASSYS)[number];
export type Units = Record<MAssy, number>;
export interface LayoutRow extends Units { model: string; so: string; mo: string }
export type Layout = Record<string, LayoutRow[]>;
export interface ManualDay { date: string; label: string; limit: Units; in_week: boolean }
export interface ManualLine { model: string; so: string; mo: string; backlog: boolean; units: Units; due_first: string | null; due_last: string | null }

export const lineKey = (r: { model: string; so: string; mo: string }) => `${r.model}|${r.so}|${r.mo}`;
export const zero = (): Units => ({ CF: 0, TC: 0, TN: 0, CB: 0 });
export const rowUnits = (r: Units): number => ASSYS.reduce((n, a) => n + (r[a] || 0), 0);
const empty = (r: Units) => rowUnits(r) === 0;

function clean(layout: Layout): Layout {
  const out: Layout = {};
  for (const d of Object.keys(layout).sort()) {
    const rows = layout[d].filter((r) => !empty(r));
    if (rows.length) out[d] = rows;
  }
  return out;
}

/** move `units` (per assembly, at most what the row holds) of row `index` of day `from` to day `to`: merged into that
 *  line's row there, else a new row at `at` (default: the end). TN and TC move as many as each other when the row has
 *  both, so a move never splits a tank from its top cover. */
export function moveUnits(layout: Layout, from: string, index: number, to: string, units: Partial<Units>, at?: number): Layout {
  const src = layout[from]?.[index];
  if (!src) return layout;
  const take = zero();
  for (const a of ASSYS) take[a] = Math.max(0, Math.min(src[a] || 0, Number.isFinite(units[a]) ? Math.floor(units[a] ?? 0) : 0));
  if (src.TN && src.TC) { const p = Math.max(take.TN, take.TC); take.TN = Math.min(p, src.TN); take.TC = Math.min(p, src.TC); }
  if (empty(take) || from === to) return layout;
  const next: Layout = { ...layout, [from]: layout[from].map((r, i) => (i === index ? { ...r, ...sub(r, take) } : r)) };
  return place(next, src, to, take, at);
}

const sub = (a: Units, b: Units): Units => ({ CF: a.CF - b.CF, TC: a.TC - b.TC, TN: a.TN - b.TN, CB: a.CB - b.CB });
const add = (a: Units, b: Units): Units => ({ CF: a.CF + b.CF, TC: a.TC + b.TC, TN: a.TN + b.TN, CB: a.CB + b.CB });

/** a row of a day moved to another place inside the same day */
/** The same units in the same order on the same days (a day without rows says nothing). */
export function sameLayout(a: Layout, b: Layout): boolean {
  const text = (l: Layout) => Object.keys(l).filter((d) => l[d].length).sort()
    .map((d) => `${d}:${l[d].map((r) => `${lineKey(r)}|${ASSYS.map((x) => r[x] || 0).join("|")}`).join(";")}`).join("\n");
  return text(a) === text(b);
}

export function reorder(layout: Layout, date: string, from: number, to: number): Layout {
  const rows = [...(layout[date] ?? [])];
  if (from < 0 || from >= rows.length || to < 0 || to >= rows.length || from === to) return layout;
  const [r] = rows.splice(from, 1);
  rows.splice(to, 0, r);
  return { ...layout, [date]: rows };
}

export interface LocalCheck {
  /** units of each assembly per day */
  load: Record<string, Units>;
  /** days and assemblies over their limit (or on a day that is not a day of the plan) */
  over: { date: string; assy: MAssy; units: number; limit: number }[];
  /** line keys with placed TN and TC on different days */
  tnTc: Set<string>;
  /** per line: placed - open per assembly (0 = every unit placed once) */
  diff: Record<string, Units>;
  /** units not placed / placed too often, over all lines */
  missing: number;
  extra: number;
}

/** the checks the page makes at once; the engine's check stays the one that decides */
export function localCheck(layout: Layout, days: ManualDay[], lines: ManualLine[]): LocalCheck {
  const lim = new Map(days.map((d) => [d.date, d.limit]));
  const load: Record<string, Units> = {}; const over: LocalCheck["over"] = [];
  const placed = new Map<string, Units>(); const perDay = new Map<string, Map<string, Units>>();
  for (const [date, rows] of Object.entries(layout)) {
    const u = (load[date] = zero());
    for (const r of rows) {
      const k = lineKey(r);
      const p = placed.get(k) ?? zero(); const pd = perDay.get(k) ?? new Map<string, Units>(); const dd = pd.get(date) ?? zero();
      for (const a of ASSYS) { u[a] += r[a] || 0; p[a] += r[a] || 0; dd[a] += r[a] || 0; }
      placed.set(k, p); pd.set(date, dd); perDay.set(k, pd);
    }
    const L = lim.get(date);
    for (const a of ASSYS) if (u[a] > (L ? L[a] : 0)) over.push({ date, assy: a, units: u[a], limit: L ? L[a] : 0 });
  }
  const diff: Record<string, Units> = {}; let missing = 0, extra = 0; const tnTc = new Set<string>();
  const open = new Map<string, Units>();
  for (const l of lines) open.set(lineKey(l), add(open.get(lineKey(l)) ?? zero(), l.units));
  for (const k of new Set([...open.keys(), ...placed.keys()])) {
    const o = open.get(k) ?? zero(), p = placed.get(k) ?? zero(), d = zero();
    for (const a of ASSYS) { d[a] = p[a] - o[a]; if (d[a] < 0) missing -= d[a]; else extra += d[a]; }
    diff[k] = d;
    const need = Math.min(p.TN, p.TC);      // of the placed units: units not placed are "missing", not a split
    let same = 0;
    for (const u of perDay.get(k)?.values() ?? []) same += Math.min(u.TN, u.TC);
    if (same < need) tnTc.add(k);
  }
  return { load, over, tnTc, diff, missing, extra };
}

/** the lines with units not placed yet: what is left of each (open - placed, never below 0) */
export function unplaced(lines: ManualLine[], check: LocalCheck): (ManualLine & { left: Units })[] {
  const grouped = new Map<string, ManualLine>();
  for (const l of lines) {
    const prev = grouped.get(lineKey(l));
    grouped.set(lineKey(l), prev ? { ...prev, units: add(prev.units,l.units) } : l);
  }
  return [...grouped.values()].flatMap((l) => {
    const d = check.diff[lineKey(l)] ?? zero();
    const left = zero();
    for (const a of ASSYS) left[a] = Math.max(0, -d[a]);
    return empty(left) ? [] : [{ ...l, left }];
  });
}

/** a line's units put on a day: merged into the line's row there, else a new row at `at` (default: the end) */
export function place(layout: Layout, line: { model: string; so: string; mo: string }, to: string, units: Units, at?: number): Layout {
  const dst = [...(layout[to] ?? [])];
  const k = dst.findIndex((r) => lineKey(r) === lineKey(line));
  if (k >= 0) dst[k] = { ...dst[k], ...add(dst[k], units) };
  else dst.splice(at ?? dst.length, 0, { model: line.model, so: line.so, mo: line.mo, ...units });
  return clean({ ...layout, [to]: dst });
}

/** units taken back off a day into "not placed" */
export function unplace(layout: Layout, date: string, index: number): Layout {
  return clean({ ...layout, [date]: (layout[date] ?? []).filter((_, i) => i !== index) });
}
