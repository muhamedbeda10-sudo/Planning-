"use client";

import { Factory, PackageX, Plus, PowerOff, Siren, Trash2 } from "lucide-react";
import type { Assy, CapacityChange, LaserDown, Scenario, Shortage, UrgentOrder } from "@/lib/api";
import { ASSY } from "@/lib/api";
import { isFriday } from "@/lib/format";
import { ASSY_NAME } from "@/lib/plan";
import { TableFrame } from "@/components/DataTable";
import { Badge } from "@/components/Badge";

// The what-if: urgent orders added to the demand, days with less (or more)
// cutting capacity (complete units of each assembly that day: holiday = 0), sheets not in stock until a date, and a laser
// down for some days (ADR 0056: the engine moves its work; plates no laser left cuts wait for another day).

export const MATERIALS = ["MS HR", "GI", "SS", "Aluzinc"];
export const SIZES = ["1500x3000", "1220x2440"];
/** the lasers' plan codes (engine machines.py CODE; which asset is which is set in Plant setup) */
export const LASERS = [{ code: "BOD1", name: "Bodor 1" }, { code: "BOD2", name: "Bodor 2" }];

export interface CapRow { date: string; units: Record<Assy, number> }
export interface ScenarioDraft { urgent: UrgentOrder[]; capacity: CapRow[]; shortage: Shortage[]; laser_down: LaserDown[] }
export const emptyScenario = (): ScenarioDraft => ({ urgent: [], capacity: [], shortage: [], laser_down: [] });
export const scenarioSize = (d: ScenarioDraft) => d.urgent.length + d.capacity.length + d.shortage.length + d.laser_down.length;

/** The draft as the server reads it. */
export function toScenario(d: ScenarioDraft): Scenario {
  return {
    urgent: d.urgent.map((u) => ({ ...u, so: u.so || "URGENT" })),
    capacity: d.capacity.map((c): CapacityChange => ({ date: c.date, units: { ...c.units } })),
    shortage: d.shortage.map((s) => ({ ...s, thk: Number(s.thk) })),
    laser_down: d.laser_down.map((l) => ({ ...l })),
  };
}

/** What is wrong with the draft (empty when it can run). */
export function scenarioProblems(d: ScenarioDraft): string[] {
  const p: string[] = [];
  d.urgent.forEach((u, i) => {
    if (!u.model.trim()) p.push(`Urgent order ${i + 1}: enter the model`);
    if (!ASSY.some((a) => (u[a] ?? 0) > 0)) p.push(`Urgent order ${i + 1}: at least one quantity`);
    if (!u.due) p.push(`Urgent order ${i + 1}: due date`);
  });
  d.capacity.forEach((c, i) => {
    if (!c.date) p.push(`Capacity ${i + 1}: day`);
    else if (isFriday(c.date)) p.push(`Capacity ${i + 1}: Friday is already a day off`);
    if (!ASSY.every((a) => Number.isInteger(c.units[a]) && c.units[a] >= 0)) p.push(`Capacity ${i + 1}: whole units, 0 or more`);
  });
  d.shortage.forEach((s, i) => {
    if (!s.material || !(Number(s.thk) > 0) || !s.size) p.push(`Shortage ${i + 1}: material, thickness and size`);
    if (!s.until) p.push(`Shortage ${i + 1}: until when`);
  });
  d.laser_down.forEach((l, i) => {
    if (!l.machine || !l.from || !l.to) p.push(`Laser down ${i + 1}: laser and both days`);
    else if (l.to < l.from) p.push(`Laser down ${i + 1}: the last day is before the first`);
  });
  return p;
}

const del = (label: string, on: () => void) => (
  <button type="button" className="icon-btn" onClick={on} aria-label={label} title={label}><Trash2 size={15} aria-hidden /></button>
);

