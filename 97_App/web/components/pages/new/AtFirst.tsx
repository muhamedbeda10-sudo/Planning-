"use client";

import { Empty, Figure, Figures, Fold, Loading, type Column } from "hadi-ui";
import { api, ASSY, type DemandPreview, type OrderLine } from "@/lib/api";
import { isoDay, num, numbered } from "@/lib/format";
import { leftOutRows } from "@/lib/newPlan";
import { ASSY_NAME } from "@/lib/plan";
import { changed, type Loaded } from "@/lib/useApi";
import { LINE, useTable, Table } from "../bits";
import { UploadButton } from "./Demand";

type Row = OrderLine & { at: number };
const COLUMNS: Column<Row>[] = [
  ...LINE,
  ...ASSY.map((a): Column<Row> => ({ id: a, header: a, kind: "number", width: 66, value: (r) => r.units[a], paleZero: true, total: "sum", about: { counts: ASSY_NAME[a] } })),
  { id: "oven", header: "Oven days", width: 220, value: (r) => r.oven_days.map(isoDay).join(", ") || null },
  { id: "balance", header: "Earlier week", width: 120, value: (r) => (r.balance ? "Balance" : null) },
];

/** Before a plan is built: what the demand file holds (F1), read from the workbook alone in a second; its order lines are one
 *  press away. What is still missing stands above, with what stops the build. */
export function AtFirst({ id, preview, onPick }: { id: string; preview: Loaded<DemandPreview>; onPick: (id: string) => void }) {
  const table = useTable(), p = preview.data;
  if (!id) return (
    <Empty title="Pick the week, or upload its file" action={<UploadButton main label="Upload Excel file" onFile={async (f) => { const r = await api.uploadDemand(f); changed("demand"); onPick(r.id); }} />}>
      Excel with the models, SO and TN / CB / TC / CF quantities, or the weekly plan workbook (WEEK-nn sheet).
    </Empty>
  );
  if (preview.loading && !p) return <Loading rows={6} label="Reading the demand file" />;
  if (!p?.rows) return null;      // why is said above, with what stops the build
  const lines = p.lines ?? [], out = leftOutRows(p).length;
  return (
    <>
      <Figures label="What the demand file holds">
        <Figure value={num(p.total_sets ?? 0)} label="Open sets" />
        <Figure value={num(p.rows.filter((r) => r.sets).length)} label="Models" />
        <Figure value={num(lines.length)} label="Order lines" />
        <Figure value={num(out)} label="Left out" tone={out ? "warning" : undefined} />
      </Figures>
      {lines.length > 0 && (
        <Fold title="Order lines" count={lines.length}>
          <Table {...table} label="Order lines of the demand" noun={{ one: "line", other: "lines" }} rows={numbered(lines)} columns={COLUMNS} rowKey={(r) => String(r.at)} phone="cards" pageSize={25} />
        </Fold>
      )}
    </>
  );
}
