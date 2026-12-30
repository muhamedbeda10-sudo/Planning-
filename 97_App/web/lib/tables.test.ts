import { test } from "node:test";
import assert from "node:assert/strict";
import { bestOf, foldColumns } from "./tables.ts";

interface Row { model: string; due: string; so: string; sheets: number; note: string }
const row = (model: string, o: Partial<Row> = {}): Row => ({ model, due: "01-Dec", so: "", sheets: 5, note: "", ...o });
const columns = [
  { id: "model", header: "Model", pinned: true, value: (r: Row) => r.model },
  { id: "due", header: "Due", value: (r: Row) => r.due },
  { id: "so", header: "SO", value: (r: Row) => r.so },
  { id: "sheets", header: "Sheets", total: "sum" as const, value: (r: Row) => r.sheets },
  { id: "note", header: "Note", value: (r: Row) => r.note },
  { id: "open", header: "Open", sortable: false, filterable: false, value: () => "" },
];
const hidden = (rows: Row[], keep?: string[]) => foldColumns(rows, columns, keep).columns.filter((c) => "hidden" in c && c.hidden).map((c) => c.id);

test("a column that says the same in every row is said once, and an empty one is hidden", () => {
  const rows = [row("A"), row("B")];
  assert.deepEqual(hidden(rows), ["due", "so", "note"]);
  assert.deepEqual(foldColumns(rows, columns).said.map((s) => [s.header, s.value]), [["Due", "01-Dec"]]);
});

test("it comes back when the values differ, and never leaves for one row", () => {
  assert.deepEqual(hidden([row("A"), row("B", { due: "02-Dec", note: "x" })]), ["so"]);
  assert.deepEqual(hidden([row("A")]), ["so", "note"]);
  assert.deepEqual(foldColumns([row("A")], columns).said, []);
  assert.deepEqual(hidden([]), []);
});

test("a kept column, a total and a column of buttons stay; a 0 is a figure, not an empty cell", () => {
  assert.deepEqual(hidden([row("A", { so: "1" }), row("B", { so: "1" })], ["due", "note"]), ["so"]);
  const zero = foldColumns([row("A"), row("B")], [{ id: "n", header: "Late", value: () => 0 }]);
  assert.deepEqual(zero.said.map((s) => s.value), ["0"]);
});

test("the best of rows that compete: ties all, all equal none, one row none, unknown is out", () => {
  const rows = [{ n: 1, v: 10 }, { n: 2, v: 12 }, { n: 3, v: 10 }, { n: 4, v: null as number | null }];
  const names = (s: Set<{ n: number }>) => [...s].map((r) => r.n);
  assert.deepEqual(names(bestOf(rows, (r) => r.v, "less")), [1, 3]);
  assert.deepEqual(names(bestOf(rows, (r) => r.v, "more")), [2]);
  assert.deepEqual(names(bestOf([rows[0], rows[2]], (r) => r.v, "less")), []);
  assert.deepEqual(names(bestOf([rows[1]], (r) => r.v, "more")), []);
  assert.deepEqual(names(bestOf([rows[1], rows[3]], (r) => r.v, "more")), []);
});
