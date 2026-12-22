"use client";

import { Cpu, LayoutGrid } from "lucide-react";
import type { SimLaserPlan, SimLasers, SimNotCut } from "@/lib/api";
import { num } from "@/lib/format";
import { DeltaChip } from "@/components/charts/kit";
import { DataGrid, type Col } from "@/components/DataTable";
import { Badge } from "@/components/Badge";
import { Alert, Ltr, SectionCard } from "@/components/primitives";

// ADR 0056: each laser's work per day, base vs. what-if, as the engine shares a day between the lasers up that day.
// Hours come from the laser parameters (#493) and are provisional; they never limit a day (ADR 0012).

interface Row {
  key: string; day: string; laser: string; name: string; down?: boolean;
  bSheets: number; sSheets: number; bHours: number; sHours: number; bPcs: number; sPcs: number; bNest?: number; sNest?: number;
}

const hours = (m: number) => Math.round((m / 60) * 10) / 10;

function rowsOf(base: SimLaserPlan, scen: SimLaserPlan | undefined, order: (day: string) => string): Row[] {
  const map = new Map<string, Row>();
  const get = (day: string, laser: string, name: string) => {
    const k = `${day}|${laser}`;
    let r = map.get(k);
    if (!r) { r = { key: k, day, laser, name, bSheets: 0, sSheets: 0, bHours: 0, sHours: 0, bPcs: 0, sPcs: 0 }; map.set(k, r); }
    return r;
  };
  for (const x of base.lasers) Object.assign(get(x.day, x.laser, x.name), { bSheets: x.sheets, bHours: hours(x.minutes), bPcs: x.pieces });
  for (const x of scen?.lasers ?? []) Object.assign(get(x.day, x.laser, x.name), { sSheets: x.sheets, sHours: hours(x.minutes), sPcs: x.pieces, down: !!x.down });
  for (const x of base.nest?.by_day ?? []) get(x.day, x.laser, x.laser).bNest = x.sheets;
  for (const x of scen?.nest?.by_day ?? []) get(x.day, x.laser, x.laser).sNest = x.sheets;
  return [...map.values()].sort((a, b) => order(a.day).localeCompare(order(b.day)) || a.laser.localeCompare(b.laser));
}

const pair = (b: number, s: number, digits = 1, up: "good" | "bad" = "bad") => (
  <span className="inline-flex items-baseline gap-1.5 justify-end"><span className="tabnum">{num(s, digits)}</span><DeltaChip value={s - b} up={up} digits={digits} /></span>
);

