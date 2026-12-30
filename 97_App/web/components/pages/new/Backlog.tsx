"use client";

import { useMemo, useState } from "react";
import { Undo2 } from "lucide-react";
import { Button, DataTable, Figure, Figures, Loading, Section, type Column } from "hadi-ui";
import { ASSY, type Backlog as Data, type BacklogPlan, type BacklogRow } from "@/lib/api";
import { num, numbered } from "@/lib/format";
import { ASSY_NAME, unitsText, unitsTotal } from "@/lib/plan";
import type { Loaded } from "@/lib/useApi";
import { ASSEMBLY, Drawer, exportAs, LINE, Unread, useFind, useTable } from "../bits";

const PLANS: Column<BacklogPlan>[] = [
  { id: "plan_id", header: "Plan", pinned: true, width: 170, value: (r) => r.plan_id, cell: (r) => <b>{r.plan_id}</b> },
  { id: "source_plan", header: "Plan file", width: 260, value: (r) => r.source_plan },
  ...ASSY.map((a): Column<BacklogPlan> => ({ id: a, header: a, kind: "number", width: 75, value: (r) => r.units[a] ?? 0, total: "sum", about: { counts: ASSY_NAME[a] } })),
  { id: "oldest_due", header: "Oldest due", width: 120, value: (r) => r.oldest_due ?? "—" },
];
const ROWS: Column<BacklogRow & { at: number }>[] = [
  ...LINE, ASSEMBLY,
  { id: "open_units", header: "Open units", kind: "number", width: 110, value: (r) => r.open_units, total: "sum" },
  { id: "cut_pcs", header: "Cut already (pcs)", kind: "number", width: 150, value: (r) => r.cut_pcs ?? 0, about: { counts: "Pieces of these units cut already (the cutting papers, an older plan's nesting): the next plan leaves them out" } },
  { id: "due", header: "Due", width: 115, value: (r) => r.due ?? "—" },
  { id: "plan_id", header: "From plan", width: 170, value: (r) => r.plan_id },
];

/** Backlog (Beda 03-12, rolling carry-over): the units an accepted plan did not really cut (its actual cuts, entered on the plan)
 *  stay open, and the next plan takes them first. Read only here. */
export function Backlog({ backlog: b }: { backlog: Loaded<Data> }) {
  const [open, setOpen] = useState(false);
  const d = b.data, sum = unitsTotal(d?.total);
  return (
    <Section title="Backlog" note="Cut before anything new">
      {b.error && !d ? <Unread what="The backlog" of={b} />
        : !d ? <Loading rows={2} label="Reading the backlog" />
        : !d.plans.length && !sum ? <p className="hd-muted">None: every accepted plan was cut in full, by its actual cuts.</p>
        : (
          <div className="hd-stack">
            <p><b>{num(sum)}</b> open units of accepted plans <span className="hd-muted">{unitsText(d.total)}{d.cut_pcs ? ` · ${num(d.cut_pcs)} pieces cut already` : ""}</span></p>
            <div><Button icon={<Undo2 />} onClick={() => setOpen(true)}>See them</Button></div>
            <Drawer open={open} onClose={() => setOpen(false)} title="Backlog"><Body d={d} /></Drawer>
          </div>
        )}
    </Section>
  );
}

function Body({ d }: { d: Data }) {
  const plans = useTable(), table = useTable();
  const rows = useMemo(() => numbered(d.rows), [d.rows]);
  const find = useFind(rows, ROWS, "Search the open rows");
  return (
    <>
      <p className="hd-muted">Open units of accepted plans (planned less what was actually cut). The next plan takes them first.</p>
      <Figures label="Backlog units of each assembly">{ASSY.map((a) => <Figure key={a} value={num(d.total[a] ?? 0)} label={`${a}, ${ASSY_NAME[a].toLowerCase()}`} />)}</Figures>
      <DataTable {...plans} label="Backlog of each plan" noun={{ one: "plan", other: "plans" }} rows={d.plans} columns={PLANS} rowKey={(r) => r.plan_id} phone="cards" />
      {rows.length > 0 && <Section level={3} title="Open rows"><DataTable {...table} label="Backlog rows" noun={{ one: "row", other: "rows" }} rows={find.rows} columns={ROWS} rowKey={(r) => String(r.at)} pageSize={50} phone="cards" toolbar={find.box} onExport={exportAs("backlog", ROWS)} /></Section>}
    </>
  );
}
