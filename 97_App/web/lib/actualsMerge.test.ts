// Run: npm test (node --test). Two screens on the actual cuts of one plan: the one that saves later loses nothing it typed.
import { test } from "node:test";
import assert from "node:assert/strict";
import type { ActualRow } from "./api.ts";
import { actualKey, mergeActuals } from "./actualsMerge.ts";

const row = (mo: string, cut: number | null, editable = true) =>
  ({ model: "M1", so: "S1", mo, assy: "CF", cut_units: cut ?? 0, entered: cut !== null, editable }) as ActualRow;
const run = (before: ActualRow, typed: string, now: ActualRow) => {
  const k = actualKey(before);
  const m = mergeActuals([before], { [k]: typed }, [now]);
  return [m.val[k], m.changed[k] ?? null];
};

test("a row only this screen changed keeps what was typed", () => {
  assert.deepEqual(run(row("A", null), "3", row("A", null)), ["3", null]);
  assert.deepEqual(run(row("A", 2), "", row("A", 2)), ["", null]);              // cleared here: still missing, not filled again
});
test("a row only the other screen changed takes its figure and says so", () => {
  assert.deepEqual(run(row("A", null), "", row("A", 4)), ["4", { was: "", now: "4", typed: null }]);
  assert.deepEqual(run(row("A", 2), "2", row("A", 0)), ["0", { was: "2", now: "0", typed: null }]);
});
test("a row both changed keeps the typed figure beside the other", () => {
  assert.deepEqual(run(row("A", null), "3", row("A", 4)), ["3", { was: "", now: "4", typed: "3" }]);
  assert.deepEqual(run(row("A", 2), "", row("A", 4)), ["", { was: "2", now: "4", typed: "" }]);
});
test("the same figure on both is nothing to settle", () => {
  assert.deepEqual(run(row("A", null), "4", row("A", 4)), ["4", null]);
  assert.deepEqual(run(row("A", null), " 04", row("A", 4)), ["4", null]);
});
test("a row a later plan took cannot be typed any more, and says what was", () => {
  assert.deepEqual(run(row("A", 2), "3", row("A", 2, false)), ["2", { was: "2", now: "2", typed: "3" }]);
});