/** order(day) = the day's ISO date (sorting) */
export function LaserLoad({ lasers, order, simId }: { lasers: SimLasers; order: (day: string) => string; simId: string }) {
  if ("error" in lasers && lasers.error) return <Alert tone="bad">The work per laser could not be worked out: <span className="ltr">{lasers.error}</span></Alert>;
  if (!("base" in lasers)) return null;
  const { base, scenario, notes } = lasers;
  const timed = !!notes?.params;
  const rows = rowsOf(base, scenario, order);
  const nested = !!(base.nest || scenario?.nest);
  const notCut = scenario?.not_cut ?? base.not_cut;

  const cols: Col<Row>[] = [
    { key: "day", label: "Day", className: "whitespace-nowrap", render: (r) => <Ltr>{r.day}</Ltr>, value: (r) => order(r.day) },
    { key: "laser", label: "Laser", className: "whitespace-nowrap", render: (r) => (
      <span className="inline-flex items-center gap-1.5 font-semibold">{r.name} <span className="code text-muted">({r.laser})</span>
        {r.down && <Badge tone="danger">Down</Badge>}</span>
    ) },
    { key: "bSheets", label: "Sheets (base)", num: true, render: (r) => <span className="tabnum">{num(r.bSheets, 1)}</span> },
    { key: "sSheets", label: "Sheets (what-if)", num: true, render: (r) => pair(r.bSheets, r.sSheets) },
    ...(timed ? [
      { key: "bHours", label: "Hours (base)", num: true, render: (r: Row) => <span className="tabnum">{num(r.bHours, 1)}</span> },
      { key: "sHours", label: "Hours (what-if)", num: true, render: (r: Row) => pair(r.bHours, r.sHours) },
    ] as Col<Row>[] : []),
    { key: "sPcs", label: "Pieces (what-if)", num: true, render: (r) => <span className="tabnum">{num(r.sPcs, 0)}</span> },
    ...(nested ? [
      { key: "bNest", label: "Nested sheets (base)", num: true, render: (r: Row) => <span className="tabnum">{r.bNest ?? "–"}</span> },
      { key: "sNest", label: "Nested sheets (what-if)", num: true, render: (r: Row) => (r.sNest === undefined ? "–" : pair(r.bNest ?? 0, r.sNest, 0)) },
    ] as Col<Row>[] : []),
  ];
  const cutCols: Col<SimNotCut>[] = [
    { key: "day", label: "Day", render: (r) => <Ltr>{r.day}</Ltr>, value: (r) => order(r.day) },
    { key: "model", label: "Bom", className: "code font-semibold" },
    { key: "thk", label: "Thk (mm)", num: true },
    { key: "sheets", label: "Sheets", num: true, render: (r) => <span className="tabnum">{num(r.sheets, 1)}</span> },
    { key: "pieces", label: "Pieces", num: true },
    { key: "why", label: "Why", start: true },
  ];
  const nt = (p?: SimLaserPlan) => p?.nest?.totals;

  return (
    <SectionCard icon={Cpu} title="Lasers per day" description="Each laser's sheets and hours, base vs. what-if, shared the way a build shares a day"
      end={timed ? <Badge tone="warning" title="From the laser parameters, checked on one timed sheet only. Information, never a limit.">Hours provisional</Badge>
        : <Badge tone="neutral" title="The planning library has no laser parameters: the lasers share by sheets">No hours</Badge>}>
      <div className="space-y-3">
        {timed && notes && (
          <p className="text-xs text-muted">
            Hours = cut length and pierces by the laser parameters × each laser&apos;s speed setting
            ({Object.entries(notes.speed_pct).map(([m, p]) => `${m} ${num(p, 0)}%`).join(" · ")})
            {Object.values(notes.handling_min ?? {}).some((h) => h > 0)
              ? <> + sheet handling ({Object.entries(notes.handling_min!).map(([m, h]) => `${m} ${num(h, 1)} min`).join(" · ")} a sheet).</>
              : <>; no sheet handling.</>}
            {notes.estimated.length > 0 && <> Estimated from a nearby row: <span title={notes.estimated.join("\n")} className="underline decoration-dotted cursor-help">{notes.estimated.length} thicknesses</span>.</>}
          </p>
        )}
        {nested && (
          <p className="text-sm flex flex-wrap items-center gap-x-3 gap-y-1">
            <span><LayoutGrid size={14} aria-hidden className="text-brand-ink inline me-1.5 align-[-2px]" />Nested with Repeat + fill (rectangles; the true-shape nest is Generate nesting):</span>
            <span>Base <b className="tabnum">{nt(base)?.sheets ?? "–"}</b> sheets{nt(base) ? <> · <span className="tabnum">{num(nt(base)!.util_pct, 1)}</span>% used</> : null}</span>
            {scenario?.nest && <span>What-if <b className="tabnum">{nt(scenario)?.sheets ?? "–"}</b> sheets{nt(scenario) ? <> · <span className="tabnum">{num(nt(scenario)!.util_pct, 1)}</span>% used</> : null}</span>}
          </p>
        )}
        <DataGrid rows={rows} columns={cols} rowKey={(r) => r.key} exportName={`${simId}_lasers`} maxHeight="420px" dense
          emptyTitle="No laser work" label="Lasers per day" />
        {notCut.length > 0 && (
          <>
            <Alert tone="warn">These plates have no laser to cut them on their day.</Alert>
            <DataGrid rows={notCut} columns={cutCols} rowKey={(r, i) => `${r.day}|${r.model}|${r.thk}|${i}`} exportName={`${simId}_not_cut`} maxHeight="300px" dense
              emptyTitle="None" label="Not cut" />
          </>
        )}
      </div>
    </SectionCard>
  );
}
