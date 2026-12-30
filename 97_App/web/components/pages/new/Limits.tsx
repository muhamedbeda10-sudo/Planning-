"use client";

import { X } from "lucide-react";
import { Button, Combobox, Field, Section } from "hadi-ui";
import { ASSY, type Assy } from "@/lib/api";
import { ASSY_NAME } from "@/lib/plan";
import { DAY_UNITS_DEFAULT, dayUnitsValid, defaultDayUnits } from "@/lib/planInputs";
import { NumberField } from "../bits";

/** The complete units of each assembly cut a day, from any models (Beda 03-12: 30), and the models cut first, in order. */
export function Limits({ units, onUnits, models, first, onFirst }: {
  units: Record<Assy, number>; onUnits: (u: Record<Assy, number>) => void;
  /** The models of the demand; null while there is none. */ models: string[] | null; first: string[]; onFirst: (m: string[]) => void;
}) {
  const same = ASSY.every((a) => units[a] === DAY_UNITS_DEFAULT), rest = (models ?? []).filter((m) => !first.includes(m));
  return (
    <Section title="Limits and what goes first">
      <div className="hd-stack">
        <div role="group" aria-label="Day limit: complete units of each assembly">
          <div className="hd-row"><span className="hd-label hd-grow">Units a day, of each assembly</span>{!same && <Button variant="quiet" onClick={() => onUnits(defaultDayUnits())}>Back to {DAY_UNITS_DEFAULT}</Button>}</div>
          <div className="pg-four">{ASSY.map((a) => <NumberField key={a} label={a} value={units[a]} onChange={(v) => onUnits({ ...units, [a]: v })} hint={ASSY_NAME[a]} />)}</div>
          {dayUnitsValid(units) ? <p className="hd-note">From any models; TN and TC as a pair. No limit in hours, and in sheets only with Fit the nesting.</p> : <p className="hd-error" role="alert">Whole numbers, 0 to 1,000, at least one above 0</p>}
        </div>
        <Field label="Models to cut first" hint={models ? "In the order they are picked" : "Pick a demand file first"}>
          <Combobox label="Models to cut first" placeholder={first.length ? "Add another model" : "None: the order of the file"} disabled={!rest.length} value={null} onChange={(m) => m && onFirst([...first, m])} options={rest.map((m) => ({ value: m, label: m }))} />
        </Field>
        {first.length > 0 && (
          <div className="hd-row" role="group" aria-label="Cut first, in this order">
            {first.map((m, i) => <Button key={m} onClick={() => onFirst(first.filter((x) => x !== m))} aria-label={`Take ${m} off the models to cut first`}><span className="hd-muted">{i + 1}</span> {m} <X aria-hidden /></Button>)}
            {first.length > 1 && <Button variant="quiet" onClick={() => onFirst([])}>Clear all</Button>}
          </div>
        )}
      </div>
    </Section>
  );
}
