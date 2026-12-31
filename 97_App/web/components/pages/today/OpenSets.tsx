"use client";

import { useState } from "react";
import { Status, type Column } from "hadi-ui";
import { Assembly, Part } from "@/components/pages/PartSign";
import { isoDay, num, shortMo } from "@/lib/format";
import { lacksText, programsOf, type Lack, type OpenSet, type TodayView } from "@/lib/today";
import { Code, Drawer, Table, useTable } from "../bits";

const keyOf = (r: OpenSet) => `${r.day}|${r.model}|${r.mo}|${r.assy}|${r.order}`;

/** Up to this day, the assemblies that are not whole yet by what is recorded as cut, with the parts each one lacks. The one that
 *  lacks the fewest parts stands first. */
export function OpenSets({ sets, day, nested }: { sets: NonNullable<TodayView["assemblies"]>; day: string; /** The day has its programs. */ nested: boolean }) {
  const table = useTable(), parts = useTable();
  const [open, setOpen] = useState<string | null>(null), at = sets.open.find((r) => keyOf(r) === open);
  const none = nested ? <Status tone="warning">In no program left</Status> : <span className="hd-muted">Not nested yet</span>;
  const lacks: Column<Lack>[] = [...LACKS, { id: "in", header: "Comes in", width: 200, value: (r) => r.programs.join(", ") || null, cell: (r) => (r.programs.length ? r.programs.join(", ") : none) }];
  const columns: Column<OpenSet>[] = [
    { id: "assy", header: "Assembly", pinned: true, width: 120, value: (r) => r.assy, cell: (r) => <Assembly of={r.assy} /> },
    { id: "model", header: "Model", width: 160, value: (r) => r.model, cell: (r) => <button type="button" className="pg-state" onClick={() => setOpen(keyOf(r))} title="The parts it lacks, and the programs they come in"><b><Code>{r.model}</Code></b></button> },
    { id: "mo", header: "MO", width: 110, value: (r) => shortMo(r.mo) || null },
    { id: "due", header: "Delivery", width: 120, value: (r) => r.due, cell: (r) => isoDay(r.due) },
    { id: "open", header: "Open", kind: "number", width: 100, value: (r) => r.open, cell: (r) => <>{num(r.open)} <span className="hd-muted">of {num(r.units)}</span></> },
    { id: "lacks", header: "Lacks", width: 340, value: (r) => lacksText(r.lacks), cell: (r) => <span title={r.lacks.map((x) => `${x.part}: ${x.pieces}`).join("\n")}>{lacksText(r.lacks)}</span> },
    { id: "in", header: "Comes in", width: 230, value: (r) => programsOf(r.lacks).join(", ") || null, cell: (r) => { const n = programsOf(r.lacks); return n.length ? <span title={n.join("\n")}><Code>{n[0]}</Code>{n.length > 1 && <span className="hd-muted"> and {num(n.length - 1)} more</span>}</span> : none; } },
  ];
  return (
    <Part sign="tank" hue={2} title="Assemblies still open" note={sets.open.length ? `${num(sets.whole)} of ${num(sets.units)} are whole up to ${isoDay(day)}, by what is recorded as cut. Laser parts only` : `All ${num(sets.units)} up to ${isoDay(day)} are whole`}>
      <Table name="today-open" {...table} label="Assemblies still open" noun={{ one: "line", other: "lines" }} rows={sets.open} columns={columns} keep={["assy", "model", "open", "lacks"]} rowKey={keyOf} none="Every assembly of this day has all its laser parts." phone="cards" />
      <Drawer open={!!at} onClose={() => setOpen(null)} title={at ? `${at.assy} ${at.model}${at.mo ? `, ${shortMo(at.mo)}` : ""}` : ""}>{at && <>
        <p>{num(at.open)} of {num(at.units)} still open. Delivery {isoDay(at.due)}.</p>
        <Table name="today-lacks" {...parts} label="Parts it lacks" noun={{ one: "part", other: "parts" }} rows={at.lacks} columns={lacks} keep={["part", "pieces", "in"]} rowKey={(x) => `${x.part}|${x.thk}`} phone="cards" />
      </>}</Drawer>
    </Part>
  );
}

const LACKS: Column<Lack>[] = [
  { id: "part", header: "Part", pinned: true, width: 230, value: (r) => r.part }, { id: "thk", header: "Thickness", kind: "number", width: 100, value: (r) => r.thk, cell: (r) => `${num(r.thk)} mm` },
  { id: "pieces", header: "Pieces", kind: "number", width: 90, value: (r) => r.pieces },
];