function Block({ icon: I, title, hint, onAdd, addLabel, count, children }: {
  icon: typeof Siren; title: string; hint: string; onAdd: () => void; addLabel: string; count: number; children: React.ReactNode;
}) {
  return (
    <div className="border-b last:border-b-0">
      <div className="flex flex-wrap items-center gap-2 py-2">
        <I size={16} className="text-brand-ink" aria-hidden />
        <h4 className="font-bold text-sm">{title}</h4>
        {count > 0 && <Badge tone="info">{count}</Badge>}
        <span className="text-xs text-muted">{hint}</span>
        <button type="button" className="btn btn-secondary btn-sm ms-auto" onClick={onAdd}><Plus size={14} aria-hidden />{addLabel}</button>
      </div>
      {count > 0 && <div className="pb-2">{children}</div>}
    </div>
  );
}

export function ScenarioEditor({ value, onChange, models, start, dayUnits }: { value: ScenarioDraft; onChange: (d: ScenarioDraft) => void; models: string[]; start: string; dayUnits: Record<Assy, number> }) {
  const set = <K extends keyof ScenarioDraft>(k: K, rows: ScenarioDraft[K]) => onChange({ ...value, [k]: rows });
  const upd = <K extends keyof ScenarioDraft>(k: K, i: number, patch: Partial<ScenarioDraft[K][number]>) =>
    set(k, value[k].map((r, j) => (j === i ? { ...r, ...patch } : r)) as ScenarioDraft[K]);
  const rm = <K extends keyof ScenarioDraft>(k: K, i: number) => set(k, value[k].filter((_, j) => j !== i) as ScenarioDraft[K]);

  return (
    <div>
      <datalist id="sim-models">{models.map((m) => <option key={m} value={m} />)}</datalist>

      <Block icon={Siren} title="Urgent orders" hint="A new order added on top of the demand file" count={value.urgent.length} addLabel="Add order"
        onAdd={() => set("urgent", [...value.urgent, { model: "", so: "", TN: 0, CB: 0, TC: 0, CF: 0, due: start }])}>
        <TableFrame dense>
          <table>
            <thead><tr><th>Bom</th><th>SO</th>{ASSY.map((a) => <th key={a} title={ASSY_NAME[a]}>{a}</th>)}<th>Due</th><th /></tr></thead>
            <tbody>
              {value.urgent.map((u, i) => (
                <tr key={i}>
                  <td><input className="ctl ctl-sm w-36 code" list="sim-models" value={u.model} aria-label={`Order ${i + 1} model`} placeholder="44002E18M14" onChange={(e) => upd("urgent", i, { model: e.target.value.trim() })} /></td>
                  <td><input className="ctl ctl-sm w-28 code" value={u.so} aria-label={`Order ${i + 1} SO`} placeholder="URGENT" onChange={(e) => upd("urgent", i, { so: e.target.value })} /></td>
                  {ASSY.map((a) => (
                    <td key={a}><input type="number" min={0} className="ctl ctl-sm w-16 tabnum" value={u[a] ?? 0} aria-label={`Order ${i + 1} ${a}`} onChange={(e) => upd("urgent", i, { [a]: Math.max(0, Number(e.target.value)) })} /></td>
                  ))}
                  <td><input type="date" className="ctl ctl-sm" value={u.due} aria-label={`Order ${i + 1} due date`} onChange={(e) => upd("urgent", i, { due: e.target.value })} /></td>
                  <td>{del(`Remove order ${i + 1}`, () => rm("urgent", i))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableFrame>
      </Block>

      <Block icon={Factory} title="Capacity change" hint={`A day with its own limit: holiday = 0, short day = 15 (a normal day is ${ASSY.map((a) => `${dayUnits[a]} ${a}`).join(" · ")})`}
        count={value.capacity.length} addLabel="Add day"
        onAdd={() => set("capacity", [...value.capacity, { date: start, units: Object.fromEntries(ASSY.map((a) => [a, Math.round(dayUnits[a] / 2)])) as Record<Assy, number> }])}>
        <TableFrame dense>
          <table>
            <thead><tr><th>Date</th>{ASSY.map((a) => <th key={a} title={ASSY_NAME[a]}><span className={`assy-${a}`}>{a}</span></th>)}<th>Quick</th><th /></tr></thead>
            <tbody>
              {value.capacity.map((c, i) => {
                const all = (f: number) => upd("capacity", i, { units: Object.fromEntries(ASSY.map((a) => [a, Math.round(dayUnits[a] * f)])) as Record<Assy, number> });
                return (
                  <tr key={i}>
                    <td><input type="date" className="ctl ctl-sm" value={c.date} aria-label={`Day ${i + 1}`} onChange={(e) => upd("capacity", i, { date: e.target.value })} /></td>
                    {ASSY.map((a) => (
                      <td key={a}><input type="number" min={0} step={1} className="ctl ctl-sm w-16 tabnum" value={c.units[a]} aria-label={`${ASSY_NAME[a]} units on day ${i + 1}`}
                        onChange={(e) => upd("capacity", i, { units: { ...c.units, [a]: Math.max(0, Math.round(Number(e.target.value) || 0)) } })} /></td>
                    ))}
                    <td className="whitespace-nowrap">
                      <button type="button" className="btn btn-ghost btn-sm" onClick={() => all(0)} title="No cutting that day">Off</button>
                      <button type="button" className="btn btn-ghost btn-sm" onClick={() => all(0.5)} title="Half of a normal day">½</button>
                    </td>
                    <td>{del(`Remove day ${i + 1}`, () => rm("capacity", i))}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </TableFrame>
      </Block>

      <Block icon={PowerOff} title="Laser down" hint="Its work moves to the other laser; plates only it cuts wait for a day a laser can cut them"
        count={value.laser_down.length} addLabel="Add laser"
        onAdd={() => set("laser_down", [...value.laser_down, { machine: LASERS[0].code, from: start, to: start }])}>
        <TableFrame dense>
          <table>
            <thead><tr><th>Laser</th><th>From</th><th>To (included)</th><th /></tr></thead>
            <tbody>
              {value.laser_down.map((l, i) => (
                <tr key={i}>
                  <td><select className="ctl ctl-sm" value={l.machine} aria-label={`Laser ${i + 1}`} onChange={(e) => upd("laser_down", i, { machine: e.target.value })}>
                    {LASERS.map((m) => <option key={m.code} value={m.code}>{m.name} ({m.code})</option>)}</select></td>
                  <td><input type="date" className="ctl ctl-sm" value={l.from} aria-label={`Laser ${i + 1} down from`} onChange={(e) => upd("laser_down", i, { from: e.target.value })} /></td>
                  <td><input type="date" className="ctl ctl-sm" value={l.to} min={l.from} aria-label={`Laser ${i + 1} down until`} onChange={(e) => upd("laser_down", i, { to: e.target.value })} /></td>
                  <td>{del(`Remove laser ${i + 1}`, () => rm("laser_down", i))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableFrame>
      </Block>

      <Block icon={PackageX} title="Material shortage" hint="Sheets not in stock until a given day" count={value.shortage.length} addLabel="Add shortage"
        onAdd={() => set("shortage", [...value.shortage, { material: "MS HR", thk: 3, size: SIZES[0], until: start }])}>
        <TableFrame dense>
          <table>
            <thead><tr><th>Material</th><th>Thk (mm)</th><th>Sheet size</th><th>Until</th><th /></tr></thead>
            <tbody>
              {value.shortage.map((s, i) => (
                <tr key={i}>
                  <td><select className="ctl ctl-sm" value={s.material} aria-label={`Material ${i + 1}`} onChange={(e) => upd("shortage", i, { material: e.target.value })}>{MATERIALS.map((m) => <option key={m}>{m}</option>)}</select></td>
                  <td><input type="number" min={0.5} step={0.5} className="ctl ctl-sm w-20 tabnum" value={s.thk} aria-label={`Thickness ${i + 1}`} onChange={(e) => upd("shortage", i, { thk: Number(e.target.value) })} /></td>
                  <td><select className="ctl ctl-sm" value={s.size} aria-label={`Size ${i + 1}`} onChange={(e) => upd("shortage", i, { size: e.target.value })}>{SIZES.map((m) => <option key={m}>{m}</option>)}</select></td>
                  <td><input type="date" className="ctl ctl-sm" value={s.until} aria-label={`Until ${i + 1}`} onChange={(e) => upd("shortage", i, { until: e.target.value })} /></td>
                  <td>{del(`Remove shortage ${i + 1}`, () => rm("shortage", i))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableFrame>
      </Block>
    </div>
  );
}
