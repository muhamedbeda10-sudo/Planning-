"use client";

import { CalendarClock, ListOrdered, Trash2 } from "lucide-react";
import type { FitSettings, LineRef, OrderLine, OvenDay } from "@/lib/api";
import { isoDay } from "@/lib/format";
import { lineKey } from "@/lib/manual";
import { unitsText } from "@/lib/plan";
import { TableFrame } from "@/components/DataTable";
import { Badge } from "@/components/Badge";
import { DateInput, IconButton, Ltr, Select } from "@/components/primitives";

// ADR 0069 the plan's own inputs on its order lines (plan method Fit the nesting only): the orders cut first and the
// oven days typed for this plan. The lines offered and what is sent: lib/fitPicks.ts; the engine judges them.

const optionText = (l: OrderLine) => [l.model, l.so || "no SO", l.mo, unitsText(l.units), l.balance ? "balance" : ""].filter(Boolean).join(" | ");

function AddLine({ label, lines, taken, onAdd }: { label: string; lines: OrderLine[]; taken: Set<string>; onAdd: (l: OrderLine) => void }) {
  const rest = lines.filter((l) => !taken.has(lineKey(l)));
  return (
    <Select compact className="ctl-sm ms-auto max-w-full sm:max-w-80" value="" aria-label={label} disabled={!rest.length}
      onChange={(e) => { const l = rest.find((x) => lineKey(x) === e.target.value); if (l) onAdd(l); }}>
      <option value="">{rest.length ? `${label}…` : "No more order lines"}</option>
      {rest.map((l) => <option key={lineKey(l)} value={lineKey(l)}>{optionText(l)}</option>)}
    </Select>
  );
}

function Block({ icon: I, title, hint, count, add, children }: {
  icon: typeof ListOrdered; title: string; hint: string; count: number; add: React.ReactNode; children: React.ReactNode;
}) {
  return (
    <div className="border-b last:border-b-0">
      <div className="flex flex-wrap items-center gap-2 py-2">
        <I size={16} className="text-brand-ink" aria-hidden />
        <h3 className="font-bold text-sm">{title}</h3>
        {count > 0 && <Badge tone="info">{count}</Badge>}
        <span className="text-xs text-muted">{hint}</span>
        {add}
      </div>
      {count > 0 && <div className="pb-2">{children}</div>}
    </div>
  );
}

const del = (label: string, on: () => void) => <IconButton icon={Trash2} label={label} onClick={on} />;
const lineCells = (l: LineRef) => (
  <>
    <td className="code whitespace-nowrap"><Ltr>{l.model}</Ltr></td>
    <td className="code whitespace-nowrap"><Ltr>{l.so || "—"}</Ltr></td>
    <td className="code whitespace-nowrap"><Ltr>{l.mo || "—"}</Ltr></td>
  </>
);

export function FitPicksPicker({ lines, value, onChange }: { lines: OrderLine[]; value: FitSettings; onChange: (v: FitSettings) => void }) {
  const first = value.orders_first ?? [], days = value.oven_days ?? [];
  const byKey = new Map(lines.map((l) => [lineKey(l), l]));
  const ref = (l: OrderLine): LineRef => ({ model: l.model, so: l.so, mo: l.mo });
  const setDays = (rows: OvenDay[]) => onChange({ ...value, oven_days: rows });
  return (
    <div>
      <Block icon={ListOrdered} title="Orders first" hint="Cut before everything else, the backlog too, in this order" count={first.length}
        add={<AddLine label="Add an order first" lines={lines} taken={new Set(first.map(lineKey))} onAdd={(l) => onChange({ ...value, orders_first: [...first, ref(l)] })} />}>
        <TableFrame dense label="Orders first">
          <table>
            <thead><tr><th>#</th><th>Bom</th><th>SO</th><th>MO</th><th>Units</th><th><span className="sr-only">Remove</span></th></tr></thead>
            <tbody>
              {first.map((l, i) => (
                <tr key={lineKey(l)}>
                  <td className="tabnum">{i + 1}</td>
                  {lineCells(l)}
                  <td className="tabnum whitespace-nowrap"><Ltr>{unitsText(byKey.get(lineKey(l))?.units) || "—"}</Ltr></td>
                  <td>{del(`Remove ${l.model} ${l.mo || l.so} from the orders first`, () => onChange({ ...value, orders_first: first.filter((x) => x !== l) }))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableFrame>
      </Block>

      <Block icon={CalendarClock} title="Oven days for this plan" hint="Another oven loading day for an order line, tried by this plan: the weekly sheet does not change. To cut an order before the rest, add it to Orders first" count={days.length}
        add={<AddLine label="Type an oven day for an order" lines={lines} taken={new Set(days.map(lineKey))} onAdd={(l) => setDays([...days, { ...ref(l), day: "" }])} />}>
        <TableFrame dense label="Oven days for this plan">
          <table>
            <thead><tr><th>Bom</th><th>SO</th><th>MO</th><th>On the sheet</th><th>For this plan</th><th><span className="sr-only">Remove</span></th></tr></thead>
            <tbody>
              {days.map((l) => {
                const on = byKey.get(lineKey(l));
                return (
                  <tr key={lineKey(l)}>
                    {lineCells(l)}
                    <td className="tabnum whitespace-nowrap"><Ltr>{on?.oven_days.length ? on.oven_days.map(isoDay).join(", ") : on?.balance ? "balance" : "—"}</Ltr></td>
                    <td>
                      <DateInput compact className="ctl-sm" value={l.day} aria-invalid={!l.day} aria-label={`Oven day of ${l.model} ${l.mo || l.so} for this plan`}
                        onChange={(e) => setDays(days.map((x) => (x === l ? { ...x, day: e.target.value } : x)))} />
                    </td>
                    <td>{del(`Remove the oven day of ${l.model} ${l.mo || l.so}`, () => setDays(days.filter((x) => x !== l)))}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </TableFrame>
      </Block>
    </div>
  );
}
