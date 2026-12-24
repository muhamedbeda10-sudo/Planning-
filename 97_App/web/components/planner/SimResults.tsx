"use client";

import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ComposedChart, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowLeftRight, Clock, Hourglass } from "lucide-react";
import type { SimKpis, SimLate, SimMoved, SimPlan, SimResult } from "@/lib/api";
import { completeSets } from "@/lib/simFigures";
import { num, signed } from "@/lib/format";
import { ChartCard, DeltaChip, Legend, rechartsTip } from "@/components/charts/kit";
import { DataGrid, type Col } from "@/components/DataTable";
import { Alert, Ltr, SectionCard, Segmented } from "@/components/primitives";
import { LaserLoad } from "@/components/planner/LaserLoad";

const BASE = "var(--viz-other)";
const SCEN = "var(--viz-1)";

const KPIS: { key: Exclude<keyof SimKpis, "laser_down" | "sets"> | "complete_sets"; label: string; up: "good" | "bad"; digits?: number; hint?: string }[] = [
  { key: "days", label: "Days", up: "bad" },
  { key: "complete_sets", label: "Complete sets", up: "good", hint: "Units with every assembly cut (TN + TC + CF + CB of one unit)" },
  { key: "issued", label: "Sheets to issue", up: "bad" },
  { key: "waste", label: "Scrap (sheets)", up: "bad" },
  { key: "late_units", label: "Late units", up: "bad" },
  { key: "late_unit_days", label: "Unit × days late", up: "bad" },
  { key: "max_late_days", label: "Max lateness (days)", up: "bad" },
  { key: "avg_set_day", label: "Avg set day", up: "bad", hint: "Average day a set completes (lower = earlier)" },
];

