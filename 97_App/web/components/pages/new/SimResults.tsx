"use client";

import { memo, useMemo, useState } from "react";
import { Chart, Figure, Figures, Notice, Section, Segmented, Status, type Column } from "hadi-ui";
import type { SimKpis, SimLaserPlan, SimLasers, SimLate, SimMoved, SimNotCut, SimPlan, SimResult } from "@/lib/api";
import { num, numbered, signed } from "@/lib/format";
import { completeSets } from "@/lib/simFigures";
import { ASSEMBLY, Code, Delta, exportAs, useFind, useTable, Table } from "../bits";

type Better = "more" | "less";
const FIGURES: { key: Exclude<keyof SimKpis, "laser_down" | "sets"> | "complete_sets"; label: string; better: Better; digits?: number; note?: string }[] = [
  { key: "days", label: "Days", better: "less" },
  { key: "complete_sets", label: "Complete sets", better: "more", note: "Units with every assembly cut" },
  { key: "issued", label: "Sheets to issue", better: "less" },
  { key: "waste", label: "Scrap, sheets", better: "less" },
  { key: "late_units", label: "Late units", better: "less" },
  { key: "late_unit_days", label: "Units × days late", better: "less" },
  { key: "max_late_days", label: "Latest unit, days", better: "less" },
  { key: "avg_set_day", label: "Average day of a set", better: "less", digits: 2, note: "Lower is earlier" },
];
const figure = (p: SimPlan, key: (typeof FIGURES)[number]["key"]) => (key === "complete_sets" ? completeSets(p.per_day) : p.kpis[key]);
const model = <T extends { model: string }>(): Column<T> => ({ id: "model", header: "Model", width: 150, value: (r) => r.model, cell: (r) => <b>{r.model}</b> });
type At = { at: number };

const LATE: Column<SimLate & At>[] = [
  { id: "day", header: "Day", pinned: true, width: 110, value: (r) => r.day },
  model(), { id: "so", header: "SO", width: 110, value: (r) => r.so }, ASSEMBLY,
  { id: "set_k", header: "Unit", kind: "number", width: 75, value: (r) => r.set_k },
  { id: "due", header: "Due", width: 110, value: (r) => r.due },
  { id: "late_days", header: "Days late", kind: "number", width: 130, value: (r) => r.late_days, bar: { hue: "warning" } },
];
const MOVED: Column<SimMoved & At>[] = [
  { id: "day", header: "Day", pinned: true, width: 110, value: (r) => r.day },
  model(), { id: "so", header: "SO", width: 110, value: (r) => r.so }, ASSEMBLY,
  { id: "base", header: "Base", kind: "number", width: 80, value: (r) => r.base },
  { id: "scenario", header: "What-if", kind: "number", width: 90, value: (r) => r.scenario },
  { id: "delta", header: "Change", kind: "number", width: 95, value: (r) => r.scenario - r.base, cell: (r) => <Code>{signed(r.scenario - r.base, 0)}</Code> },
];

