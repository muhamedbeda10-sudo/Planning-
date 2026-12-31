"use client";

import { Loading, type Column } from "hadi-ui";
import { ASSY, type Assy, type DemandPreview, type OrderLine } from "@/lib/api";
import { isoDay, num, numbered } from "@/lib/format";
import { leftOutRows } from "@/lib/newPlan";
import { ASSY_NAME } from "@/lib/plan";
import { type Loaded } from "@/lib/useApi";
import { LINE, useTable, Table } from "../bits";
import { BigFigure, Part, PartSign, type PartDrawing } from "../PartSign";
import { Weeks } from "./Weeks";

type Row = OrderLine & { at: number };
const DRAWN: Record<Assy, PartDrawing> = { TN: "tank", CB: "cable", TC: "cover", CF: "core" };
const COLUMNS: Column<Row>[] = [
  ...LINE,
  ...ASSY.map((a): Column<Row> => ({ id: a, header: a, kind: "number", width: 84, sign: <PartSign of={DRAWN[a]} size={30} />, value: (r) => r.units[a], paleZero: true, total: "sum", about: { counts: ASSY_NAME[a] } })),
  { id: "oven", header: "Oven days", width: 220, value: (r) => r.oven_days.map(isoDay).join(", ") || null },
  { id: "balance", header: "Earlier week", width: 120, value: (r) => (r.balance ? "Balance" : null) },
];

/** Before a plan is built: what the demand file holds (F1), read from the workbook alone in a second; its order lines
 *  under it. What is still missing stands above, with what stops the build. */
export function AtFirst({ id, preview, onPick }: { id: string; preview: Loaded<DemandPreview>; onPick: (id: string) => void }) {
  const table = useTable(), p = preview.data;
  if (!id) return <Weeks onPick={onPick} />;
  if (preview.loading && !p) return <Loading rows={6} label="Reading the demand file" />;
  if (!p?.rows) return null;      // why is said above, with what stops the build
  const lines = p.lines ?? [], out = leftOutRows(p).length;
  return (
    <>
      <ul className="pg-bigs" aria-label="What the demand file holds">
        <BigFigure label="Open sets" value={num(p.total_sets ?? 0)} />
        <BigFigure hue={1} label="Models" value={num(p.rows.filter((r) => r.sets).length)} />
        <BigFigure hue={4} label="Order lines" value={num(lines.length)} />
        <BigFigure hue={3} label="Left out" value={num(out)} tone={out ? "warning" : undefined} />
      </ul>
      {lines.length > 0 && (
        <Part sign="transformer" title="Order lines" note="What the file asks for">
          <Table {...table} label="Order lines of the demand" noun={{ one: "line", other: "lines" }} rows={numbered(lines)} columns={COLUMNS} rowKey={(r) => String(r.at)} phone="cards" pageSize={25} />
        </Part>
      )}
    </>
  );
}
