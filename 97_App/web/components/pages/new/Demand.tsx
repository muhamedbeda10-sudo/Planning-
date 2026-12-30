"use client";

import { useMemo, useRef, useState } from "react";
import { FileSpreadsheet, Table2, Upload } from "lucide-react";
import { Button, Combobox, DataTable, Failed, Field, Figure, Figures, Loading, Notice, Section, Select, Status, type Column } from "hadi-ui";
import { api, ASSY, type DemandPreview, type DemandRow } from "@/lib/api";
import { bytes, num, numbered } from "@/lib/format";
import { ASSYS } from "@/lib/manual";
import { ASSY_NAME } from "@/lib/plan";
import { changed, useApi, type Loaded } from "@/lib/useApi";
import { useToast } from "@/components/Toast";
import { Drawer, Unread, useTable } from "../bits";
import { DeletePlan } from "../DeletePlan";

/** A button that takes a file (Excel, unless `accept` says other ones) and sends it at once. `say`: a note when it went through or
 *  failed; false where the page says both itself. */
export function UploadButton({ label, main, onFile, accept = ".xlsx,.xlsm", say = true, disabled }: {
  label: string; main?: boolean; onFile: (f: File) => Promise<unknown>; accept?: string; say?: boolean; disabled?: boolean;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const send = async (f: File) => {
    setBusy(true);
    try { await onFile(f); if (say) toast(`${f.name} uploaded`); } catch (e) { if (say) toast((e as Error).message, true); }
    setBusy(false);
  };
  return (
    <>
      <Button variant={main ? "main" : undefined} icon={main ? <Upload /> : <FileSpreadsheet />} busy={busy} disabled={disabled} onClick={() => input.current?.click()}>{label}</Button>
      <input ref={input} type="file" accept={accept} hidden aria-label={label} onChange={(e) => { const f = e.target.files?.[0]; if (f) void send(f); e.target.value = ""; }} />
    </>
  );
}

export const received = (f: { received: string; copies?: number }) => `${f.received.replace("_", " ")}${(f.copies ?? 1) > 1 ? ` · uploaded ${f.copies} times` : ""}`;
export const fileName = (id: string) => id.split("__").pop()!;

/** The demand file, its week sheet, and what it says: what is wrong in it, its figures, and its rows in a window.
 *  Its warnings stand beside it, over the preview, where there is room for them. */
export function Demand({ id, onPick, sheet, onSheet, preview }: { id: string; onPick: (id: string) => void; sheet: string; onSheet: (s: string) => void; preview: Loaded<DemandPreview> }) {
  const list = useApi("demand", api.demand);
  const [rows, setRows] = useState(false);
  const files = list.data ?? [], p = preview.data;
  return (
    <Section title="Demand file">
      <div className="hd-stack">
        {list.error && <Unread what="The files" of={list} />}
        <div className="hd-row">
          <UploadButton main={!id} label="Upload Excel file" onFile={async (f) => { const r = await api.uploadDemand(f); changed("demand"); onPick(r.id); }} />
          {id && <DeletePlan thing="file" what={fileName(id)} detail="The uploaded demand file (and any identical copies of it)." onDelete={() => api.deleteUpload("demand", id)} onDone={() => { onPick(""); changed("demand"); }} />}
        </div>
        <Field label="Or a file uploaded before" hint={id ? undefined : "Excel with the models, SO and TN / CB / TC / CF quantities, or the weekly plan workbook (WEEK-nn sheet)"}>
          <Combobox label="Demand file" placeholder={!list.data ? "Reading the files" : files.length ? "Pick a file" : "No files yet"} disabled={!files.length} value={id || null} onChange={(v) => onPick(v ?? "")}
            options={files.map((d) => ({ value: d.id, label: `${d.name} · ${received(d)} · ${bytes(d.size)}` }))} />
        </Field>
        <WeekSheet id={id} preview={p} value={sheet} onChange={onSheet} />
        {!id ? null : preview.error ? <Failed title="The demand file could not be read" onRetry={preview.reload}>{preview.error}</Failed> : !p ? <Loading rows={3} label="Reading the demand file" /> : (
          <>
            {p.errors.map((e) => <Notice key={e} tone="danger">{e}</Notice>)}
            {p.rows && (
              <>
                <p><b>{num(p.rows.filter((r) => r.sets).length)}</b> models, <b>{num(p.total_sets ?? 0)}</b> open sets{p.ok ? ". The file is ready for planning." : ""} <span className="hd-muted">{ASSY.map((a) => `${a} ${num(p.totals?.[a] ?? 0)}`).join(" · ")}</span></p>
                <div><Button icon={<Table2 />} onClick={() => setRows(true)}>See its {p.rows.length} rows</Button></div>
                <Drawer open={rows} onClose={() => setRows(false)} title={`Demand file: ${fileName(id)}`}><Rows p={p} rows={p.rows} /></Drawer>
              </>
            )}
          </>
        )}
      </div>
    </Section>
  );
}

function Rows({ p, rows }: { p: DemandPreview; rows: DemandRow[] }) {
  const table = useTable();
  const all = useMemo(() => numbered(rows), [rows]);
  const columns: Column<DemandRow & { at: number }>[] = [
    { id: "model", header: "Model", pinned: true, width: 160, value: (r) => r.model, total: () => "Total", cell: (r) => (r.sets ? <b>{r.model}</b> : <span className="hd-muted">{r.model}</span>) },
    { id: "so", header: "SO", width: 120, value: (r) => r.so },
    ...(ASSYS).map((a): Column<DemandRow & { at: number }> => ({ id: a, header: a, kind: "number", width: 80, value: (r) => r[a], total: () => num(p.totals?.[a] ?? 0), about: { counts: ASSY_NAME[a] } })),
    { id: "sets", header: "Sets", kind: "number", width: 85, value: (r) => r.sets, cell: (r) => <b>{r.sets}</b>, total: () => num(p.total_sets ?? 0) },
    { id: "status", header: "Library status", width: 290, value: (r) => (r.in_library ? r.status : "Not in library"),
      cell: (r) => <Status tone={!r.in_library ? "danger" : r.status.startsWith("COMPLETE") ? "success" : "warning"}>{r.in_library ? r.status || "—" : "Not in library"}</Status> },
  ];
  return (
    <>
      <Figures label="Demand file summary">
        <Figure value={num(rows.filter((r) => r.sets).length)} label="Models" />
        <Figure value={num(p.total_sets ?? 0)} label="Open sets" />
        {ASSY.map((a) => <Figure key={a} value={num(p.totals?.[a] ?? 0)} label={`${a}, ${ASSY_NAME[a].toLowerCase()}`} />)}
      </Figures>
      <DataTable {...table} label="Demand file" noun={{ one: "row", other: "rows" }} rows={all} columns={columns} rowKey={(r) => String(r.at)} rowTone={(r) => (r.in_library ? undefined : "danger")} phone="cards" />
    </>
  );
}

/** D068: which WEEK-nn sheet of a weekly plan workbook to plan from. "" = the newest sheet (the server's default). The sheet
 *  list stays on screen while the preview of a newly picked sheet loads. */
function WeekSheet({ id, preview, value, onChange }: { id: string; preview: DemandPreview | null; value: string; onChange: (sheet: string) => void }) {
  const w = preview?.kind === "weekly_plan" ? preview.weekly : undefined;
  const [kept, setKept] = useState<{ id: string; sheets: string[]; sheet: string } | null>(null);
  const sheets = w ? (w.sheets?.length ? w.sheets : [w.sheet]) : null;
  if (w && sheets && (kept?.id !== id || kept.sheet !== w.sheet || kept.sheets.join() !== sheets.join())) setKept({ id, sheets, sheet: w.sheet });
  const shown = w && sheets ? { sheets, sheet: w.sheet } : !preview && kept?.id === id ? kept : null;
  if (!id || !shown) return null;
  return (
    <Field label="Week sheet" hint={w ? `Week ${w.week}, the newest first` : "Reading the sheet"}>
      <Select value={value || shown.sheet} onChange={(e) => onChange(e.target.value)} options={shown.sheets.map((s) => ({ value: s, label: s }))} />
    </Field>
  );
}
