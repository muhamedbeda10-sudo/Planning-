"use client";

import type { ReactNode } from "react";
import { Button, Field, RepeatSection, Select, TextInput } from "hadi-ui";
import { ASSY, type Assy, type CapacityChange, type LaserDown, type Scenario, type Shortage, type UrgentOrder } from "@/lib/api";
import { isFriday } from "@/lib/format";
import { ASSY_NAME } from "@/lib/plan";
import { DAY_UNITS_DEFAULT } from "@/lib/planInputs";
import { DateField, NumberField } from "../bits";

// The what-if: urgent orders added to the demand, days with less (or more) cutting capacity (complete units of each assembly that
// day: holiday = 0), sheets not in stock until a date, and a laser down for some days (ADR 0056: the engine moves its work;
// plates no laser left cuts wait for another day).

const MATERIALS = ["MS HR", "GI", "SS", "Aluzinc"], SIZES = ["1500x3000", "1220x2440"];
/** the lasers' plan codes (engine machines.py CODE; which asset is which is set in Plant setup) */
const LASERS = [{ value: "BOD1", label: "Bodor 1 (BOD1)" }, { value: "BOD2", label: "Bodor 2 (BOD2)" }];
const list = (all: string[]) => all.map((x) => ({ value: x, label: x }));

type Units = Record<Assy, number>;
export interface CapRow { date: string; units: Units }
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

const wholeUnits = (u: Partial<Units>) => ASSY.every((a) => Number.isInteger(u[a] ?? 0) && (u[a] ?? 0) >= 0);
/** What is wrong with the draft (empty when it can run). */
export function scenarioProblems(d: ScenarioDraft): string[] {
  const p: string[] = [];
  d.urgent.forEach((u, i) => {
    if (!u.model.trim()) p.push(`Urgent order ${i + 1}: enter the model`);
    if (!wholeUnits(u)) p.push(`Urgent order ${i + 1}: whole units, 0 or more`);
    else if (!ASSY.some((a) => (u[a] ?? 0) > 0)) p.push(`Urgent order ${i + 1}: at least one quantity`);
    if (!u.due) p.push(`Urgent order ${i + 1}: due date`);
  });
  d.capacity.forEach((c, i) => {
    if (!c.date) p.push(`Day ${i + 1}: which day`);
    else if (isFriday(c.date)) p.push(`Day ${i + 1}: Friday is already a day off`);
    if (!wholeUnits(c.units)) p.push(`Day ${i + 1}: whole units, 0 or more`);
  });
  d.laser_down.forEach((l, i) => {
    if (!l.machine || !l.from || !l.to) p.push(`Laser down ${i + 1}: laser and both days`);
    else if (l.to < l.from) p.push(`Laser down ${i + 1}: the last day is before the first`);
  });
  d.shortage.forEach((s, i) => {
    if (!s.material || !(Number(s.thk) > 0) || !s.size) p.push(`Shortage ${i + 1}: material, thickness and size`);
    if (!s.until) p.push(`Shortage ${i + 1}: until when`);
  });
  return p;
}

const Kind = ({ title, hint, children }: { title: string; hint: string; children: ReactNode }) => <div className="pg-kind"><p><b>{title}.</b> <span className="hd-muted">{hint}</span></p>{children}</div>;
const units = (of: (a: Assy) => number) => Object.fromEntries(ASSY.map((a) => [a, of(a)])) as Units;

