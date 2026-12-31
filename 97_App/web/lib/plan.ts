import { ASSY, type Assy, type Plan, type PlanCapacity } from "@/lib/api";

export const ASSY_NAME: Record<string, string> = { TN: "Tank", CB: "Cable box", TC: "Top cover", CF: "Core frame" };

/** Units per assembly as one text ("TN 5 · TC 5"), the assemblies with none left out. */
export const unitsText = (u: Partial<Record<Assy, number>> | undefined) => ASSY.filter((a) => u?.[a]).map((a) => `${a} ${u![a]}`).join(" · ");
/** The units of every assembly together. */
export const unitsTotal = (u: Partial<Record<Assy, number>> | null | undefined) => ASSY.reduce((s, a) => s + (u?.[a] ?? 0), 0);

/** The units of each assembly that did not fit in the week. */
export const overflowUnits = (c: Pick<PlanCapacity, "overflow">) => Object.fromEntries(ASSY.map((a) => [a, c.overflow.filter((r) => r.assy === a).reduce((n, r) => n + Number(r.units || 0), 0)])) as Record<Assy, number>;

/** The day's Bodor total as the day sheet states it (its Total row). */
export const dayIssue = (p: Plan, d: string) => {
  const t = (p.issue[d] ?? []).find((x) => x.machine === "Total");
  return { issue: t?.issue ?? 0, net: t?.net ?? 0 };
};

export interface DayStat { day: string; sets: number; issue: number; net: number; models: number; TN: number; CB: number; TC: number; CF: number }

export function dayStats(p: Plan, model = ""): DayStat[] {
  return p.days.map((d) => {
    const fin = p.finished.filter((r) => r.day === d && (!model || r.model === model));
    const s: DayStat = { day: d, sets: 0, models: new Set(fin.filter((r) => r.sets > 0).map(r=>r.model)).size, TN: 0, CB: 0, TC: 0, CF: 0, ...dayIssue(p, d) };
    for (const r of fin) { s.sets += r.sets; for (const a of ASSY) s[a] += r[a]; }
    return s;
  });
}

export function planKpis(p: Plan) {
  const days = dayStats(p);
  const sets = days.reduce((a, d) => a + d.sets, 0);
  const issue = days.reduce((a, d) => a + (d.issue ?? 0), 0);
  const net = days.reduce((a, d) => a + (d.net ?? 0), 0);
  return { days: p.days.length, sets, issue, net, use: issue ? (100 * net) / issue : null, models: new Set(p.models).size, lines: p.bodor.length };
}

/** "03-Dec Thu" -> "Thu" / "03-Dec" */
export const splitDay = (d: string) => {
  const m = /^(\d\d-[A-Z][a-z]{2}) ([A-Z][a-z]{2})$/.exec(d) ?? /^([A-Z][a-z]{2}) (\d\d-[A-Z][a-z]{2})$/.exec(d);
  if (!m) return { date: d, wd: "" };
  return /^\d/.test(m[1]) ? { date: m[1], wd: m[2] } : { date: m[2], wd: m[1] };
};

/** The machines and assemblies that are over their capacity, the one that is worst first (work and no capacity at all, then the most days). */
export const machinesOver = (c: Pick<PlanCapacity, "resources"> | null) => [...(c?.resources ?? [])].filter((r) => r.over_days > 0)
  .sort((a, b) => Number(!!b.no_capacity) - Number(!!a.no_capacity) || b.over_days - a.over_days || (b.peak_util ?? 0) - (a.peak_util ?? 0));

/** So few days need no drawing of their own: the figures say it, and the two tables of Overview fit side by side. */
export const FEW = 2;
