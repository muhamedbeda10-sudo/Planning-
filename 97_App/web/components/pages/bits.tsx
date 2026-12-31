"use client";

import { useState, type ComponentProps, type ReactNode } from "react";
import { Check, Ellipsis } from "lucide-react";
import { Badge, Button, DataTable, DateInput, Dialog, emptyState, Field, IconButton, Link, Menu, Notice, NumberInput, SearchInput, Status, type Column, type MenuEntry, type TableState } from "hadi-ui";
import { downloadCsv, num, releaseState, signed } from "@/lib/format";
import { foldColumns } from "@/lib/tables";
import type { Loaded } from "@/lib/useApi";

// What the pages share.

/** The order and the filters of a table, while its page is open: a table with a `name` alone keeps them in the browser, and a
 *  filter of one plan would hide the rows of the next one. The views somebody saves are still kept, by the name. */
export function useTable() {
  const [state, onState] = useState<TableState>(emptyState);
  return { state, onState };
}

/** An order line in a table: its model, SO and MO, the same on every table; and which assembly of it. */
export const LINE = [
  { id: "model", header: "Model", pinned: true, width: 150, value: (r: { model: string }) => r.model, cell: (r: { model: string }) => <b>{r.model}</b> },
  { id: "so", header: "SO", width: 110, value: (r: { so: string }) => r.so },
  { id: "mo", header: "MO", width: 140, value: (r: { mo: string }) => r.mo },
];
export const ASSEMBLY = { id: "assy", header: "Assembly", width: 115, value: (r: { assy: string }) => r.assy };

export const RELEASE = { ok: "Released", blocked: "Blocked", none: "No release check" };
/** A plan's release check in words, with its count. */
export function Release({ check }: { check: { verdict?: string | null; passed?: number; total?: number } }) {
  const s = releaseState(check);
  if (s === "none") return <Status tone="unknown">{RELEASE.none}</Status>;
  return <Status tone={s === "ok" ? "success" : "danger"}>{RELEASE[s]}{check.total ? ` · ${check.passed} of ${check.total}` : ""}</Status>;
}

/** A code or a day label, kept left to right in one piece. */
export const Code = ({ children }: { children: ReactNode }) => <bdi dir="ltr" className="pg-code">{children}</bdi>;

/** A link that looks and stands as a button: to a page, or a file to download. */
export function LinkButton({ href, main, quiet, icon, children, download, title }: {
  href: string; main?: boolean; quiet?: boolean; icon?: ReactNode; children: ReactNode; download?: boolean; title?: string;
}) {
  const look = `hd-btn${main ? " hd-btn-main" : quiet ? " hd-btn-quiet" : ""}`;
  if (download) return <a className={look} href={href} download title={title}>{icon}<span>{children}</span></a>;
  return <Link className={look} href={href} title={title}>{icon}<span>{children}</span></Link>;
}

/** The rows on screen to the planner's own CSV file: its name, its headings and their order are those people's sheets read, so
 *  they stay as they were whatever the table calls its columns. `own`: where the file holds another value than the table;
 *  `order`: the file's own order of columns, where the table shows them in another. */
export function exportAs<T>(file: string, columns: Column<T>[], own: Record<string, (r: T) => unknown> = {}, order?: string[]) {
  const out = (order ? [...columns].sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id)) : columns).map((c) => [c.id, own[c.id] ?? c.value] as const);
  return (rows: T[]) => downloadCsv(rows.map((r) => Object.fromEntries(out.map(([id, v]) => [id, v(r)]))), out.map(([id]) => id), `${file}.csv`);
}

/** What is shown was read before, and could not be read again. */
export const Stale = ({ what, of }: { what: string; of: Loaded<unknown> }) => (
  <Notice tone="warning" action={<Button busy={of.loading} onClick={of.reload}>Try again</Button>}>{what} could not be read again, so this may be out of date: {of.error}</Notice>
);

/** What could not be read at all, where a whole panel would be too much. */
export const Unread = ({ what, of }: { what: string; of: Loaded<unknown> }) => (
  <Notice tone="danger" action={<Button busy={of.loading} onClick={of.reload}>Try again</Button>}>{what} could not be read: {of.error}</Notice>
);

