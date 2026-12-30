import type { Column } from "hadi-ui";

// The rules of every table that are not the library's: a column that says the same in all rows stands once above the table,
// an empty column is hidden, and where rows compete the best ones are known.

const blank = (v: unknown) => v === null || v === undefined || v === "" || v === "—" || (typeof v === "number" && Number.isNaN(v));

export interface Said<T> { id: string; header: string; value: string; row: T }
/**
 * `columns` with those hidden that have nothing to add: a column that is empty in every row, and a column that says the same
 * in every row of two or more (`said` holds those, to be said once above the table). A hidden column is still the table's:
 * Columns brings it back, a saved view that names it keeps working, and the export has its own list. Never touched: a pinned
 * column, a column of buttons, one with a total or a bar, and those named in `keep`.
 */
export function foldColumns<T>(rows: T[], columns: Column<T>[], keep: readonly string[] = []): { columns: Column<T>[]; said: Said<T>[] } {
  const said: Said<T>[] = [];
  if (!rows.length) return { columns, said };
  const out = columns.map((c) => {
    if (c.hidden || c.pinned || c.total || c.bar || keep.includes(c.id) || (c.sortable === false && c.filterable === false)) return c;
    const values = rows.map((r) => (c.applies && !c.applies(r) ? null : c.value(r)));
    if (values.every(blank)) return { ...c, hidden: true };
    if (rows.length < 2 || blank(values[0]) || values.some((v) => v !== values[0])) return c;
    said.push({ id: c.id, header: c.header, value: String(values[0]), row: rows[0] });
    return { ...c, hidden: true };
  });
  return { columns: out, said };
}

/**
 * The best of rows that compete for one figure: every row that has it. None where there is nothing to choose: fewer than two
 * figures, or all of them the same. An unknown figure does not compete.
 */
export function bestOf<T>(rows: T[], value: (row: T) => number | null | undefined, better: "more" | "less"): Set<T> {
  const known = rows.flatMap((r) => { const v = value(r); return v === null || v === undefined || Number.isNaN(v) ? [] : [{ r, v }]; });
  if (known.length < 2) return new Set();
  const all = known.map((k) => k.v), best = better === "more" ? Math.max(...all) : Math.min(...all);
  if (all.every((v) => v === best)) return new Set();
  return new Set(known.filter((k) => k.v === best).map((k) => k.r));
}