/** The plan as it is against the plan with the change. Not drawn again while the form over it is typed in. */
export const SimResults = memo(function SimResults({ result, simId }: { result: SimResult; simId: string }) {
  const { base, scenario } = result;
  const [lateOf, setLateOf] = useState<"scenario" | "base">("scenario");
  const lateTable = useTable(), movedTable = useTable();
  const dateOf = (day: string) => (base.per_day.find((d) => d.day === day) ?? scenario.per_day.find((d) => d.day === day))?.date ?? day;
  const days = [...new Set([...base.per_day, ...scenario.per_day].map((d) => d.day))].sort((a, b) => (dateOf(a) < dateOf(b) ? -1 : 1));
  const two = (get: (d: SimPlan["per_day"][number]) => number | null) => [
    { name: "Base", plan: true, values: days.map((d) => { const x = base.per_day.find((y) => y.day === d); return x ? get(x) : 0; }) },
    { name: "What-if", values: days.map((d) => { const x = scenario.per_day.find((y) => y.day === d); return x ? get(x) : 0; }) },
  ];
  const late = useMemo(() => numbered(result[lateOf].late), [result, lateOf]), moved = useMemo(() => numbered(result.moved), [result.moved]);
  const findLate = useFind(late, LATE, "Search the late units"), findMoved = useFind(moved, MOVED, "Search the moved units");
  const ld = scenario.kpis.laser_down, closed = Object.entries(ld?.closed ?? {});
  return (
    <div className="hd-stack">
      {ld && (
        <Notice tone={closed.length ? "warning" : "info"}>
          Laser down: {ld.windows.map((w) => `${w.machine} ${w.start}${w.end !== w.start ? ` to ${w.end}` : ""}`).join(" · ")}.{" "}
          {closed.length ? <>No laser left cuts {closed.map(([d, t]) => `${d}: ${t.join(", ")} mm`).join(" · ")}; the sets with these plates wait for another day (see Moved).</> : "The other laser cuts every plate of those days, so no unit moves."}
        </Notice>
      )}
      <Section level={3} title="With the change">
        <div className="pg-eight"><Figures label="What-if against base">
          {FIGURES.map((f) => {
            const b = figure(base, f.key), s = figure(scenario, f.key);
            return <Figure key={f.key} value={num(s)} label={f.label} note={<>Base {num(b)} {s !== null && b !== null && <Delta value={s - b} better={f.better} digits={f.digits} />}{f.note && <><br />{f.note}</>}</>} />;
          })}
        </Figures></div>
      </Section>
      <div className="pg-pair">
        <Chart title={`Sheets a day: ${num(scenario.kpis.issued)} in all, ${num(base.kpis.issued)} without the change`} labels={days} series={two((d) => d.issued)} unit="sheets" height={200} note="Before nesting. The day's limit is in units, not sheets." />
        <Chart title="Complete sets a day" labels={days} series={two((d) => completeSets([d]))} unit="sets" height={200} />
        <Chart title={`Late units a day: ${num(scenario.kpis.late_units)} in all, ${num(base.kpis.late_units)} without the change`} labels={days} series={two((d) => d.late_units)} unit="units" height={200} />
      </div>
      {result.lasers && <Lasers lasers={result.lasers} order={dateOf} simId={simId} />}
      <Section level={3} title="Late units" note={`${num(scenario.late.length)} with the change, ${num(base.late.length)} without`}
        end={<Segmented label="Which plan" value={lateOf} onChange={(v) => setLateOf(v as typeof lateOf)} options={[{ value: "scenario", label: "What-if" }, { value: "base", label: "Base" }]} />}>
        <Table {...lateTable} label="Late units" noun={{ one: "unit", other: "units" }} rows={findLate.rows} all={late} columns={LATE} rowKey={(r) => String(r.at)} pageSize={25} phone="cards" toolbar={findLate.box} none={late.length ? undefined : "No late units."} onExport={exportAs(`${simId}_late_${lateOf}`, LATE)} />
      </Section>
      <Section level={3} title="Moved" note="Units cut on another day than without the change">
        <Table {...movedTable} label="Moved units" noun={{ one: "row", other: "rows" }} rows={findMoved.rows} all={moved} columns={MOVED} rowKey={(r) => String(r.at)} pageSize={25} phone="cards" toolbar={findMoved.box} none={moved.length ? undefined : "Nothing moved: the change left the cutting order as it is."} onExport={exportAs(`${simId}_moved`, MOVED)} />
      </Section>
      <p className="hd-note">Worked out in {num(result.seconds, 1)} s · <Code>{simId}</Code> · seed <Code>{base.seed}</Code></p>
    </div>
  );
});

// ---------------------------------------------------------------- the lasers

// ADR 0056: each laser's work per day, base against what-if, as the engine shares a day between the lasers up that day. Hours come
// from the laser parameters (#493) and are provisional; they never limit a day (ADR 0012).
interface Work { key: string; day: string; laser: string; name: string; down?: boolean; bSheets: number; sSheets: number; bHours: number; sHours: number; bPcs: number; sPcs: number; bNest?: number; sNest?: number }
const hours = (m: number) => Math.round((m / 60) * 10) / 10;

function work(base: SimLaserPlan, scen: SimLaserPlan | undefined, order: (day: string) => string): Work[] {
  const all = new Map<string, Work>();
  const at = (day: string, laser: string, name: string) => {
    const key = `${day}|${laser}`, r = all.get(key) ?? { key, day, laser, name, bSheets: 0, sSheets: 0, bHours: 0, sHours: 0, bPcs: 0, sPcs: 0 };
    all.set(key, r);
    return r;
  };
  for (const x of base.lasers) Object.assign(at(x.day, x.laser, x.name), { bSheets: x.sheets, bHours: hours(x.minutes), bPcs: x.pieces });
  for (const x of scen?.lasers ?? []) Object.assign(at(x.day, x.laser, x.name), { sSheets: x.sheets, sHours: hours(x.minutes), sPcs: x.pieces, down: !!x.down });
  for (const x of base.nest?.by_day ?? []) at(x.day, x.laser, x.laser).bNest = x.sheets;
  for (const x of scen?.nest?.by_day ?? []) at(x.day, x.laser, x.laser).sNest = x.sheets;
  return [...all.values()].sort((a, b) => order(a.day).localeCompare(order(b.day)) || a.laser.localeCompare(b.laser));
}
const change = (b: number, s: number, digits = 1) => <>{num(s, digits)} <Delta value={s - b} better="less" digits={digits} /></>;

