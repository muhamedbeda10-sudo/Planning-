import type { Assy, LaserDown, LineRef, UrgentOrder } from "./api";
import { isFriday, isoDay, shortMo } from "./format.ts";

// A plan with something new in it (core/plan_change.py, D253): a laser is down, or an order is urgent.

type Units = Partial<Record<Assy, number>>;
export interface ChangeOrder extends LineRef { units: Units; /** null: past the plan's week */ last_day: string | null }
export interface ChangeView {
  plan: string; name: string; accepted: boolean; /** The first day that can still change. */ first_day: string; /** Why it cannot be changed. */ reason: string | null;
  lasers: string[]; /** Sheets of days gone by that nobody recorded as cut. */ not_told: Record<string, number>; orders: ChangeOrder[];
}
export interface First extends LineRef { due: string }
export interface Asked { laser_down: LaserDown[]; urgent: UrgentOrder[]; first: First[] }
export interface MovedOrder extends LineRef {
  units: number; /** "" = past the plan's week, null = it was not in the plan */ before: string | null; after: string;
  /** Working days it ends later; less than 0: sooner. null: not known */ days: number | null; late: number; due: string | null; urgent: boolean; new: boolean;
}
export type WayId = "keep" | "again";
export interface HandOn { day: string; machine: string; material: string; thk: number; size: string }
export interface Way { /** Nests a hand changed on days that can change; same: that day's orders and lasers stay. */ hand: (HandOn & { same: boolean })[]; ok: boolean; errors: string[]; last_day: string; orders: MovedOrder[]; later: number; sooner: number; late_orders: number }
export interface LaserDay { date: string; day: string; laser: string; name: string; sheets: number; pieces: number; minutes: number | null; down: boolean }
type LaserWays = Partial<Record<WayId | "now", { days: LaserDay[]; not_cut: unknown[] }>>;
export interface ChangeResult {
  first_day: string; orders: number; urgent: (LineRef & { day: string })[]; laser_down: { windows: { machine: string; start: string; end: string }[]; closed: Record<string, number[]> } | null;
  ways: Record<WayId, Way>; lasers: LaserWays | { error: string }; laser_hours: Record<string, number | null>; best: WayId | null; week_end: string | null; /** Every day is built, also those past the week. */ all_days: boolean; /** Something was cut since. */ stale: boolean;
}
export interface ChangeStatus { id: string; running: boolean; error: string | null; plan: string; path: string; accepted: boolean; asked: Asked; result: ChangeResult | null }

export const WAY: Record<WayId, { name: string; says: string }> = {
  keep: { name: "Move only what must move", says: "Every order stays on its day unless its plate or its room is gone." },
  again: { name: "Plan the rest again", says: "All that is not cut is laid out anew by the plan's own rules." },
};
export const LASER: Record<string, string> = { BOD1: "Bodor 1", BOD2: "Bodor 2" };

/** A nest changed by hand, by its place. */
export const handText = (h: HandOn) => `${/^\d{4}-/.test(h.day) ? isoDay(h.day) : h.day}, ${h.machine}, ${h.material} ${h.thk} mm ${h.size}`;
export const lineKey = (r: LineRef) => `${r.model}|${r.so}|${r.mo}`;
export const nothing = (): Asked => ({ laser_down: [], urgent: [], first: [] });
export const askedSize = (a: Asked) => a.laser_down.length + a.urgent.length + a.first.length;

/** What changed, in one line. */
export const askedText = (a: Asked) => [
  ...a.laser_down.map((l) => `${LASER[l.machine] ?? l.machine} is down ${isoDay(l.from)}${l.to !== l.from ? ` to ${isoDay(l.to)}` : ""}`),
  ...a.first.map((f) => `${f.model} ${shortMo(f.mo) || f.so} is urgent, by ${isoDay(f.due)}`),
  ...a.urgent.map((u) => `new urgent ${u.model} by ${isoDay(u.due)}`),
].join("; ");
/** What is wrong with what was typed (empty when it can be worked out). */
export function changeProblems(a: Asked, first: string): string[] {
  const p: string[] = [], day = (d: string, what: string) => { if (!d) p.push(`${what}: pick the day`); else if (isFriday(d)) p.push(`${what}: Friday is a day off`); else if (d < first) p.push(`${what}: that day is over`); };
  a.laser_down.forEach((l, i) => { const w = a.laser_down.length > 1 ? `Laser down ${i + 1}` : "Laser down"; day(l.from, w); if (l.to < l.from) p.push(`${w}: the last day is before the first`); else if (l.to !== l.from) day(l.to, w); });
  a.urgent.forEach((u, i) => {
    const w = `New order ${i + 1}`, n = [u.TN, u.CB, u.TC, u.CF].map((x) => x ?? 0);
    if (!u.model) p.push(`${w}: enter the model`);
    if (n.some((x) => !Number.isInteger(x) || x < 0)) p.push(`${w}: whole units, 0 or more`); else if (!n.some((x) => x > 0)) p.push(`${w}: how many units`);
    day(u.due, w);
  });
  a.first.forEach((f, i) => { const w = `Order of the plan ${i + 1}`; if (!f.model) p.push(`${w}: pick the order`); else if (a.first.findIndex((x) => lineKey(x) === lineKey(f)) < i) p.push(`${w}: it is picked twice`); day(f.due, w); });
  return p;
}

export interface LaserRow { date: string; day: string; laser: string; now: number | null; keep: number | null; again: number | null; down: boolean; over: WayId[] }
/** Hours of each laser a day: as the plan stands and in each way. `over`: more than the laser's hours, and more than it is now. */
export function laserRows(r: ChangeResult): LaserRow[] {
  if ("error" in r.lasers) return [];
  const rows = new Map<string, LaserRow>(), ways = r.lasers as LaserWays;
  for (const w of ["now", "keep", "again"] as const) for (const d of ways[w]?.days ?? []) {
    const k = `${d.date}|${d.laser}`, x = rows.get(k) ?? { date: d.date, day: d.day, laser: d.laser, now: null, keep: null, again: null, down: false, over: [] };
    x[w] = d.minutes === null ? null : d.minutes / 60; if (w !== "now") x.down ||= d.down; rows.set(k, x);
  }
  for (const x of rows.values()) x.over = (["keep", "again"] as const).filter((w) => { const h = r.laser_hours[x.laser], v = x[w]; return !!h && v !== null && v > h && v > (x.now ?? 0) + 0.5; });
  return [...rows.values()].sort((a, b) => a.date.localeCompare(b.date) || a.laser.localeCompare(b.laser));
}
/** Only the days that a way changes by half an hour or more. */
export const changedLaserRows = (rows: LaserRow[], w: WayId) => rows.filter((x) => x.down || Math.abs((x[w] ?? 0) - (x.now ?? 0)) >= 0.5);