export function ScenarioEditor({ value, onChange, models, start, dayUnits }: { value: ScenarioDraft; onChange: (d: ScenarioDraft) => void; models: string[]; start: string; dayUnits: Units }) {
  // a box of the page's units a day that is empty just now counts as the usual day
  const normal = (a: Assy) => (Number.isFinite(dayUnits[a]) ? dayUnits[a] : DAY_UNITS_DEFAULT), half = () => units((a) => Math.round(normal(a) / 2));
  const set = (p: Partial<ScenarioDraft>) => onChange({ ...value, ...p });
  return (
    <div className="pg-kinds">
      <datalist id="sim-models">{models.map((m) => <option key={m} value={m} />)}</datalist>
      <Kind title="Urgent orders" hint="A new order on top of the demand file.">
        <RepeatSection title="Urgent orders" addLabel="Add an order" items={value.urgent} onChange={(urgent) => set({ urgent })} make={() => ({ model: "", so: "", TN: 0, CB: 0, TC: 0, CF: 0, due: start })}>
          {(u, put) => (
            <>
              <Field label="Model"><TextInput className="pg-wider" list="sim-models" value={u.model} placeholder="44002E18M14" onChange={(e) => put({ ...u, model: e.target.value.trim() })} /></Field>
              <Field label="SO"><TextInput value={u.so} placeholder="URGENT" onChange={(e) => put({ ...u, so: e.target.value })} /></Field>
              {ASSY.map((a) => <NumberField key={a} label={a} value={u[a] ?? 0} onChange={(n) => put({ ...u, [a]: n })} />)}
              <DateField label="Due" value={u.due} onChange={(due) => put({ ...u, due })} />
            </>
          )}
        </RepeatSection>
      </Kind>
      <Kind title="A day's capacity" hint={`A day with its own limit: a holiday is 0, a short day 15. A normal day is ${ASSY.map((a) => `${a} ${normal(a)}`).join(" · ")}.`}>
        <RepeatSection title="A day's capacity" addLabel="Add a day" items={value.capacity} onChange={(capacity) => set({ capacity })} make={() => ({ date: start, units: half() })}>
          {(c, put, i) => (
            <>
              <DateField label="Day" value={c.date} onChange={(date) => put({ ...c, date })} />
              {ASSY.map((a) => <NumberField key={a} label={a} value={c.units[a]} onChange={(n) => put({ ...c, units: { ...c.units, [a]: n } })} />)}
              <span className="hd-row">
                <Button variant="quiet" aria-label={`Day ${i + 1}: no cutting`} title={`No ${ASSY.map((a) => ASSY_NAME[a].toLowerCase()).join(", ")} that day`} onClick={() => put({ ...c, units: units(() => 0) })}>Off</Button>
                <Button variant="quiet" aria-label={`Day ${i + 1}: half of a normal day`} onClick={() => put({ ...c, units: half() })}>Half</Button>
              </span>
            </>
          )}
        </RepeatSection>
      </Kind>
      <Kind title="A laser down" hint="Its work moves to the other laser; plates only it cuts wait for a day a laser can cut them.">
        <RepeatSection title="A laser down" addLabel="Add a laser" items={value.laser_down} onChange={(laser_down) => set({ laser_down })} make={() => ({ machine: LASERS[0].value, from: start, to: start })}>
          {(l, put) => (
            <>
              <Field label="Laser"><Select className="pg-wider" value={l.machine} options={LASERS} onChange={(e) => put({ ...l, machine: e.target.value })} /></Field>
              <DateField label="From" value={l.from} onChange={(from) => put({ ...l, from })} />
              <DateField label="To, included" value={l.to} min={l.from} onChange={(to) => put({ ...l, to })} />
            </>
          )}
        </RepeatSection>
      </Kind>
      <Kind title="A material shortage" hint="Sheets not in stock until a given day.">
        <RepeatSection title="A material shortage" addLabel="Add a shortage" items={value.shortage} onChange={(shortage) => set({ shortage })} make={() => ({ material: MATERIALS[0], thk: 3, size: SIZES[0], until: start })}>
          {(s, put) => (
            <>
              <Field label="Material"><Select value={s.material} options={list(MATERIALS)} onChange={(e) => put({ ...s, material: e.target.value })} /></Field>
              <NumberField label="Thickness" unit="mm" value={s.thk} onChange={(thk) => put({ ...s, thk })} />
              <Field label="Sheet size"><Select value={s.size} options={list(SIZES)} onChange={(e) => put({ ...s, size: e.target.value })} /></Field>
              <DateField label="Until" value={s.until} onChange={(until) => put({ ...s, until })} />
            </>
          )}
        </RepeatSection>
      </Kind>
    </div>
  );
}
