"use client";

import { DataTable, Empty, Figure, Figures, Loading, Section, type Column } from "hadi-ui";
import { ASSY, type DemandPreview, type OrderLine } from "@/lib/api";
import { isoDay, num, numbered } from "@/lib/format";
import { ASSY_NAME } from "@/lib/plan";
import type { Loaded } from "@/lib/useApi";
import { LINE, useTable } from "../bits";

type Row = OrderLine & { at: number };
const COLUMNS: Column<Row>[] = [
  ...LINE,
  ...ASSY.map((a): Column<Row> => ({ id: a, header: a, kind: "number", width: 66, value: (r) => r.units[a], paleZero: true, total: "sum", about: { counts: ASSY_NAME[a] } })),
  { id: "oven", header: "Oven days", width: 220, value: (r) => r.oven_days.map(isoDay).join(", ") || null },
  { id: "balance", header: "Earlier week", width: 120, value: (r) => (r.balance ? "Balance" : null) },
];

/** Before a plan is built: what is still missing, and what the demand file holds (F1). It is read from the workbook alone, in a
 *  second, and changes with the file and the week sheet; the days are the build's work. */
export function AtFirst({ id, preview, missing, manual }: { id: string; preview: Loaded<DemandPreview>; missing: string[]; manual: boolean }) {
  const table = useTable(), p = preview.data;
  if (id && preview.loading && !p) return <Section title="Preview"><Loading rows={6} label="Reading the demand file" /></Section>;
  const lines = p?.lines ?? [], w = p?.weekly, out = w ? w.undated.length + w.not_in_library.length : (p?.rows ?? []).filter((r) => !r.in_library).length;
  const next = missing.length ? null : manual ? "Its preview is built from the days above, with “Build the preview from this plan”." : "Press Build: it places them on the days, about a minute or more.";
  if (!p?.rows) return <Section title="Preview"><Empty title="The plan stands here once the inputs are complete">{missing.map((m) => <span key={m} className="pg-line">{m}</span>)}</Empty></Section>;
  return (
    <Section title="What the demand holds" note={next ?? undefined}>
      <div className="hd-stack">
        {missing.length > 0 && <Empty title="The plan is built once the inputs are complete">{missing.map((m) => <span key={m} className="pg-line">{m}</span>)}</Empty>}
        <Figures label="What the demand file holds">
          <Figure value={num(lines.length)} label="Order lines" />
          <Figure value={num(p.rows.filter((r) => r.sets).length)} label="Models" />
          <Figure value={num(p.total_sets ?? 0)} label="Open sets" />
          <Figure value={num(out)} label="Rows left out" tone={out ? "warning" : undefined} note={out ? "Named above" : undefined} />
        </Figures>
        {lines.length > 0 && <DataTable {...table} label="Order lines of the demand" noun={{ one: "line", other: "lines" }} rows={numbered(lines)} columns={COLUMNS} rowKey={(r) => String(r.at)} phone="cards" pageSize={25} />}
      </div>
    </Section>
  );
}
