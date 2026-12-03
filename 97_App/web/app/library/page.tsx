"use client";

import { Suspense, useMemo, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Columns3, FileText, X } from "lucide-react";
import { api, type LibTable } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { columnLabel, thicknessOf } from "@/lib/libraryLabels";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { Alert, EmptyState, Ltr, PageTitle, Seg, Tabs } from "@/components/primitives";

type Row = Record<string, string>;
const isNum = (v: string) => v !== "" && Number.isFinite(Number(v));
/** A first column this short stays in view while the sheet scrolls sideways; a longer one would cover a phone. */
const PIN_MAX_CHARS = 18;
/** Thickness columns (1mm, 1.5mm … 20mm) fold into one from this many up: two side by side read fine. */
const FOLD_MIN_COLUMNS = 3;
const hasModel = (t: LibTable) => t.columns.includes("model_id");

export default function LibraryPage() {
  return <Suspense fallback={<div className="page"><TableSkeleton /></div>}><Library /></Suspense>;
}

// One flat page: the library's sections (TX, Machines, General), the tables of the open section as tabs, then the
// open table filling the window. The tables are the CSV files as they are; only their heads are worded for reading.
function Library() {
  const sp = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const tables = useApi("tables", api.tables);
  const id = sp.get("id") || "models";
  const model = sp.get("model") || "";
  const table = useApi(`table:${id}`, () => api.table(id));

  const go = (next: { id?: string; model?: string }) => {
    const p = new URLSearchParams();
    p.set("id", next.id ?? id);
    const m = next.model ?? (next.id && next.id !== id ? "" : model);
    if (m) p.set("model", m);
    router.replace(`${pathname}?${p.toString()}`, { scroll: false });
  };

  const list = tables.data ?? [];
  const info = list.find((t) => t.id === id);
  const sections = [...new Set(list.map((x) => x.group))];
  const section = info?.group ?? sections[0] ?? "";
  const t = table.data;
  const models = useMemo(() => (t && hasModel(t) ? [...new Set(t.rows.map((r) => r.model_id).filter(Boolean))].sort() : []), [t]);

  return (
    <div className="page page-fill">
      <PageTitle title="Planning library" sub="The library tables as they are: models, parts, sheets and machines. Read only.">
        {sections.length > 0 && (
          <Seg label="Library section" value={section} options={sections.map((s) => ({ value: s, label: s }))}
            onChange={(s) => { if (s === section) return; const first = list.find((x) => x.group === s); if (first) go({ id: first.id }); }} />
        )}
        {models.length > 0 && (
          <span className="flex items-center gap-1 min-w-0 flex-1 sm:flex-none sm:ms-auto">
            <select className="ctl ltr min-w-0 w-full sm:w-auto" value={model} onChange={(e) => go({ model: e.target.value })} aria-label="Show one model">
              <option value="">All models ({models.length})</option>
              {models.map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
            {model && <button type="button" className="icon-btn shrink-0" onClick={() => go({ model: "" })} aria-label="Show all models"><X size={15} aria-hidden /></button>}
          </span>
        )}
      </PageTitle>
      {tables.error ? <ErrorState detail={tables.error} onRetry={tables.reload} />
        : !tables.data ? <div className="skel h-9 mb-3" />
        : <Tabs className="mb-3" label={`${section} tables`} value={id} onChange={(next) => go({ id: next })} items={list.filter((x) => x.group === section).map((x) => ({ id: x.id, label: x.title }))} />}
      {table.error ? <ErrorState detail={table.error} onRetry={table.reload} />
        : !t ? <TableSkeleton rows={10} cols={8} />
        : <TableView t={t} title={info?.title ?? t.title} model={model} onOpenParts={(m) => go({ id: "parts", model: m })} />}
    </div>
  );
}

function TableView({ t, title, model, onOpenParts }: { t: LibTable; title: string; model: string; onOpenParts: (m: string) => void }) {
  const [thkOpen, setThkOpen] = useState(false);
  const rows = useMemo(() => (model && hasModel(t) ? t.rows.filter((r) => r.model_id === model) : t.rows), [t, model]);
  const clickModel = t.id === "models";

  // what a column holds, read once per table: figures, long text, a first column short enough to pin
  const kinds = useMemo(() => t.columns.map((c, i) => {
    const vals = t.rows.map((r) => r[c] ?? "").filter((v) => v !== "");
    const num = vals.length > 0 && vals.every(isNum);
    return { num, long: !num && vals.some((v) => v.length > 40), pin: i === 0 && vals.every((v) => v.length <= PIN_MAX_CHARS) };
  }), [t]);

  // every column of the file, its head worded for reading (the key stays what is searched, filtered and downloaded)
  const all = useMemo<Col<Row>[]>(() => {
    const ro = new Set(t.readonly_columns ?? []);
    return t.columns.map((c, i) => {
      const { num, long, pin } = kinds[i];
      const label = columnLabel(c);
      const col: Col<Row> = {
        key: c, label: ro.has(c) ? `${label} 🔒` : label, num, start: long, pin,
        title: ro.has(c) ? "From Production Control Plant setup (edit it there)" : `Column ${c}`,
        value: num ? (r) => (r[c] === "" ? null : Number(r[c])) : (r) => r[c],
        className: i === 0 || c === t.key || c === "model_id" ? "font-semibold whitespace-nowrap" : long ? "min-w-[16rem] max-w-[28rem] whitespace-normal" : "whitespace-nowrap",
      };
      if (c === "model_id" && clickModel) {
        col.render = (r) => (
          <button type="button" className="font-semibold text-brand-ink hover:underline" onClick={(e) => { e.stopPropagation(); onOpenParts(r.model_id); }} title="Open this model's parts">{r.model_id}</button>
        );
      }
      if (c === "status") {
        col.render = (r) => !r.status ? null : (
          <span className={`pill ${r.status.startsWith("COMPLETE") ? "pill-ok" : r.status.startsWith("PARTIAL") ? "pill-warn" : "pill-muted"}`} title={r.status}>{r.status.split(" - ")[0]}</span>
        );
      }
      return col;
    });
  }, [t, kinds, clickModel, onOpenParts]);

  // a run of thickness columns (1mm, 1.5mm … 20mm) folds into one that names the thicknesses in use
  const thk = useMemo(() => t.columns.filter((c) => thicknessOf(c) !== null), [t]);
  const folds = thk.length >= FOLD_MIN_COLUMNS;
  const shown = useMemo<Col<Row>[]>(() => {
    if (!folds || thkOpen) return all;
    const inUse = new Map(t.rows.map((r) => [r, thk.filter((c) => Number(r[c]) > 0).map(thicknessOf).join(" · ")]));
    const folded: Col<Row> = {
      key: "thicknesses", label: "Thicknesses (mm)", title: "The thicknesses this row has a figure in. “Thickness columns” opens the figures.", className: "whitespace-nowrap",
      value: (r) => inUse.get(r),
    };
    return all.flatMap((c) => (c.key === thk[0] ? [folded] : thicknessOf(c.key) !== null ? [] : [c]));
  }, [t, all, thk, folds, thkOpen]);

  return (
    <>
      {t.source && (
        <p className="text-xs text-muted mb-2">
          {t.source === "library" ? "Machine list from the library file (Production Control not connected)." : <>Machines, names, sections, thickness and active come from <b>Production Control → Plant setup</b> (🔒, edit them there); the capacity columns come from the library.</>}
        </p>
      )}
      {(t.notes ?? []).map((n) => <Alert key={n} tone="warn" className="mb-2">{n}</Alert>)}
      {t.rows.length === 0 ? <EmptyState icon={FileText} title="The table is empty" /> : (
        <DataGrid key={t.id + model} fill rows={rows} columns={shown} dataColumns={all} rowKey={(r, i) => (t.key ? r[t.key] : "") + "|" + i} exportName={model ? `${t.id}_${model}` : t.id} dense label={title} emptyTitle="No rows"
          toolbarEnd={folds ? (
            <button type="button" className={`btn btn-sm ${thkOpen ? "btn-secondary" : "btn-ghost"}`} aria-pressed={thkOpen} onClick={() => setThkOpen((v) => !v)} title="Show the figure of each thickness in a column of its own">
              <Columns3 size={14} aria-hidden />Thickness columns
            </button>
          ) : undefined} />
      )}
      <p className={`text-xs text-muted mt-2 ${clickModel ? "" : "max-sm:hidden"}`}>
        {clickModel && "Click a model to see its parts. "}<span className="max-sm:hidden">File <Ltr>{t.path}</Ltr></span>
      </p>
    </>
  );
}
