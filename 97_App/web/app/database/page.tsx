"use client";

import { useMemo, useState } from "react";
import { CircleCheck, Database, FileClock, FileInput, FileSpreadsheet, FileWarning, HardDrive, Loader2, ScrollText, Table2, Upload } from "lucide-react";
import { api, type AuditRow, type DbState, type DbSyncResult, type DbTableState } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { stamp } from "@/lib/format";
import { Badge, type BadgeTone } from "@/components/Badge";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { Modal } from "@/components/Modal";
import { Alert, Field, Kpi, KpiStrip, Ltr, PageTitle, SectionCard } from "@/components/primitives";
import { useToast } from "@/components/Toast";

const OUTSIDE = { label: "Edited outside the database", tone: "warning", hint: "The CSV copy was changed outside the app. Nothing is imported automatically: choose what to keep." } as const;
const STATE: Record<DbState, { label: string; tone: BadgeTone; hint: string }> = {
  unchanged: { label: "Up to date", tone: "success", hint: "The CSV copy matches the database" },
  db_changed: { label: "Export pending", tone: "info", hint: "The database has changes; Publish CSV copies writes them to the file" },
  csv_changed: OUTSIDE,
  conflict: OUTSIDE,
  outside_edit: OUTSIDE,
  csv_missing: { label: "CSV copy missing", tone: "warning", hint: "The file was deleted or moved; Publish CSV copies regenerates it" },
  missing: { label: "Not loaded", tone: "warning", hint: "No file and no data in the database" },
};
const isOutside = (s: DbState) => s === "csv_changed" || s === "conflict" || s === "outside_edit";

/** UTC "2026-12-02T12:17:40Z" -> local "02-Dec 14:17" */
const utc = (s: string | null | undefined) => (s ? stamp(new Date(s).toISOString()) : "—");

