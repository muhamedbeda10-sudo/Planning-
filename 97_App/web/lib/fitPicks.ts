// ADR 0069 the plan's own inputs on its order lines (plan method Fit the nesting only): the orders cut first, over the
// backlog, in the order picked; and an oven loading day typed for a line, for this plan only. The weekly sheet and the
// Plan Tracker do not change. The engine reads both and judges them (scheduler/fit_nesting.py); New plan only picks the
// lines. Pure functions, tested in fitPicks.test.ts.
import type { BacklogRow, FitSettings, OrderLine } from "./api.ts";
import { lineKey, zero } from "./manual.ts";

/** The demand's order lines and the backlog's (the open units of older plans the build adds), each line once: a line
 *  the demand lists is the demand's. */
export function orderLines(lines: OrderLine[], backlog: BacklogRow[]): OrderLine[] {
  const out = new Map(lines.map((l) => [lineKey(l), l]));
  const own = new Set(out.keys());
  for (const r of backlog) {
    const k = lineKey(r), n = Number(r.open_units) || 0;
    if (own.has(k) || n <= 0) continue;
    const l = out.get(k) ?? { model: r.model, so: r.so, mo: r.mo, units: zero(), oven_days: [], balance: true };
    if (r.assy in l.units) l.units[r.assy as keyof OrderLine["units"]] += n;
    out.set(k, l);
  }
  return [...out.values()];
}

/** The settings without the picks of lines the demand no longer has (another file or week sheet); the same object
 *  when nothing is dropped. */
export function keepPicks(v: FitSettings, lines: OrderLine[]): FitSettings {
  const has = new Set(lines.map(lineKey));
  const first = (v.orders_first ?? []).filter((l) => has.has(lineKey(l))), days = (v.oven_days ?? []).filter((l) => has.has(lineKey(l)));
  return first.length === (v.orders_first ?? []).length && days.length === (v.oven_days ?? []).length ? v : { ...v, orders_first: first, oven_days: days };
}

/** Why the picks cannot be sent yet (null = fine). */
export function fitPicksProblem(v: FitSettings): string | null {
  return (v.oven_days ?? []).some((l) => !l.day) ? "Oven days for this plan: pick the day of every line" : null;
}

/** The settings as the server reads them: nothing sent for an empty list; picks false = the two numbers only (the
 *  methods are compared while another method is picked: its picks are not on the screen). */
export function fitBody(v: FitSettings, picks = true): FitSettings {
  const { orders_first: first = [], oven_days: days = [], ...rest } = v;
  return { ...rest, ...(picks && first.length ? { orders_first: first } : {}), ...(picks && days.length ? { oven_days: days } : {}) };
}