/** A number in a form. An empty box is NaN and never 0: what is checked before a build (lib/planInputs) refuses it. */
export function NumberField({ label, value, onChange, hint, error, unit, hideLabel }: {
  label: string; value: number; onChange: (v: number) => void; hint?: ReactNode; error?: ReactNode; unit?: string; hideLabel?: boolean;
}) {
  return <Field label={label} hint={hint} error={error || undefined} hideLabel={hideLabel}><NumberInput value={Number.isNaN(value) ? null : value} onChange={(v) => onChange(v ?? NaN)} unit={unit} /></Field>;
}

/** A day in a form ("" = none picked). */
export function DateField({ label, value, onChange, hint, error, min, hideLabel }: {
  label: string; value: string; onChange: (d: string) => void; hint?: ReactNode; error?: ReactNode; min?: string; hideLabel?: boolean;
}) {
  return <Field label={label} hint={hint} error={error || undefined} hideLabel={hideLabel}><DateInput label={label} value={value || null} min={min} onChange={(d) => onChange(d ?? "")} /></Field>;
}

/** One search over every column of a table: the rows that hold the words, and the box for them. */
export function useFind<T>(rows: T[], columns: Column<T>[], label: string) {
  const [query, setQuery] = useState("");
  const term = query.trim().toLowerCase();
  const found = term ? rows.filter((r) => columns.some((c) => String(c.value(r) ?? "").toLowerCase().includes(term))) : rows;
  return { rows: found, box: <SearchInput label={label} placeholder="Search all columns" value={query} onChange={setQuery} /> };
}

/** How far a figure is from the one it is compared with: green or red by which side is the better one, nothing where it is the same. */
export function Delta({ value, better, digits = 1 }: { value: number; better: "more" | "less"; digits?: number }) {
  if (Math.abs(value) < 1e-9) return null;
  return <b data-tone={value > 0 === (better === "more") ? "success" : "danger"}><bdi dir="ltr">{signed(value, digits)}</bdi></b>;
}

/** A window that comes in from the side and is wide enough for tables; what was typed in it is kept by the page that opens it. */
export function Drawer({ open, onClose, title, actions, children }: { open: boolean; onClose: () => void; title: string; actions?: ReactNode; children: ReactNode }) {
  return <Dialog kind="drawer" open={open} onClose={onClose} title={title} actions={actions}><div className="pg-broad hd-stack">{children}</div></Dialog>;
}

/** The best of rows that compete, by its sign and its colour: not by colour alone. */
export const Best = ({ children }: { children: ReactNode }) => <Badge tone="success"><Check aria-hidden className="pg-tick" />{children}<span className="hd-sr"> (the best)</span></Badge>;

/** What a row offers beside its one main answer, behind one button. `of` names the row for a screen reader. */
export const RowMenu = ({ of, items }: { of: string; items: MenuEntry[] }) => <Menu align="end" trigger={<IconButton label={`More for ${of}`} icon={<Ellipsis />} />} items={items} />;

/** A table by the house rules. A row is one line, and a text that is cut short says the whole under the hand; words a decision needs are never cut (pg-wrap). A column that
 *  says the same in every row stands once above the table, an empty column is hidden (lib/tables foldColumns): both come back
 *  by themselves when the rows differ, or by Columns. `keep`: columns that never leave, such as a box that is typed in or one
 *  whose cell says more than its value. `all`: the rows to judge by where a search narrows `rows`, so that columns do not come
 *  and go as a person types. The export keeps its own list of columns. */
export function Table<T>({ keep, all, columns, ...p }: ComponentProps<typeof DataTable<T>> & { keep?: readonly string[]; all?: T[] }) {
  const folded = foldColumns(all ?? p.rows, columns, keep);
  const whole = folded.columns.map((c): Column<T> => (c.cell || c.kind === "number" || c.kind === "date" ? c : { ...c, cell: (r) => { const v = c.value(r); return v === null || v === undefined ? "—" : <span title={String(v)}>{v}</span>; } }));
  return (
    <div className="pg-lines">
      {folded.said.length > 0 && (
        <p className="pg-said-once">
          {folded.said.map((x) => <span key={x.id}><span className="hd-muted">{x.header}:</span> {columns.find((c) => c.id === x.id)?.cell?.(x.row) ?? <b>{typeof x.value === "number" ? num(x.value) : String(x.value)}</b>}</span>)}
          <span className="hd-muted">in every row</span>
        </p>
      )}
      <DataTable {...p} columns={whole} />
    </div>
  );
}
