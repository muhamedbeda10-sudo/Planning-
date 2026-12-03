"use client";

import { useMemo, useState } from "react";
import { Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Plan } from "@/lib/api";
import { num } from "@/lib/format";
import { dayStats, splitDay } from "@/lib/plan";
import { ChartCard, Legend, rechartsTip } from "@/components/charts/kit";
import { TableFrame } from "@/components/DataTable";
import { Ltr, SectionCard } from "@/components/primitives";
import { Grid3x3 } from "lucide-react";

export function PlanOverview({ plan, onDay }: { plan: Plan; onDay: (d: string) => void }) {
  const [model, setModel] = useState("");
  const stats = useMemo(() => dayStats(plan, model), [plan, model]);
  const chart = stats.map((s) => ({ name: s.day, sets: s.sets, issue: s.issue ?? 0, net: Math.round((s.net ?? 0) * 100) / 100 }));

  const fin = plan.finished.filter((r) => !model || r.model === model);
  const models = [...new Set(fin.map((r) => r.model))];
  const cell = (m: string, d: string) => fin.find((r) => r.model === m && r.day === d)?.sets ?? 0;
  const rowTotal = (m: string) => plan.days.reduce((a, d) => a + cell(m, d), 0);
  const maxCell = Math.max(1, ...models.flatMap((m) => plan.days.map((d) => cell(m, d))));

  const modelPick = (
    <label className="flex items-center gap-2">
      <span className="filter-label">Model</span>
      <select className="ctl ltr" value={model} onChange={(e) => setModel(e.target.value)}>
        <option value="">All models</option>
        {plan.models.map((m) => <option key={m} value={m}>{m}</option>)}
      </select>
    </label>
  );

  return (
    <div className="space-y-4">
      <ChartCard
        title="Sets and sheets per day"
        sub={model ? <>Model <Ltr>{model}</Ltr> — sheets are for the whole plan</> : "Complete sets (bars) and Bodor sheets to issue (line)"}
        right={<>{modelPick}<Legend items={[{ label: "Complete sets", color: "var(--viz-1)" }, { label: "Sheets issued", color: "var(--viz-2)", line: true }, { label: "Net sheets", color: "var(--viz-5)", line: true }]} /></>}
      >
        <div className="h-[280px]">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={chart} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid vertical={false} strokeDasharray="3 3" />
              <XAxis dataKey="name" tickLine={false} axisLine={{ stroke: "var(--border-strong)" }} />
              <YAxis yAxisId="l" tickLine={false} axisLine={false} width={40} />
              <YAxis yAxisId="r" orientation="right" tickLine={false} axisLine={false} width={40} />
              <Tooltip content={rechartsTip()} cursor={{ fill: "color-mix(in srgb, var(--brand) 8%, transparent)" }} />
              <Bar yAxisId="l" dataKey="sets" name="Complete sets" fill="var(--viz-1)" radius={[4, 4, 0, 0]} maxBarSize={56} onClick={(d: { name?: string }) => d?.name && onDay(d.name)} className="cursor-pointer" />
              <Line yAxisId="r" dataKey="issue" name="Sheets issued" stroke="var(--viz-2)" strokeWidth={2.5} dot={{ r: 3.5 }} type="monotone" />
              <Line yAxisId="r" dataKey="net" name="Net sheets" stroke="var(--viz-5)" strokeWidth={2} strokeDasharray="5 4" dot={false} type="monotone" />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>

      <SectionCard icon={Grid3x3} tone={2} title="Complete sets per model per day" description="Click a day to open its details" padded={false}>
        <TableFrame maxHeight="none" className="!rounded-none !border-x-0 !border-b-0 !shadow-none">
          <table aria-label="Complete sets per model per day">
            <thead>
              <tr>
                <th className="start">Model (BOM)</th>
                {plan.days.map((d) => {
                  const s = splitDay(d);
                  return (
                    <th key={d}>
                      <button type="button" className="dt-th-btn flex-col !gap-0 hover:text-brand-ink" onClick={() => onDay(d)} title={`Open ${d}`}>
                        <span>{s.date}</span><span className="text-[10.5px] font-medium text-muted">{s.wd}</span>
                      </button>
                    </th>
                  );
                })}
                <th>Total</th>
              </tr>
            </thead>
            <tbody>
              {models.map((m) => (
                <tr key={m}>
                  <td className="start code font-semibold">{m}</td>
                  {plan.days.map((d) => {
                    const v = cell(m, d);
                    return (
                      <td key={d} className="tabnum" style={v ? { background: `color-mix(in srgb, var(--viz-1) ${Math.round(8 + (v / maxCell) * 30)}%, transparent)`, fontWeight: 650 } : undefined}>
                        {v ? v : <span className="cell-dim">·</span>}
                      </td>
                    );
                  })}
                  <td className="tabnum font-bold">{rowTotal(m)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <td className="start">Complete sets</td>
                {stats.map((s) => <td key={s.day} className="tabnum">{s.sets}</td>)}
                <td className="tabnum">{stats.reduce((a, s) => a + s.sets, 0)}</td>
              </tr>
              <tr>
                <td className="start">Bodor sheets issued</td>
                {stats.map((s) => <td key={s.day} className="tabnum">{num(s.issue)}</td>)}
                <td className="tabnum">{num(stats.reduce((a, s) => a + (s.issue ?? 0), 0))}</td>
              </tr>
            </tfoot>
          </table>
        </TableFrame>
      </SectionCard>
    </div>
  );
}
