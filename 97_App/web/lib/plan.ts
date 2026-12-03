import { ASSY, type Plan } from "@/lib/api";

export const ASSY_NAME: Record<string, string> = { TN: "Tank", CB: "Cable box", TC: "Top cover", CF: "Core frame" };

/** The day's Bodor total as the day sheet states it (its Total row). */
export const dayIssue = (p: Plan, d: string) => {
  const t = (p.issue[d] ?? []).find((x) => x.machine === "Total");
  return { issue: t?.issue ?? 0, net: t?.net ?? 0 };
};

export interface DayStat { day: string; sets: number; issue: number; net: number; models: number; TN: number; CB: number; TC: number; CF: number }

export function dayStats(p: Plan, model = ""): DayStat[] {
  return p.days.map((d) => {
    const fin = p.finished.filter((r) => r.day === d && (!model || r.model === model));
    const s: DayStat = { day: d, sets: 0, models: fin.filter((r) => r.sets > 0).length, TN: 0, CB: 0, TC: 0, CF: 0, ...dayIssue(p, d) };
    for (const r of fin) { s.sets += r.sets; for (const a of ASSY) s[a] += r[a]; }
    return s;
  });
}

export function planKpis(p: Plan) {
  const days = dayStats(p);
  const sets = days.reduce((a, d) => a + d.sets, 0);
  const issue = days.reduce((a, d) => a + (d.issue ?? 0), 0);
  const net = days.reduce((a, d) => a + (d.net ?? 0), 0);
  return { days: p.days.length, sets, issue, net, use: issue ? (100 * net) / issue : null, models: p.models.length, lines: p.bodor.length };
}

/** "03-Dec Thu" -> "Thu" / "03-Dec" */
export const splitDay = (d: string) => {
  const m = /^(\d\d-[A-Z][a-z]{2}) ([A-Z][a-z]{2})$/.exec(d) ?? /^([A-Z][a-z]{2}) (\d\d-[A-Z][a-z]{2})$/.exec(d);
  if (!m) return { date: d, wd: "" };
  return /^\d/.test(m[1]) ? { date: m[1], wd: m[2] } : { date: m[2], wd: m[1] };
};

export const planHref = (path: string, extra = "") => `/plans/view/?path=${encodeURIComponent(path)}${extra}`;