function Lasers({ lasers, order, simId }: { lasers: SimLasers; order: (day: string) => string; simId: string }) {
  const table = useTable(), cutTable = useTable();
  if ("error" in lasers && lasers.error) return <Notice tone="danger">The work of each laser could not be worked out: {lasers.error}</Notice>;
  if (!("base" in lasers)) return null;
  const { base, scenario, notes } = lasers, timed = !!notes?.params, nested = !!(base.nest || scenario?.nest);
  const notCut = numbered(scenario?.not_cut ?? base.not_cut);
  const columns: Column<Work>[] = [
    { id: "day", header: "Day", pinned: true, width: 110, value: (r) => order(r.day), cell: (r) => r.day },
    { id: "laser", header: "Laser", width: 190, value: (r) => r.laser, cell: (r) => <span className="hd-row"><b>{r.name}</b> <span className="hd-muted">{r.laser}</span>{r.down && <Status tone="danger">Down</Status>}</span> },
    { id: "bSheets", header: "Sheets, base", kind: "number", width: 115, value: (r) => r.bSheets, cell: (r) => num(r.bSheets, 1) },
    { id: "sSheets", header: "Sheets, what-if", kind: "number", width: 140, value: (r) => r.sSheets, cell: (r) => change(r.bSheets, r.sSheets) },
    ...(timed ? [
      { id: "bHours", header: "Hours, base", kind: "number", width: 110, value: (r) => r.bHours, cell: (r) => num(r.bHours, 1) },
      { id: "sHours", header: "Hours, what-if", kind: "number", width: 135, value: (r) => r.sHours, cell: (r) => change(r.bHours, r.sHours) },
    ] as Column<Work>[] : []),
    { id: "sPcs", header: "Pieces, what-if", kind: "number", width: 130, value: (r) => r.sPcs, cell: (r) => num(r.sPcs, 0) },
    ...(nested ? [
      { id: "bNest", header: "Nested sheets, base", kind: "number", width: 155, value: (r) => r.bNest },
      { id: "sNest", header: "Nested sheets, what-if", kind: "number", width: 175, value: (r) => r.sNest, cell: (r) => (r.sNest === undefined ? "—" : change(r.bNest ?? 0, r.sNest, 0)) },
    ] as Column<Work>[] : []),
  ];
  const cut: Column<SimNotCut & At>[] = [
    { id: "day", header: "Day", pinned: true, width: 110, value: (r) => order(r.day), cell: (r) => r.day },
    model(), { id: "thk", header: "Thickness (mm)", kind: "number", width: 130, value: (r) => r.thk },
    { id: "sheets", header: "Sheets", kind: "number", width: 85, value: (r) => r.sheets, cell: (r) => num(r.sheets, 1) },
    { id: "pieces", header: "Pieces", kind: "number", width: 85, value: (r) => r.pieces },
    { id: "why", header: "Why", width: 280, value: (r) => r.why },
  ];
  const nest = (word: string, p?: SimLaserPlan) => p?.nest && `${word} ${p.nest.totals ? `${num(p.nest.totals.sheets)} sheets, ${num(p.nest.totals.util_pct, 1)}% used` : "—"}`;
  const handling = Object.entries(notes?.handling_min ?? {});
  return (
    <Section level={3} title="Lasers, day by day" note={timed ? "The hours are provisional: from the laser parameters, checked on one timed sheet. They limit nothing." : "No hours: the planning library has no laser parameters, so the lasers share by sheets."}>
      <div className="hd-stack">
        {nested && <p><b>Nested with Repeat + fill</b> (rectangles; the true-shape nest is Generate nesting): {[nest("base", base), nest("what-if", scenario)].filter(Boolean).join(" · ")}</p>}
        <Table {...table} label="Lasers, day by day" noun={{ one: "row", other: "rows" }} rows={work(base, scenario, order)} columns={columns} keep={["laser", "bSheets", "sSheets", "bHours", "sHours", "sPcs", "bNest", "sNest"]} rowKey={(r) => r.key} pageSize={30} phone="cards" onExport={exportAs(`${simId}_lasers`, columns)}
          note={timed && notes ? <>Hours: cut length and pierces by the laser parameters × each laser&apos;s speed ({Object.entries(notes.speed_pct).map(([m, p]) => `${m} ${num(p, 0)}%`).join(" · ")}){handling.some(([, h]) => h > 0) ? <>, and sheet handling ({handling.map(([m, h]) => `${m} ${num(h, 1)} min`).join(" · ")} a 1220 x 2440 sheet)</> : ", with no sheet handling"}.{notes.estimated.length > 0 && <> Estimated from a nearby row: {notes.estimated.join(", ")}.</>}</> : undefined} />
        {notCut.length > 0 && (
          <>
            <Notice tone="warning">These plates have no laser to cut them on their day.</Notice>
            <Table {...cutTable} label="Not cut" noun={{ one: "row", other: "rows" }} rows={notCut} columns={cut} rowKey={(r) => String(r.at)} pageSize={25} phone="cards" onExport={exportAs(`${simId}_not_cut`, cut)} />
          </>
        )}
      </div>
    </Section>
  );
}
