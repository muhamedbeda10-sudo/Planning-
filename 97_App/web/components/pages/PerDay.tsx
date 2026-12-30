"use client";

import { Chart } from "hadi-ui";
import { splitDay, type DayStat } from "@/lib/plan";
import { num } from "@/lib/format";

const most = (stats: DayStat[], k: "sets" | "issue") => stats.reduce<DayStat | null>((a, s) => (s[k] > (a?.[k] ?? 0) ? s : a), null);
const short = (s: DayStat) => splitDay(s.day).date;
const round = (v: number) => Math.round(v * 100) / 100;

/** The laser sheets to issue on each day, and beside them the net sheets the parts take up: one unit, one axis. */
export function SheetsPerDay({ stats, height, onDay }: { stats: DayStat[]; height: number; onDay?: (day: string) => void }) {
  const all = stats.reduce((a, s) => a + s.issue, 0), top = most(stats, "issue");
  return <Chart height={height} unit="sheets" labels={stats.map(short)} onOpen={onDay && ((_, __, at) => onDay(stats[at].day))}
    title={`${num(all)} sheets to issue${top && stats.length > 1 ? `, most on ${top.day} (${num(top.issue)})` : ""}`}
    series={[{ name: "Sheets to issue", values: stats.map((s) => s.issue) }, { name: "Net sheets", values: stats.map((s) => round(s.net)), as: "line" }]} />;
}

/** The complete sets of each day. */
export function SetsPerDay({ stats, height, onDay, model }: { stats: DayStat[]; height: number; onDay?: (day: string) => void; model?: string }) {
  const all = stats.reduce((a, s) => a + s.sets, 0), top = most(stats, "sets");
  return <Chart figures height={height} unit="sets" labels={stats.map(short)} onOpen={onDay && ((_, __, at) => onDay(stats[at].day))}
    title={`${num(all)} complete sets${model ? ` of ${model}` : ""}${top && stats.length > 1 ? `, most on ${top.day} (${num(top.sets)})` : ""}`}
    series={[{ name: "Complete sets", values: stats.map((s) => s.sets) }]} />;
}
