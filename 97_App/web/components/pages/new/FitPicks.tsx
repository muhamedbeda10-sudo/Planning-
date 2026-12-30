"use client";

import type { ReactNode } from "react";
import { X } from "lucide-react";
import { Combobox, Field, IconButton, Section } from "hadi-ui";
import type { FitSettings, LineRef, OrderLine, OvenDay } from "@/lib/api";
import { isoDay } from "@/lib/format";
import { lineKey } from "@/lib/manual";
import { unitsText } from "@/lib/plan";
import { DateField } from "../bits";

// ADR 0069 the plan's own inputs on its order lines (plan method Fit the nesting only): the orders cut first and the oven days
// typed for this plan. The lines offered and what is sent: lib/fitPicks.ts; the engine judges them.

const words = (l: OrderLine) => [l.model, l.so || "no SO", l.mo, unitsText(l.units), l.balance ? "balance" : ""].filter(Boolean).join(" · ");
const ref = (l: OrderLine): LineRef => ({ model: l.model, so: l.so, mo: l.mo });

function Add({ label, hint, lines, taken, onAdd }: { label: string; hint: string; lines: OrderLine[]; taken: LineRef[]; onAdd: (l: OrderLine) => void }) {
  const has = new Set(taken.map(lineKey)), rest = lines.filter((l) => !has.has(lineKey(l)));
  return (
    <Field label={label} hint={hint}>
      <Combobox label={label} placeholder={rest.length ? "Add an order line" : "No more order lines"} disabled={!rest.length} value={null}
        onChange={(k) => { const l = rest.find((x) => lineKey(x) === k); if (l) onAdd(l); }} options={rest.map((l) => ({ value: lineKey(l), label: words(l) }))} />
    </Field>
  );
}

function Line({ line, more, onRemove, children }: { line: LineRef; more?: ReactNode; onRemove: () => void; children?: ReactNode }) {
  return (
    <li>
      <span className="hd-grow"><b>{line.model}</b> <span className="hd-muted">{[line.so || "no SO", line.mo].filter(Boolean).join(" · ")}</span>{more && <small>{more}</small>}{children}</span>
      <IconButton icon={<X />} label={`Remove ${line.model} ${line.mo || line.so}`} onClick={onRemove} />
    </li>
  );
}

export function FitPicks({ lines, value, onChange }: { lines: OrderLine[]; value: FitSettings; onChange: (v: FitSettings) => void }) {
  const first = value.orders_first ?? [], days = value.oven_days ?? [];
  const of = new Map(lines.map((l) => [lineKey(l), l]));
  const setDays = (rows: OvenDay[]) => onChange({ ...value, oven_days: rows });
  return (
    <Section title="Orders of this plan alone" note="The weekly sheet does not change. The plan says what they cost in late units.">
      <div className="hd-stack">
        <Add label="Orders first" hint="Cut before everything else, the backlog too, in this order" lines={lines} taken={first} onAdd={(l) => onChange({ ...value, orders_first: [...first, ref(l)] })} />
        {first.length > 0 && <ol className="pg-picked" data-numbered>{first.map((l) => <Line key={lineKey(l)} line={l} more={unitsText(of.get(lineKey(l))?.units)} onRemove={() => onChange({ ...value, orders_first: first.filter((x) => x !== l) })} />)}</ol>}
        <Add label="Another oven day" hint="An oven loading day this plan tries for an order line. To cut an order before the rest, add it to Orders first" lines={lines} taken={days} onAdd={(l) => setDays([...days, { ...ref(l), day: "" }])} />
        {days.length > 0 && (
          <ul className="pg-picked">
            {days.map((l) => {
              const on = of.get(lineKey(l));
              return (
                <Line key={lineKey(l)} line={l} more={`On the sheet: ${on?.oven_days.length ? on.oven_days.map(isoDay).join(", ") : on?.balance ? "balance" : "no day"}`} onRemove={() => setDays(days.filter((x) => x !== l))}>
                  <DateField label={`Oven day of ${l.model} ${l.mo || l.so} for this plan`} hideLabel error={!l.day && "Pick its day"} value={l.day} onChange={(day) => setDays(days.map((x) => (x === l ? { ...x, day } : x)))} />
                </Line>
              );
            })}
          </ul>
        )}
      </div>
    </Section>
  );
}
