"use client";

import { Suspense, useMemo } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Database, FileText, Library as LibraryIcon, X } from "lucide-react";
import { api, type LibTable, type TableInfo } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { Alert, EmptyState, Field, Ltr, PageTitle, SectionCard } from "@/components/primitives";

type Row = Record<string, string>;
const isNum = (v: string) => v !== "" && Number.isFinite(Number(v));

export default function LibraryPage() {
  return <Suspense fallback={<div className="page"><TableSkeleton /></div>}><Library /></Suspense>;
}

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

  const groups = useMemo(() => {
    const g = new Map<string, TableInfo[]>();
    for (const t of tables.data ?? []) g.set(t.group, [...(g.get(t.group) ?? []), t]);
    return [...g.entries()];
  }, [tables.data]);
  const info = tables.data?.find((t) => t.id === id);

  return (
    <div className="page space-y-3 sm:space-y-4">
      <PageTitle title="Library" sub="The library tables (CSV) as they are: models, parts, sheets and machines. Read only." />
      <div className="grid gap-5 lg:grid-cols-[15rem_minmax(0,1fr)] items-start">
        <nav className="card p-2 lg:sticky lg:top-[calc(var(--top-h,56px)+12px)]" aria-label="Library tables">
          {tables.error ? <ErrorState detail={tables.error} onRetry={tables.reload} /> : !tables.data ? <div className="space-y-2 p-2">{[1, 2, 3, 4, 5].map((i) => <div key={i} className="skel h-7" />)}</div> : groups.map(([g, list]) => (
            <div key={g} className="mb-2 last:mb-0">
              <div className="filter-label px-2 pt-2 pb-1">{g}</div>
              <ul>
                {list.map((t) => (
                  <li key={t.id}>
                    <button type="button" onClick={() => go({ id: t.id })} aria-current={t.id === id ? "page" : undefined}
                      className={`w-full flex items-center gap-2 rounded-md px-2 py-1.5 text-sm text-start transition-colors ${t.id === id ? "bg-brand-light text-brand-ink font-bold" : "hover:bg-surface-2"}`}>
                      <FileText size={14} className="shrink-0 opacity-70" aria-hidden /><span className="truncate">{t.title}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
        <div className="min-w-0">
          {table.error ? <ErrorState detail={table.error} onRetry={table.reload} />
            : !table.data ? <div className="card p-4"><TableSkeleton rows={10} cols={8} /></div>
            : <TableView t={table.data} info={info} model={model} onModel={(m) => go({ model: m })} onOpenParts={(m) => go({ id: "parts", model: m })} />}
        </div>
      </div>
    </div>
  );
}

function TableView({ t, info, model, onModel, onOpenParts }: { t: LibTable; info?: TableInfo; model: string; onModel: (m: string) => void; onOpenParts: (m: string) => void }) {
  const hasModel = t.columns.includes("model_id");
  const models = useMemo(() => (hasModel ? [...new Set(t.rows.map((r) => r.model_id).filter(Boolean))].sort() : []), [t, hasModel]);
  const rows = useMemo(() => (hasModel && model ? t.rows.filter((r) => r.model_id === model) : t.rows), [t, hasModel, model]);
  const clickModel = t.id === "models";
  const ro = useMemo(() => new Set(t.readonly_columns ?? []), [t]);

  const cols = useMemo<Col<Row>[]>(() => t.columns.map((c) => {
    const vals = t.rows.map((r) => r[c] ?? "").filter((v) => v !== "");
    const num = vals.length > 0 && vals.every(isNum);
    const long = !num && vals.some((v) => v.length > 40);
    const col: Col<Row> = {
      key: c, label: ro.has(c) ? `${c} 🔒` : c, num, start: long, title: ro.has(c) ? "From Production Control Plant setup (edit it there)" : undefined,
      value: num ? (r) => (r[c] === "" ? null : Number(r[c])) : (r) => r[c],
      className: c === t.key || c === "model_id" ? "code font-semibold whitespace-nowrap" : long ? "max-w-[28rem] whitespace-normal" : "whitespace-nowrap",
    };
    if (c === "model_id" && clickModel) {
      col.render = (r) => (
        <button type="button" className="code font-bold text-brand-ink underline-offset-2 hover:underline" onClick={(e) => { e.stopPropagation(); onOpenParts(r.model_id); }} title="Open this model's parts">{r.model_id}</button>
      );
    }
    if (c === "status") {
      col.render = (r) => !r.status ? null : (
        <span className={`pill ${r.status.startsWith("COMPLETE") ? "pill-ok" : r.status.startsWith("PARTIAL") ? "pill-warn" : "pill-muted"}`} title={r.status}>{r.status.split(" - ")[0]}</span>
      );
    }
    return col;
  }), [t, clickModel, onOpenParts, ro]);

  return (
    <SectionCard icon={info?.group === "TX" ? LibraryIcon : Database} tone={1} padded={false}
      title={<span className="flex flex-wrap items-center gap-2">{info?.title ?? t.title}<span className="pill pill-muted tabnum">{rows.length.toLocaleString("en-US")} rows</span></span>}
      description={<Ltr>{t.path}</Ltr>}
      end={hasModel ? (
        <Field label="Model" htmlFor="lib-model" className="flex-row! items-center gap-2!">
          <select id="lib-model" className="ctl ltr" value={model} onChange={(e) => onModel(e.target.value)}>
            <option value="">All models ({models.length})</option>
            {models.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
          {model && <button type="button" className="icon-btn" onClick={() => onModel("")} aria-label="Clear model filter"><X size={15} aria-hidden /></button>}
        </Field>
      ) : undefined}>
      <div className="px-4 pb-4 md:px-5 md:pb-5">
        {t.source && (
          <p className="text-xs text-muted mb-2">
            {t.source === "library" ? "Machine list from the library file (Production Control not connected)." : <>Machines, names, sections, thickness and active come from <b>Production Control → Plant setup</b> (🔒, edit them there); the capacity columns come from the library.</>}
          </p>
        )}
        {(t.notes ?? []).map((n) => <Alert key={n} tone="warn" className="mb-2">{n}</Alert>)}
        {t.rows.length === 0 ? <EmptyState icon={FileText} title="The table is empty" /> : (
          <DataGrid key={t.id + model} rows={rows} columns={cols} rowKey={(r, i) => (t.key ? r[t.key] : "") + "|" + i} exportName={model ? `${t.id}_${model}` : t.id} dense label={info?.title ?? t.title}
            maxHeight="calc(100dvh - 300px)" emptyTitle="No rows" />
        )}
        {clickModel && <p className="text-xs text-muted mt-2">Click a model code to see its parts.</p>}
      </div>
    </SectionCard>
  );
}
