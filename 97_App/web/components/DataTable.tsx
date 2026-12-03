"use client";

import { useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { AlertTriangle, ArrowDown, ArrowUp, ArrowUpDown, Download, FilterX, Inbox, ListFilter, RotateCw, Search, SearchX } from "lucide-react";
import { EmptyState } from "@/components/primitives";
import { downloadCsv } from "@/lib/format";

// The pieces every data sheet is built from (Production-Control
// components/DataTable): a frame whose header stays pinned while the rows
// scroll, the three states besides rows (empty, loading, error), a long list
// drawn a page at a time — and DataGrid, the sheet itself: sort on a head,
// a search per column, one search over all, and the rows to a CSV file.

export function TableEmpty({ title, hint, action, filtered = false }: { title: ReactNode; hint?: ReactNode; action?: ReactNode; filtered?: boolean }) {
  return <EmptyState compact icon={filtered ? SearchX : Inbox} title={title} hint={hint} action={action} />;
}

export function TableSkeleton({ rows = 8, cols = 6 }: { rows?: number; cols?: number }) {
  return (
    <div className="rounded-[10px] border overflow-hidden bg-surface" aria-busy="true" aria-label="Loading">
      <div className="h-9 bg-surface-2 border-b" />
      {Array.from({ length: rows }, (_, r) => (
        <div key={r} className="flex gap-4 px-3 h-9 items-center border-b last:border-b-0">
          {Array.from({ length: cols }, (_, c) => (
            <span key={c} className="skel h-3" style={{ flex: c === 0 ? 1.4 : 1, opacity: 1 - r * 0.07 }} />
          ))}
        </div>
      ))}
    </div>
  );
}

export function ErrorState({ title = "Could not load the data", detail, onRetry }: { title?: string; detail?: ReactNode; onRetry?: () => void }) {
  return (
    <div className="dt-state card" role="alert">
      <AlertTriangle size={22} className="text-bad-fg" aria-hidden />
      <p className="font-semibold">{title}</p>
      {detail && <p className="text-sm text-muted max-w-xl ltr" dir="auto">{detail}</p>}
      {onRetry && (
        <button type="button" className="btn btn-sm btn-secondary mt-1" onClick={onRetry}>
          <RotateCw size={14} aria-hidden />Try again
        </button>
      )}
    </div>
  );
}

/** The scroll box around a sheet: the header pinned, wide sheets scroll sideways. */
export function TableFrame({ children, maxHeight, className = "", dense = false, label }: { children: ReactNode; maxHeight?: string; className?: string; dense?: boolean; label?: string }) {
  // label: a read-only table that may scroll is a named region keyboard users can reach (WCAG scrollable-region-focusable)
  return (
    <div className={`dt ${className}`} dir="ltr" data-dense={dense || undefined} style={maxHeight ? { maxHeight } : undefined}
      {...(label ? { tabIndex: 0, role: "region", "aria-label": label } : {})}>
      {children}
    </div>
  );
}

// ---------------------------------------------------------------- DataGrid

export interface Col<T> {
  key: string;
  label: ReactNode;
  /** The plain value: sorts, filters and goes to the CSV. Defaults to row[key]. */
  value?: (r: T) => string | number | null | undefined;
  /** How the cell draws (defaults to the value). */
  render?: (r: T) => ReactNode;
  num?: boolean;
  /** text-align start (long names, notes) */
  start?: boolean;
  className?: string;
  style?: CSSProperties;
  /** no search box under this head */
  noFilter?: boolean;
  title?: string;
  /** stays in view while the sheet scrolls sideways (the first column: what the row is) */
  pin?: boolean;
}

type Sort = { key: string; dir: 1 | -1 } | null;

const raw = <T,>(c: Col<T>, r: T) => (c.value ? c.value(r) : (r as Record<string, unknown>)[c.key] as string | number | null | undefined);
const text = (v: unknown) => (v === null || v === undefined ? "" : String(v)).toLowerCase();

export function DataGrid<T>({
  rows, columns, rowKey, exportName, maxHeight = "calc(100dvh - 260px)", filters = true, search = true, dense = false,
  onRowClick, rowClass, toolbarStart, toolbarEnd, emptyTitle = "No data", emptyHint, foot, limit = 300, label, cards = false,
  fill = false, dataColumns,
}: {
  rows: T[];
  columns: Col<T>[];
  rowKey: (r: T, i: number) => string;
  /** a file name: shows the CSV button */
  exportName?: string;
  maxHeight?: string;
  filters?: boolean;
  search?: boolean;
  dense?: boolean;
  onRowClick?: (r: T) => void;
  rowClass?: (r: T) => string;
  toolbarStart?: ReactNode;
  toolbarEnd?: ReactNode;
  emptyTitle?: ReactNode;
  emptyHint?: ReactNode;
  /** a total row drawn under the rows shown */
  foot?: (shown: T[]) => ReactNode;
  limit?: number;
  label?: string;
  /** on a phone (< 640px) each row is a card: the first column its title, the others label: value (lists, not wide data) */
  cards?: boolean;
  /** the sheet takes the height left in a column its parent lays out (display flex), instead of maxHeight */
  fill?: boolean;
  /** every column of the data, when not all of them are drawn (a folded group): what the search reads and the CSV carries */
  dataColumns?: Col<T>[];
}) {
  const [q, setQ] = useState("");
  const [colQ, setColQ] = useState<Record<string, string>>({});
  const [sort, setSort] = useState<Sort>(null);
  const [showFilters, setShowFilters] = useState(false);
  const [n, setN] = useState(limit);

  const data = dataColumns ?? columns;
  // a search typed under a column that is no longer drawn rests until the column is back
  const active = useMemo(() => columns.map((c) => [c, (colQ[c.key] ?? "").trim().toLowerCase()] as const).filter(([, s]) => s), [columns, colQ]);
  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    let out = rows;
    if (needle) out = out.filter((r) => data.some((c) => text(raw(c, r)).includes(needle)));
    for (const [c, s] of active) {
      // ">10" / "<5" on a figure column, else "contains"
      const m = c.num ? /^([<>]=?|=)\s*(-?[\d.]+)$/.exec(s) : null;
      out = out.filter((r) => {
        const val = raw(c, r);
        if (m) {
          const x = Number(val), y = Number(m[2]);
          if (Number.isNaN(x)) return false;
          return m[1] === ">" ? x > y : m[1] === ">=" ? x >= y : m[1] === "<" ? x < y : m[1] === "<=" ? x <= y : x === y;
        }
        return text(val).includes(s);
      });
    }
    if (sort) {
      const c = columns.find((x) => x.key === sort.key);
      if (c) {
        out = [...out].sort((a, b) => {
          const va = raw(c, a), vb = raw(c, b);
          const na = Number(va), nb = Number(vb);
          const bothNum = va !== "" && vb !== "" && va !== null && vb !== null && !Number.isNaN(na) && !Number.isNaN(nb);
          const r = bothNum ? na - nb : text(va).localeCompare(text(vb), "en", { numeric: true });
          return r * sort.dir;
        });
      }
    }
    return out;
  }, [rows, columns, data, q, active, sort]);

  const shown = filtered.length > n ? filtered.slice(0, n) : filtered;
  const anyFilter = q.trim() !== "" || active.length > 0;
  const clear = () => { setQ(""); setColQ({}); };
  const cycle = (key: string) => setSort((s) => (!s || s.key !== key ? { key, dir: 1 } : s.dir === 1 ? { key, dir: -1 } : null));

  const exportCsv = () => {
    const out = filtered.map((r) => Object.fromEntries(data.map((c) => [c.key, raw(c, r)])));
    downloadCsv(out, data.map((c) => c.key), exportName!.endsWith(".csv") ? exportName! : `${exportName}.csv`);
  };

  const hasToolbar = search || exportName || toolbarStart || toolbarEnd || filters;
  return (
    <div className={fill ? "min-w-0 min-h-0 flex-1 flex flex-col" : "min-w-0"}>
      {hasToolbar && (
        <div className="flex flex-wrap items-center gap-2 mb-2">
          {toolbarStart}
          {search && (
            <label className="search-box">
              <Search size={14} aria-hidden />
              <input type="search" className="ctl w-56" placeholder="Search all columns…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search the table" />
            </label>
          )}
          {filters && (
            <button type="button" className={`btn btn-sm ${showFilters ? "btn-secondary" : "btn-ghost"}`} aria-pressed={showFilters} onClick={() => setShowFilters((v) => !v)} title="Search each column">
              <ListFilter size={14} aria-hidden />Column filters
            </button>
          )}
          {anyFilter && (
            <button type="button" className="btn btn-sm btn-ghost" onClick={clear}><FilterX size={14} aria-hidden />Clear filters</button>
          )}
          <span className="text-xs text-muted tabnum ms-auto" aria-live="polite">
            <bdi dir="ltr">{filtered.length.toLocaleString("en-US")}{filtered.length !== rows.length ? ` / ${rows.length.toLocaleString("en-US")}` : ""}</bdi> rows
          </span>
          {toolbarEnd}
          {exportName && (
            <button type="button" className="btn btn-sm btn-secondary" onClick={exportCsv} disabled={filtered.length === 0} title="Download the visible rows as CSV">
              <Download size={14} aria-hidden />CSV
            </button>
          )}
        </div>
      )}
      <TableFrame maxHeight={fill ? undefined : maxHeight} dense={dense}>
        <table aria-label={label} className={cards ? "dt-cards" : undefined}>
          <thead>
            <tr>
              {columns.map((c) => {
                const on = sort?.key === c.key;
                return (
                  <th key={c.key} scope="col" className={`${c.start ? "start" : ""} ${c.pin ? "pin" : ""}`} style={c.style} title={c.title} aria-sort={on ? (sort!.dir === 1 ? "ascending" : "descending") : undefined}>
                    <button type="button" className="dt-th-btn" data-on={on || undefined} onClick={() => cycle(c.key)}>
                      {c.label}
                      {on ? (sort!.dir === 1 ? <ArrowUp size={12} aria-hidden /> : <ArrowDown size={12} aria-hidden />) : <ArrowUpDown size={11} className="opacity-35" aria-hidden />}
                    </button>
                  </th>
                );
              })}
            </tr>
            {filters && showFilters && (
              <tr className="dt-filter-row">
                {columns.map((c) => (
                  <th key={c.key} className={c.pin ? "pin" : undefined}>
                    {!c.noFilter && (
                      <input className="dt-filter" value={colQ[c.key] ?? ""} placeholder={c.num ? ">0" : "…"} aria-label={`Filter ${typeof c.label === "string" ? c.label : c.key}`}
                        onChange={(e) => setColQ((s) => ({ ...s, [c.key]: e.target.value }))} />
                    )}
                  </th>
                ))}
              </tr>
            )}
          </thead>
          <tbody>
            {shown.map((r, i) => (
              <tr key={rowKey(r, i)} className={`${onRowClick ? "cursor-pointer" : ""} ${rowClass?.(r) ?? ""}`} onClick={onRowClick ? () => onRowClick(r) : undefined}>
                {columns.map((c) => {
                  const v = raw(c, r);
                  const content = c.render ? c.render(r) : v === null || v === undefined || v === "" ? <span className="cell-dim">—</span> : c.num && typeof v === "number" ? v.toLocaleString("en-US", { maximumFractionDigits: 2 }) : v;
                  return <td key={c.key} data-label={cards && typeof c.label === "string" ? c.label : undefined} className={`${c.num ? "tabnum" : ""} ${c.start ? "start" : ""} ${c.pin ? "pin" : ""} ${c.className ?? ""}`}>{content}</td>;
                })}
              </tr>
            ))}
            {shown.length === 0 && (
              <tr><td colSpan={columns.length} className="p-0">
                {anyFilter
                  ? <TableEmpty filtered title="No rows match this filter" action={<button type="button" className="btn btn-sm btn-secondary" onClick={clear}>Clear filters</button>} />
                  : <TableEmpty title={emptyTitle} hint={emptyHint} />}
              </td></tr>
            )}
          </tbody>
          {foot && shown.length > 0 && <tfoot>{foot(filtered)}</tfoot>}
        </table>
        {filtered.length > shown.length && (
          <div className="more-rows">
            <span className="text-muted tabnum">{shown.length.toLocaleString("en-US")} of {filtered.length.toLocaleString("en-US")}</span>
            <button type="button" className="btn btn-sm btn-secondary" onClick={() => setN((v) => v + limit)}>Show {limit} more</button>
            <button type="button" className="btn btn-sm btn-ghost" onClick={() => setN(Infinity)}>Show all</button>
          </div>
        )}
      </TableFrame>
    </div>
  );
}
