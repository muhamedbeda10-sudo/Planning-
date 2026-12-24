// Run: npm test (node --test). D190 manual plan: moves, order inside a day and the checks the page makes at once.
import { test } from "node:test";
import assert from "node:assert/strict";
import { localCheck, moveUnits, place, reorder, sameLayout, unplace, unplaced, type Layout, type ManualDay, type ManualLine } from "./manual.ts";

const U = (CF = 0, TC = 0, TN = 0, CB = 0) => ({ CF, TC, TN, CB });
const row = (model: string, u: ReturnType<typeof U>) => ({ model, so: `S${model}`, mo: `MO${model}`, ...u });
const lim = U(30, 30, 30, 30);
const days: ManualDay[] = ["2026-12-05", "2026-12-06", "2026-12-07"].map((date) => ({ date, label: date, limit: lim, in_week: true }));
const line = (model: string, u: ReturnType<typeof U>, backlog = false): ManualLine => ({ model, so: `S${model}`, mo: `MO${model}`, backlog, units: u, due_first: null, due_last: null });
const lines = [line("A", U(20, 20, 20, 20)), line("B", U(10, 10, 10, 0))];
const base: Layout = { "2026-12-05": [row("A", U(20, 20, 20, 20)), row("B", U(10, 10, 10))] };

test("a move keeps every unit and merges into the line's row", () => {
  const l1 = moveUnits(base, "2026-12-05", 0, "2026-12-06", U(5, 5, 5, 5));
  assert.deepEqual(l1["2026-12-05"][0], row("A", U(15, 15, 15, 15)));
  assert.deepEqual(l1["2026-12-06"], [row("A", U(5, 5, 5, 5))]);
  const l2 = moveUnits(l1, "2026-12-05", 0, "2026-12-06", U(15, 15, 15, 15));
  assert.deepEqual(l2["2026-12-06"], [row("A", U(20, 20, 20, 20))]);
  assert.deepEqual(l2["2026-12-05"], [row("B", U(10, 10, 10))]);
  const c = localCheck(l2, days, lines);
  assert.equal(c.missing, 0); assert.equal(c.extra, 0); assert.equal(c.tnTc.size, 0);
});

test("TN and TC move together, never more than the row holds", () => {
  const l = moveUnits(base, "2026-12-05", 1, "2026-12-07", { TN: 4 });
  assert.deepEqual(l["2026-12-07"], [row("B", U(0, 4, 4))]);
  assert.deepEqual(moveUnits(base, "2026-12-05", 1, "2026-12-07", U(99, 0, 0)), { ...base, "2026-12-07": [row("B", U(10))], "2026-12-05": [base["2026-12-05"][0], row("B", U(0, 10, 10))] });
  assert.equal(moveUnits(base, "2026-12-05", 0, "2026-12-05", U(1)), base);
});

test("over the day limit, TN/TC split and missing units are seen at once", () => {
  const over: Layout = { "2026-12-05": [row("A", U(20, 20, 20, 20)), row("B", U(10, 10, 10)), row("A", U(0, 0, 0, 5))] };
  const c = localCheck(over, days, lines);
  assert.deepEqual(c.over, []); assert.equal(c.extra, 5);
  const c2 = localCheck({ "2026-12-05": [row("A", U(20, 20, 20, 20)), row("B", U(10, 10, 10)), row("B", U(25))] }, days, lines);
  assert.deepEqual(c2.over.map((o) => [o.assy, o.units]), [["CF", 55]]);
  const split: Layout = { "2026-12-05": [row("A", U(20, 20, 20, 20)), row("B", U(10, 10, 6))], "2026-12-06": [row("B", U(0, 0, 4))] };
  assert.deepEqual([...localCheck(split, days, lines).tnTc], ["B|SB|MOB"]);
  assert.equal(localCheck({}, days, lines).tnTc.size, 0);       // nothing placed: missing, not a split
  const fri: Layout = { "2026-12-04": [row("B", U(1))] };
  assert.deepEqual(localCheck(fri, days, lines).over.map((o) => o.limit), [0]);
});

test("order inside a day, units taken off and put back", () => {
  assert.deepEqual(reorder(base, "2026-12-05", 1, 0)["2026-12-05"].map((r) => r.model), ["B", "A"]);
  const off = unplace(base, "2026-12-05", 1);
  const left = unplaced(lines, localCheck(off, days, lines));
  assert.deepEqual(left.map((l) => [l.model, l.left]), [["B", U(10, 10, 10)]]);
  const back = place(off, left[0], "2026-12-07", left[0].left);
  assert.equal(localCheck(back, days, lines).missing, 0);
});

test("split demand for the same order has a single remaining balance", () => {
  const demand = [line("A", U(3)), line("A", U(5))];
  const c = localCheck({ [days[0].date]: [row("A", U(6))] }, days, demand);
  assert.equal(c.extra, 0);
  assert.equal(c.missing, 2);
  assert.deepEqual(unplaced(demand, c).map(l => l.left), [U(2)]);
});

test("the same layout, however the server wrote it", () => {
  const server = JSON.parse(JSON.stringify({ "2026-12-31": [], ...base })) as Layout;
  assert.equal(sameLayout(base, server), true);
  assert.equal(sameLayout(base, reorder(base, "2026-12-05", 1, 0)), false);
  assert.equal(sameLayout(base, unplace(base, "2026-12-05", 1)), false);
});
