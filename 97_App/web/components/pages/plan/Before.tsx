"use client";

import { useState } from "react";
import { Button, DataTable, Section, Status, type Column } from "hadi-ui";
import { api, type BacklogConflict, type BalanceTrimmed, type CutAlreadyRow } from "@/lib/api";
import { num } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useToast } from "@/components/Toast";

// What a plan's reader must see before accepting or cutting: it stands above every tab.

const numbered = <T,>(rows: T[]) => rows.map((r, at) => ({ ...r, at }));
type At<T> = T & { at: number };
const by = (r: { at: number }) => String(r.at);
const LINE = [
  { id: "model", header: "Model", pinned: true, width: 150, value: (r: { model: string }) => r.model, cell: (r: { model: string }) => <b>{r.model}</b> },
  { id: "so", header: "SO", width: 100, value: (r: { so: string }) => r.so },
  { id: "mo", header: "MO", width: 135, value: (r: { mo: string }) => r.mo },
  { id: "assy", header: "Assembly", width: 100, value: (r: { assy: string }) => r.assy },
  { id: "plan_id", header: "From plan", width: 150, value: (r: { plan_id: string }) => r.plan_id || null },
];

/** The engine's conflict rows, both values side by side, with Beda's choice per row (nothing is settled silently). */
export function Conflicts({ path }: { path: string }) {
  const c = useApi(`blc:${path}`, () => api.backlogConflicts(path));
  const toast = useToast();
  const [chosen, setChosen] = useState<Record<number, "workbook" | "backlog">>({});
  const [busy, setBusy] = useState<number | null>(null);
  if (c.error || !c.data || c.data.length === 0) return null;
  const rows = numbered(c.data), open = rows.filter((r) => !chosen[r.at]).length;
  const choose = async (r: At<BacklogConflict>, keep: "workbook" | "backlog") => {
    setBusy(r.at);
    try {
      await api.resolveBacklog({ plan_id: r.plan_id, model: r.model, so: r.so, mo: r.mo, assy: r.assy, keep });
      setChosen((x) => ({ ...x, [r.at]: keep }));
      toast(keep === "workbook" ? "Recorded: the workbook value is right" : "Recorded: the backlog units stay open");
    } catch (e) { toast((e as Error).message, true); }
    setBusy(null);
  };
  const columns: Column<At<BacklogConflict>>[] = [
    ...LINE,
    { id: "workbook_units", header: "Workbook units", kind: "number", width: 125, value: (r) => Number(r.workbook_units) },
    { id: "backlog_units", header: "Backlog units", kind: "number", width: 120, value: (r) => Number(r.backlog_units) },
    { id: "note", header: "Note", width: 200, value: (r) => r.note },
    { id: "keep", header: "Which is right?", width: 200, value: (r) => chosen[r.at] ?? "",
      cell: (r) => (chosen[r.at] ? <Status tone="success">{chosen[r.at] === "workbook" ? "Workbook" : "Backlog"}</Status> : (
        <span className="hd-row">
          <Button disabled={busy !== null} onClick={() => choose(r, "workbook")} title="The workbook value is right: close the backlog row">Workbook</Button>
          <Button disabled={busy !== null} onClick={() => choose(r, "backlog")} title="Keep the backlog units open: the next plan takes them again">Backlog</Button>
        </span>
      )) },
  ];
  return (
    <Section title={open ? `${open} backlog conflict${open > 1 ? "s" : ""} to decide` : "Backlog conflicts, all decided"} note="The weekly workbook and the backlog give different units. The build used the workbook value; choose which one is right.">
      <DataTable label="Backlog conflicts" noun={{ one: "row", other: "rows" }} rows={rows} columns={columns} rowKey={by} rowTone={(r) => (chosen[r.at] ? undefined : "warning")} phone="cards" zoom={false} pageSize={25} />
    </Section>
  );
}

const TRIMMED: Column<At<BalanceTrimmed>>[] = [
  ...LINE,
  { id: "file_balance", header: "Workbook balance", kind: "number", width: 150, value: (r) => Number(r.file_balance) },
  { id: "used", header: "Planned (still open)", kind: "number", width: 160, value: (r) => Number(r.used) },
  { id: "left", header: "Not planned", kind: "number", width: 120, value: (r) => Number(r.file_balance) - Number(r.used), total: "sum" },
];
/** D186: balances of the next week's file larger than the app's open units (cut after the file was issued): the build planned the
 *  smaller. Information only, nothing to choose. */
export function Trimmed({ path }: { path: string }) {
  const t = useApi(`blt:${path}`, () => api.balanceTrimmed(path));
  if (t.error || !t.data || t.data.length === 0) return null;
  return (
    <Section title={t.data.length === 1 ? "One balance cut down" : `${t.data.length} balances cut down`} note="The weekly workbook's balance was larger than the units still open (cut after the workbook was issued). The build planned the smaller.">
      <DataTable label="Balances cut down" noun={{ one: "balance", other: "balances" }} rows={numbered(t.data)} columns={TRIMMED} rowKey={by} phone="cards" zoom={false} pageSize={10} />
    </Section>
  );
}

const CUT: Column<At<CutAlreadyRow>>[] = [
  { id: "day", header: "Day", pinned: true, width: 120, value: (r) => r.day },
  { id: "model", header: "Model", width: 150, value: (r) => r.model, cell: (r) => <b>{r.model}</b> },
  { id: "mo", header: "MO", width: 150, value: (r) => r.mo },
  { id: "assy", header: "Assembly", width: 90, value: (r) => r.assy },
  { id: "part_id", header: "Part", width: 260, value: (r) => r.part_id },
  { id: "kind", header: "Cut on", width: 130, value: (r) => (r.kind === "profile" ? "Hegstar / saw" : "Laser") },
  { id: "qty", header: "Pieces", kind: "number", width: 100, value: (r) => Number(r.qty), total: "sum" },
  { id: "source_plan", header: "From plan", width: 170, value: (r) => r.source_plan || null },
];
/** ADR 0071 (#463): the pieces this plan does not cut because they are cut already: recorded on the cutting papers beyond the
 *  order's complete units, or cut ahead by an older plan's nesting. Information only. */
export function CutAlready({ rows }: { rows?: CutAlreadyRow[] }) {
  if (!rows || rows.length === 0) return null;
  return (
    <Section title={`${num(rows.reduce((a, r) => a + Number(r.qty), 0))} pieces are cut already`} note="Pieces of these orders cut before this plan: recorded on the cutting papers beyond the complete units, or cut ahead by an older plan's nesting. The plan leaves them out, so a row's quantity is what is left to cut.">
      <DataTable label="Pieces cut already" noun={{ one: "row", other: "rows" }} rows={numbered(rows)} columns={CUT} rowKey={by} phone="cards" zoom={false} pageSize={10} />
    </Section>
  );
}
