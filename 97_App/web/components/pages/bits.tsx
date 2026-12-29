"use client";

import type { ReactNode } from "react";
import { Link, Status, type Column } from "hadi-ui";
import { downloadCsv, releaseState } from "@/lib/format";

// What the pages that have moved over to the library (hadi-ui) share.

/** A plan's release check in words, with its count. */
export function Release({ check }: { check: { verdict?: string | null; passed?: number; total?: number } }) {
  const s = releaseState(check);
  if (s === "none") return <Status tone="unknown">No release check</Status>;
  return <Status tone={s === "ok" ? "success" : "danger"}>{s === "ok" ? "Released" : "Blocked"}{check.total ? ` · ${check.passed} of ${check.total}` : ""}</Status>;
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
  const out: [string, (r: T) => unknown][] = [...new Set([...columns.map((c) => c.id), ...Object.keys(own)])]
    .map((id) => [id, own[id] ?? columns.find((c) => c.id === id)!.value]);
  return (rows: T[]) => downloadCsv(rows.map((r) => Object.fromEntries(out.map(([id, v]) => [id, v(r)]))), out.map(([id]) => id), `${file}.csv`);
}
