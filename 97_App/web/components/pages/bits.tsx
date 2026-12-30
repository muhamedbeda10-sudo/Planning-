"use client";

import { useState, type ReactNode } from "react";
import { Button, emptyState, Link, Notice, Status, type Column, type TableState } from "hadi-ui";
import { downloadCsv, releaseState } from "@/lib/format";
import type { Loaded } from "@/lib/useApi";

// What the pages that have moved over to the library (hadi-ui) share.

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
 *  they stay as they were whatever the table calls its columns. `own`: where the file holds another value than the table. */
export function exportAs<T>(file: string, columns: Column<T>[], own: Record<string, (r: T) => unknown> = {}) {
  const out = columns.map((c) => [c.id, own[c.id] ?? c.value] as const);
  return (rows: T[]) => downloadCsv(rows.map((r) => Object.fromEntries(out.map(([id, v]) => [id, v(r)]))), out.map(([id]) => id), `${file}.csv`);
}

/** What is shown was read before, and could not be read again. */
export const Stale = ({ what, of }: { what: string; of: Loaded<unknown> }) => (
  <Notice tone="warning" action={<Button busy={of.loading} onClick={of.reload}>Try again</Button>}>{what} could not be read again, so this may be out of date: {of.error}</Notice>
);
