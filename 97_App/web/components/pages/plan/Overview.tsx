"use client";

import { Table } from "../bits";
import { useMemo, useState, type CSSProperties } from "react";
import { Combobox, type Column } from "hadi-ui";
import type { Plan } from "@/lib/api";
import { dayStats } from "@/lib/plan";
import { Drawings } from "./Drawings";
import { FEW } from "@/lib/plan";
import { Part } from "../PartSign";
import { SetsPerDay, SheetsPerDay } from "../PerDay";

/** A figure in a cell, tinted by how much of the largest it is; a press opens its day. */
export function Heat({ share, tone, label, onOpen, children }: { share: number; tone?: "over" | "near"; label: string; onOpen: () => void; children: string | number }) {
  return <button type="button" className="pg-heat" data-tone={tone} style={{ "--share": `${Math.round(8 + share * 34)}%` } as CSSProperties} aria-label={label} onClick={onOpen}>{children}</button>;
}

interface Row { model: string; days: number[]; all: number }

/** The plan day by day: its sheets, its complete sets, and the sets of each model. A press on a day opens it. */
export function Overview({ plan, onDay }: { plan: Plan; onDay: (day: string) => void }) {
  const [model, setModel] = useState<string | null>(null);
  const all = useMemo(() => dayStats(plan), [plan]);
  const stats = useMemo(() => (model ? dayStats(plan, model) : all), [plan, model, all]);
  const rows = useMemo<Row[]>(() => {
    const m = new Map<string, Row>();
    for (const r of plan.finished) {
      if (model && r.model !== model) continue;
      const row = m.get(r.model) ?? { model: r.model, days: plan.days.map(() => 0), all: 0 }, at = plan.days.indexOf(r.day);
      if (at >= 0) { row.days[at] += r.sets; row.all += r.sets; }
      m.set(r.model, row);
    }
    return [...m.values()];
  }, [plan, model]);
  const top = Math.max(1, ...rows.flatMap((r) => r.days));
  const columns: Column<Row>[] = [
    { id: "model", header: "Model (BOM)", pinned: true, width: 170, value: (r) => r.model, cell: (r) => <b>{r.model}</b> },
    ...plan.days.map((d, at): Column<Row> => ({ id: d, header: d, kind: "number", width: 104, value: (r) => r.days[at], total: "sum",
      cell: (r) => (r.days[at] ? <Heat share={r.days[at] / top} label={`${r.model}, ${d}: ${r.days[at]} sets. Open the day`} onOpen={() => onDay(d)}>{r.days[at]}</Heat> : <span className="hd-muted" aria-hidden>·</span>) })),
    { id: "all", header: "Total", kind: "number", width: 130, value: (r) => r.all, total: "sum", bar: {} },
  ];
  const pick = <Combobox look="filter" label="Model" all="All models" value={model} onChange={setModel} options={plan.models.map((m) => ({ value: m, label: m }))} />;
  return (
    <>
      <Drawings all={plan.drawings} />
      {plan.days.length > FEW && <div className="pg-pair">
        <SheetsPerDay stats={all} height={230} onDay={onDay} />
        <SetsPerDay stats={stats} height={230} onDay={onDay} model={model ?? undefined} />
      </div>}
      <Part sign="transformer" title="Complete sets of each model" note={model && plan.days.length > FEW ? "One model is shown, in the drawing of the sets too." : "A press on a figure opens that day."} end={pick}>
        <Table label="Complete sets per model per day" noun={{ one: "model", other: "models" }} rows={rows} columns={columns} rowKey={(r) => r.model} />
      </Part>
    </>
  );
}
