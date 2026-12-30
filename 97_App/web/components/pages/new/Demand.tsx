"use client";

import { useMemo, useRef, useState } from "react";
import { FileSpreadsheet, Table2, Upload } from "lucide-react";
import { Button, Figure, Figures, IconButton, Loading, Section, Status, type Column } from "hadi-ui";
import { api, ASSY, type DemandPreview, type DemandRow } from "@/lib/api";
import { num, numbered } from "@/lib/format";
import { ASSYS } from "@/lib/manual";
import { fileName } from "@/lib/newPlan";
import { ASSY_NAME } from "@/lib/plan";
import { changed, type Loaded } from "@/lib/useApi";
import { useToast } from "@/components/Toast";
import { Drawer, useTable, Table } from "../bits";
import { DeletePlan } from "../DeletePlan";

/** A button that takes a file (Excel, unless `accept` says other ones) and sends it at once; `icon`: the sign alone, its words as its
 *  name. `say`: a note when it went through or failed; false where the page says both itself. */
export function UploadButton({ label, main, icon, onFile, onFiles, accept = ".xlsx,.xlsm", say = true, disabled }: {
  label: string; main?: boolean; icon?: boolean; onFile: (f: File) => Promise<unknown>; accept?: string; say?: boolean; disabled?: boolean;
  /** several files may be picked: two or more go here together */ onFiles?: (f: File[]) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const send = async (f: File) => {
    setBusy(true);
    try { await onFile(f); if (say) toast(`${f.name} uploaded`); } catch (e) { if (say) toast((e as Error).message, true); }
    setBusy(false);
  };
  const open = () => input.current?.click();
  return (
    <>
      {icon ? <IconButton label={label} icon={<Upload />} busy={busy} disabled={disabled} onClick={open} />
        : <Button variant={main ? "main" : undefined} icon={main ? <Upload /> : <FileSpreadsheet />} busy={busy} disabled={disabled} onClick={open}>{label}</Button>}
      <input ref={input} type="file" accept={accept} hidden multiple={!!onFiles} aria-label={label} onChange={(e) => { const all = [...(e.target.files ?? [])]; if (all.length > 1) onFiles?.(all); else if (all[0]) void send(all[0]); e.target.value = ""; }} />
    </>
  );
}

/** The demand file that is picked: its figures, its rows in a window, and its delete. */
export function Demand({ id, preview, onDeleted }: { id: string; preview: Loaded<DemandPreview>; onDeleted: () => void }) {
  const [rows, setRows] = useState(false);
  const p = preview.data;
  if (!id) return <Section title="Demand file"><p className="hd-muted">Pick a week first.</p></Section>;
  return (
    <Section title="Demand file">
      <div className="hd-stack">
        {!p ? (preview.error ? <p className="hd-muted">It could not be read.</p> : <Loading rows={2} label="Reading the demand file" />) : p.rows && (
          <>
            <p><b>{num(p.rows.filter((r) => r.sets).length)}</b> models, <b>{num(p.total_sets ?? 0)}</b> open sets{p.ok ? ". The file is ready for planning." : ""} <span className="hd-muted">{ASSY.map((a) => `${a} ${num(p.totals?.[a] ?? 0)}`).join(" · ")}</span></p>
            <Drawer open={rows} onClose={() => setRows(false)} title={`Demand file: ${fileName(id)}`}><Rows p={p} rows={p.rows} /></Drawer>
          </>
        )}
        <div className="hd-row">
          {p?.rows && <Button icon={<Table2 />} onClick={() => setRows(true)}>See its {p.rows.length} rows</Button>}
          <DeletePlan thing="file" word what={fileName(id)} detail="The uploaded demand file (and any identical copies of it)." onDelete={() => api.deleteUpload("demand", id)} onDone={() => { changed("demand"); onDeleted(); }} />
        </div>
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
      cell: (r) => <span title={r.in_library ? r.status : undefined}><Status tone={!r.in_library ? "danger" : r.status.startsWith("COMPLETE") ? "success" : "warning"}>{r.in_library ? r.status || "—" : "Not in library"}</Status></span> },
  ];
  return (
    <>
      <Figures label="Demand file summary">
        <Figure value={num(rows.filter((r) => r.sets).length)} label="Models" />
        <Figure value={num(p.total_sets ?? 0)} label="Open sets" />
        {ASSY.map((a) => <Figure key={a} value={num(p.totals?.[a] ?? 0)} label={`${a}, ${ASSY_NAME[a].toLowerCase()}`} />)}
      </Figures>
      <Table {...table} label="Demand file" noun={{ one: "row", other: "rows" }} rows={all} columns={columns} rowKey={(r) => String(r.at)} rowTone={(r) => (r.in_library ? undefined : "danger")} phone="cards" />
    </>
  );
}