export function SimResults({ result, simId }: { result: SimResult; simId: string }) {
  const { base, scenario } = result;
  const days = Array.from(new Set([...base.per_day.map((d) => d.day), ...scenario.per_day.map((d) => d.day)]))
    .sort((a, b) => (dateOf(result, a) < dateOf(result, b) ? -1 : 1));
  const series = days.map((day) => {
    const b = base.per_day.find((d) => d.day === day), s = scenario.per_day.find((d) => d.day === day);
    return { day, b_issued: b?.issued ?? 0, s_issued: s?.issued ?? 0, b_sets: completeSets(b ? [b] : []), s_sets: completeSets(s ? [s] : []), b_late: b?.late_units ?? 0, s_late: s?.late_units ?? 0, cap: s?.capacity ?? b?.capacity ?? 0 };
  });
  const [lateOf, setLateOf] = useState<"scenario" | "base">("scenario");

  const lateCols: Col<SimLate>[] = [
    { key: "day", label: "Day", render: (r) => <Ltr>{r.day}</Ltr> },
    { key: "model", label: "Bom", className: "code font-semibold" },
    { key: "so", label: "SO", className: "code" },
    { key: "assy", label: "Assy", render: (r) => <span className={`assy-${r.assy} font-bold`}>{r.assy}</span> },
    { key: "set_k", label: "Unit #", num: true },
    { key: "due", label: "Due", className: "tabnum" },
    { key: "late_days", label: "Late (days)", num: true, render: (r) => <b className={`tabnum ${r.late_days >= 5 ? "text-bad-fg" : "text-warn-fg"}`}>{r.late_days}</b> },
  ];
  const movedCols: Col<SimMoved>[] = [
    { key: "day", label: "Day", render: (r) => <Ltr>{r.day}</Ltr> },
    { key: "model", label: "Bom", className: "code font-semibold" },
    { key: "so", label: "SO", className: "code" },
    { key: "assy", label: "Assy", render: (r) => <span className={`assy-${r.assy} font-bold`}>{r.assy}</span> },
    { key: "base", label: "Base", num: true },
    { key: "scenario", label: "What-if", num: true },
    { key: "delta", label: "Δ", num: true, value: (r) => r.scenario - r.base, render: (r) => <DeltaChip value={r.scenario - r.base} digits={0} /> },
  ];

  const ld = scenario.kpis.laser_down;
  const closed = Object.entries(ld?.closed ?? {});

  return (
    <div className="space-y-4">
      {ld && (
        <Alert tone={closed.length ? "warn" : "info"}>
          Laser down: {ld.windows.map((w) => `${w.machine} ${w.start}${w.end !== w.start ? ` to ${w.end}` : ""}`).join(" · ")}.{" "}
          {closed.length
            ? <>No laser left cuts {closed.flatMap(([d, t], i) => [i ? " · " : "", <span key={d} className="whitespace-nowrap"><Ltr>{d}</Ltr>: <span className="tabnum">{t.join(", ")}</span> mm</span>])}; the sets with these plates wait for another day (see Moved).</>
            : "The other laser cuts every plate of those days, so no unit moves."}
        </Alert>
      )}
      <div className="kpi-strip grid-cols-2! md:grid-cols-4!" role="group" aria-label="Base vs. scenario">
        {KPIS.map((k) => {
          const of = (x: SimPlan) => (k.key === "complete_sets" ? completeSets(x.per_day) : x.kpis[k.key]);
          const b = of(base), s = of(scenario);
          return (
            <div key={k.key} className="kpi" title={k.hint}>
              <div className="kpi-label">{k.label}</div>
              <div className="flex items-baseline gap-2 flex-wrap">
                <span className="kpi-value tabnum">{num(s)}</span>
                {s !== null && b !== null && <DeltaChip value={s - b} up={k.up} digits={k.key === "avg_set_day" ? 2 : 1} />}
              </div>
              <div className="kpi-sub">Base <span className="tabnum ltr">{num(b)}</span></div>
            </div>
          );
        })}
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <ChartCard title="Sheets per day" sub="Base vs. scenario (estimate before nesting; the day limit is in units, not sheets)" right={<Legend items={[{ label: "Base", color: BASE }, { label: "What-if", color: SCEN }]} />}>
          <div className="h-[240px]">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={series} margin={{ top: 6, right: 6, bottom: 0, left: 0 }} barGap={2}>
                <CartesianGrid vertical={false} strokeDasharray="3 3" />
                <XAxis dataKey="day" tickLine={false} axisLine={{ stroke: "var(--border-strong)" }} />
                <YAxis tickLine={false} axisLine={false} width={36} />
                <Tooltip content={rechartsTip()} cursor={{ fill: "color-mix(in srgb, var(--brand) 8%, transparent)" }} />
                <Bar dataKey="b_issued" name="Base" fill={BASE} radius={[4, 4, 0, 0]} maxBarSize={36} />
                <Bar dataKey="s_issued" name="What-if" fill={SCEN} radius={[4, 4, 0, 0]} maxBarSize={36} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
        <ChartCard title="Complete sets per day" right={<Legend items={[{ label: "Base", color: BASE }, { label: "What-if", color: SCEN }]} />}>
          <div className="h-[240px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={series} margin={{ top: 6, right: 6, bottom: 0, left: 0 }} barGap={2}>
                <CartesianGrid vertical={false} strokeDasharray="3 3" />
                <XAxis dataKey="day" tickLine={false} axisLine={{ stroke: "var(--border-strong)" }} />
                <YAxis tickLine={false} axisLine={false} width={36} />
                <Tooltip content={rechartsTip()} cursor={{ fill: "color-mix(in srgb, var(--brand) 8%, transparent)" }} />
                <Bar dataKey="b_sets" name="Base" fill={BASE} radius={[4, 4, 0, 0]} maxBarSize={36} />
                <Bar dataKey="s_sets" name="What-if" fill={SCEN} radius={[4, 4, 0, 0]} maxBarSize={36} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
        <ChartCard title="Late units per day" className="xl:col-span-2" right={<Legend items={[{ label: "Base", color: BASE, line: true }, { label: "What-if", color: SCEN, line: true }]} />}>
          <div className="h-[200px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={series} margin={{ top: 6, right: 6, bottom: 0, left: 0 }}>
                <CartesianGrid vertical={false} strokeDasharray="3 3" />
                <XAxis dataKey="day" tickLine={false} axisLine={{ stroke: "var(--border-strong)" }} />
                <YAxis tickLine={false} axisLine={false} width={36} />
                <Tooltip content={rechartsTip()} />
                <Line dataKey="b_late" name="Base" stroke={BASE} strokeWidth={2} dot={{ r: 3 }} />
                <Line dataKey="s_late" name="What-if" stroke={SCEN} strokeWidth={2.5} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </div>

      {result.lasers && <LaserLoad lasers={result.lasers} order={(d) => dateOf(result, d)} simId={simId} />}

      <div className="grid gap-4 2xl:grid-cols-2">
        <SectionCard icon={Hourglass} title="Late units" description={`Base ${base.late.length} · Scenario ${scenario.late.length} (${signed(scenario.late.length - base.late.length, 0)})`}
          end={<Segmented value={lateOf} onChange={setLateOf} label="Which plan" options={[{ value: "scenario", label: "Scenario" }, { value: "base", label: "Base" }]} />}>
          <DataGrid rows={result[lateOf].late} columns={lateCols} rowKey={(r, i) => `${r.model}|${r.so}|${r.assy}|${r.set_k}|${i}`} exportName={`${simId}_late_${lateOf}`} maxHeight="420px" dense
            emptyTitle="No late units" label="Late units" />
        </SectionCard>
        <SectionCard icon={ArrowLeftRight} title="Moved" description="Units cut on a different day in the scenario">
          <DataGrid rows={result.moved} columns={movedCols} rowKey={(r, i) => `${r.model}|${r.so}|${r.assy}|${r.day}|${i}`} exportName={`${simId}_moved`} maxHeight="420px" dense
            emptyTitle="Nothing moved" emptyHint="The scenario did not change the cutting order." label="Moved" />
        </SectionCard>
      </div>
      <p className="text-xs text-muted flex items-center gap-1.5"><Clock size={12} aria-hidden />Simulation took <span className="tabnum">{num(result.seconds, 1)}</span> s · <Ltr>{simId}</Ltr> · seed <Ltr>{base.seed}</Ltr></p>
    </div>
  );
}

function dateOf(r: SimResult, day: string) {
  return (r.base.per_day.find((d) => d.day === day) ?? r.scenario.per_day.find((d) => d.day === day))?.date ?? day;
}