export default function DatabasePage() {
  const toast = useToast();
  const st = useApi("db", api.dbStatus);
  const [auditTable, setAuditTable] = useState("");
  const audit = useApi(`audit:${auditTable}`, () => api.dbAudit(auditTable || undefined, 200));
  const [syncing, setSyncing] = useState(false);
  const [lastSync, setLastSync] = useState<DbSyncResult | null>(null);
  const [ask, setAsk] = useState<{ table: DbTableState; keep: "csv" | "db" } | null>(null);
  const [resolving, setResolving] = useState(false);
  const [detail, setDetail] = useState<AuditRow | null>(null);

  const rows = useMemo(() => st.data?.status ?? [], [st.data]);
  const conflicts = rows.filter((r) => isOutside(r.state));
  const pending = rows.filter((r) => r.state === "db_changed" || r.state === "csv_missing");
  const missing = rows.filter((r) => r.state === "csv_missing" || r.state === "missing");
  const sync = lastSync ?? st.data?.last_sync ?? null;

  const doSync = async () => {
    setSyncing(true);
    try {
      const r = await api.dbSync();
      setLastSync(r);
      toast(r.conflicts.length ? `CSV copies published; ${r.conflicts.length} file(s) were edited outside the database and need a decision` : "CSV copies published", r.conflicts.length > 0 || r.errors.length > 0);
      st.reload(); audit.reload();
    } catch (e) { toast((e as Error).message, true); }
    setSyncing(false);
  };
  const doResolve = async () => {
    if (!ask) return;
    setResolving(true);
    try {
      await api.dbResolve(ask.table.table, ask.keep);
      toast(ask.keep === "csv" ? `${ask.table.table}: the edited file was taken into the database` : `${ask.table.table}: the file was restored from the database`);
      setAsk(null);
      st.reload(); audit.reload();
    } catch (e) { toast((e as Error).message, true); }
    setResolving(false);
  };

  const cols: Col<DbTableState>[] = [
    { key: "table", label: "Table", className: "code font-semibold" },
    { key: "csv_path", label: "CSV copy", start: true, render: (r) => <Ltr className="text-muted">{r.csv_path}</Ltr> },
    { key: "rows", label: "Rows", num: true },
    { key: "state", label: "State", value: (r) => STATE[r.state]?.label ?? r.state, render: (r) => <Badge tone={STATE[r.state]?.tone ?? "neutral"} title={STATE[r.state]?.hint}>{STATE[r.state]?.label ?? r.state}</Badge> },
    { key: "db_changes", label: "Database edits", num: true, render: (r) => (r.db_changes ? <b className="tabnum text-info-fg">{r.db_changes}</b> : <span className="cell-dim">0</span>) },
    { key: "last_import_ts", label: "Last import", render: (r) => <span className="tabnum">{utc(r.last_import_ts)}</span> },
    { key: "last_export_ts", label: "Last export", render: (r) => <span className="tabnum">{utc(r.last_export_ts)}</span> },
  ];
  const auditCols: Col<AuditRow>[] = [
    { key: "id", label: "#", num: true },
    { key: "ts", label: "Time", render: (r) => <span className="tabnum">{utc(r.ts)}</span> },
    { key: "actor", label: "Actor" },
    { key: "table_name", label: "Table", className: "code" },
    { key: "row_key", label: "Row", className: "code" },
    { key: "op", label: "Op", render: (r) => <Badge tone={r.op === "delete" ? "danger" : r.op === "insert" ? "success" : "info"}>{r.op}</Badge> },
    { key: "source", label: "Source" },
    { key: "note", label: "Note", start: true },
  ];

  return (
    <div className="page space-y-3 sm:space-y-4">
      <PageTitle title="Database" sub="The database is the only store of the library. The CSV files are generated, read-only copies for the build scripts. Every change is in the change log."
        actions={<button type="button" className="btn btn-primary" onClick={doSync} disabled={syncing || !st.data} title="Write the tables changed in the database to their CSV copies">{syncing ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <Upload size={15} aria-hidden />}Publish CSV copies</button>} />

      {st.error ? <ErrorState detail={st.error} onRetry={st.reload} /> : !st.data ? <div className="skel h-24" /> : (
        <KpiStrip label="Database status">
          <Kpi icon={Table2} label="Tables" value={rows.length} />
          <Kpi icon={FileSpreadsheet} label="Rows" value={rows.reduce((s, r) => s + (r.rows || 0), 0)} />
          <Kpi icon={FileWarning} label="Edited outside" value={conflicts.length} tone={conflicts.length ? "text-warn-fg" : "text-ok-fg"} sub={conflicts.length ? "Needs your decision" : "None"} />
          <Kpi icon={Upload} label="Export pending" value={pending.length} />
          <Kpi icon={HardDrive} label="File" value={<span className="text-sm font-semibold"><Ltr>{st.data.path.split(/[\\/]/).slice(-2).join("\\")}</Ltr></span>} sub={<Ltr>{st.data.path}</Ltr>} />
        </KpiStrip>
      )}

      {conflicts.length > 0 && (
        <section className="section-card border-2! border-[color-mix(in_srgb,var(--warn-fg)_45%,transparent)]!" aria-labelledby="conf-h">
          <header className="sc-head">
            <h3 id="conf-h" className="sc-title text-warn-fg!">{conflicts.length} CSV cop{conflicts.length === 1 ? "y" : "ies"} edited outside the database</h3>
            <p className="sc-desc">Changed outside the app. Nothing is imported automatically: pick what to keep for each table.</p>
          </header>
          <ul className="sc-body space-y-2">
            {conflicts.map((c) => (
              <li key={c.table} className="rounded-md border bg-surface px-3 py-2 flex flex-wrap items-center gap-2">
                <div className="min-w-0 grow basis-[18rem]">
                  <div className="font-bold code">{c.table}</div>
                  <div className="text-xs text-muted"><Ltr>{c.csv_path}</Ltr> · <span className="tabnum">{c.rows}</span> rows · <span className="tabnum">{c.db_changes}</span> database edits not yet published</div>
                </div>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setAsk({ table: c, keep: "db" })} title="Back up the edited file, then regenerate it from the database"><Database size={15} aria-hidden />Keep database (restore the file)</button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setAsk({ table: c, keep: "csv" })} title="Import the edited file into the database once; every row change is logged"><FileInput size={15} aria-hidden />Take the file into the database</button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {st.data && conflicts.length === 0 && <Alert tone="ok">No CSV copy was edited outside the database. {missing.length ? `${missing.length} table(s) have no CSV copy.` : "All tables are fine."}</Alert>}

      {sync && (
        <SectionCard icon={CircleCheck} tone={1} title={lastSync ? "Result of this publish" : "Last publish (at app start)"}>
          <div className="flex flex-wrap gap-2 text-sm">
            <Badge tone="info">CSV copies written <b className="tabnum">{sync.exported.length}</b></Badge>
            <Badge tone="success">Up to date <b className="tabnum">{sync.unchanged.length}</b></Badge>
            {sync.imported.length > 0 && <Badge tone="info">Loaded into the database <b className="tabnum">{sync.imported.length}</b></Badge>}
            <Badge tone={sync.missing.length ? "warning" : "neutral"}>Not loaded <b className="tabnum">{sync.missing.length}</b></Badge>
            <Badge tone={sync.conflicts.length ? "warning" : "neutral"}>Edited outside <b className="tabnum">{sync.conflicts.length}</b></Badge>
            <Badge tone={sync.errors.length ? "danger" : "neutral"}>Errors <b className="tabnum">{sync.errors.length}</b></Badge>
          </div>
          {sync.imported.length + sync.exported.length > 0 && (
            <ul className="mt-3 text-xs grid gap-x-6 gap-y-1 grid-cols-[repeat(auto-fill,minmax(15rem,1fr))] max-h-48 overflow-auto" dir="ltr">
              {sync.imported.map((i) => <li key={"i" + i.table}><b className="code">{i.table}</b> loaded into the database · +{i.inserted ?? 0} ~{i.updated ?? 0} −{i.deleted ?? 0}</li>)}
              {sync.exported.map((i) => <li key={"e" + i.table}><b className="code">{i.table}</b> CSV copy written</li>)}
            </ul>
          )}
          {sync.errors.map((e) => <Alert key={e.table} tone="bad" className="mt-2"><b className="code">{e.table}</b>: <Ltr>{e.error}</Ltr></Alert>)}
        </SectionCard>
      )}

      <SectionCard icon={Table2} tone={2} title="Tables" description="Each table: row count and the state of its CSV copy" padded={false}>
        <div className="px-4 pb-4 md:px-5 md:pb-5">
          {st.error ? null : !st.data ? <TableSkeleton rows={8} cols={7} /> : (
            <DataGrid cards rows={rows} columns={cols} rowKey={(r) => r.table} exportName="db_tables" maxHeight="480px" label="Database tables"
              rowClass={(r) => (isOutside(r.state) ? "!bg-[color-mix(in_srgb,var(--warn-bg)_55%,transparent)]" : "")} onRowClick={(r) => setAuditTable(r.table)} />
          )}
          <p className="text-xs text-muted mt-2">Click a table to see its change history below.</p>
        </div>
      </SectionCard>

      <SectionCard icon={ScrollText} tone={5} title="Change history" description="The last 200 changes. Click a row to see before and after." padded={false}
        end={
          <Field label="Table" htmlFor="aud-t" className="flex-row! items-center gap-2!">
            <select id="aud-t" className="ctl ltr" value={auditTable} onChange={(e) => setAuditTable(e.target.value)}>
              <option value="">All</option>
              {rows.map((r) => <option key={r.table} value={r.table}>{r.table}</option>)}
            </select>
          </Field>
        }>
        <div className="px-4 pb-4 md:px-5 md:pb-5">
          {audit.error ? <ErrorState detail={audit.error} onRetry={audit.reload} /> : !audit.data ? <TableSkeleton rows={6} cols={8} /> : (
            <DataGrid cards rows={audit.data} columns={auditCols} rowKey={(r) => String(r.id)} exportName={`audit_${auditTable || "all"}`} maxHeight="480px" dense label="Change history"
              onRowClick={setDetail} emptyTitle="No changes" />
          )}
        </div>
      </SectionCard>

      {ask && (
        <Modal title={ask.keep === "csv" ? "Take the file into the database?" : "Keep database (restore the file)?"} sub={<Ltr>{ask.table.table} · {ask.table.csv_path}</Ltr>} icon={FileWarning} onClose={() => !resolving && setAsk(null)} width="max-w-lg"
          footer={<>
            <button type="button" className="btn btn-secondary" onClick={() => setAsk(null)} disabled={resolving}>Cancel</button>
            <button type="button" className="btn btn-danger" onClick={doResolve} disabled={resolving}>{resolving && <Loader2 size={15} className="animate-spin" aria-hidden />}{ask.keep === "csv" ? "Yes, take the file in" : "Yes, restore the file"}</button>
          </>}>
          {ask.keep === "csv" ? (
            <p className="text-sm leading-relaxed">A one-time import: the edited file <Ltr>{ask.table.csv_path}</Ltr> replaces this table in the database, and every row change is recorded in the change log.{ask.table.db_changes > 0 && <> The <b className="tabnum">{ask.table.db_changes}</b> unpublished database edit(s) are replaced, but stay recorded in the change history.</>}</p>
          ) : (
            <p className="text-sm leading-relaxed">The edited file <Ltr>{ask.table.csv_path}</Ltr> is first copied to <Ltr>98_Backup</Ltr>, then regenerated from the database. The outside edits are removed from the file (they stay in the backup copy); the database does not change.</p>
          )}
        </Modal>
      )}
      {detail && (
        <Modal title={<span className="inline-flex items-center gap-2">Change <Ltr>#{detail.id}</Ltr> <Badge tone="info">{detail.op}</Badge></span>} sub={<Ltr>{detail.table_name} · {detail.row_key} · {utc(detail.ts)} · {detail.actor} · {detail.source}</Ltr>} icon={FileClock} onClose={() => setDetail(null)} width="max-w-4xl">
          <JsonDiff before={detail.before_json} after={detail.after_json} />
          {detail.note && <p className="text-sm text-muted mt-3">{detail.note}</p>}
        </Modal>
      )}
    </div>
  );
}

function parse(s: string | null): Record<string, unknown> | null {
  if (!s) return null;
  try { return JSON.parse(s) as Record<string, unknown>; } catch { return { value: s }; }
}

/** Before / after, field by field, the changed fields marked. */
function JsonDiff({ before, after }: { before: string | null; after: string | null }) {
  const b = parse(before), a = parse(after);
  const keys = [...new Set([...Object.keys(b ?? {}), ...Object.keys(a ?? {})])];
  const show = (v: unknown) => (v === undefined ? "" : v === null ? "null" : String(v));
  return (
    <div className="border rounded-lg overflow-auto max-h-[60vh]" dir="ltr">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-surface-2"><tr><th className="text-left! px-3 py-2">Field</th><th className="text-left! px-3 py-2">Before</th><th className="text-left! px-3 py-2">After</th></tr></thead>
        <tbody>
          {keys.map((k) => {
            const bv = show(b?.[k]), av = show(a?.[k]);
            const changed = b && a && bv !== av;
            return (
              <tr key={k} className={changed ? "bg-[color-mix(in_srgb,var(--warn-bg)_70%,transparent)]" : ""}>
                <td className="code px-3 py-1.5 text-left! font-semibold align-top">{k}</td>
                <td className="px-3 py-1.5 text-left! align-top break-all">{b ? bv : <span className="cell-dim">—</span>}</td>
                <td className="px-3 py-1.5 text-left! align-top break-all">{a ? av : <span className="cell-dim">—</span>}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
