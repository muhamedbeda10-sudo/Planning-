// Run: npm test (node --test). Two screens on the actual cuts of one plan: the one that saves later loses nothing it typed.
import { test } from "node:test";
import assert from "node:assert/strict";
import type { ActualRow } from "./api.ts";
import { actualKey, mergeActuals } from "./actualsMerge.ts";

const row = (mo: string, cut: number | null, editable = true, carried_units = 0) =>
  ({ model: "M1", so: "S1", mo, assy: "CF", cut_units: cut ?? 0, entered: cut !== null, editable, carried_units }) as ActualRow;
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
  assert.deepEqual(run(row("A", null), "", row("A", 4)), ["4", { was: "", now: "4", typed: null, taken: false }]);
  assert.deepEqual(run(row("A", 2), "2", row("A", 0)), ["0", { was: "2", now: "0", typed: null, taken: false }]);
});
test("a row both changed keeps the typed figure beside the other", () => {
  assert.deepEqual(run(row("A", null), "3", row("A", 4)), ["3", { was: "", now: "4", typed: "3", taken: false }]);
  assert.deepEqual(run(row("A", 2), "", row("A", 4)), ["", { was: "2", now: "4", typed: "", taken: false }]);
});
test("the same figure on both is nothing to settle", () => {
  assert.deepEqual(run(row("A", null), "4", row("A", 4)), ["4", null]);
  assert.deepEqual(run(row("A", null), " 04", row("A", 4)), ["4", null]);
});
test("a row a later plan took cannot be typed any more, and says what was", () => {
  assert.deepEqual(run(row("A", 2), "3", row("A", 2, false)), ["2", { was: "2", now: "2", typed: "3", taken: true }]);
});
test("units a later plan took are marked though the figure is the same", () => {
  assert.deepEqual(run(row("A", 2), "2", row("A", 2, true, 1)), ["2", { was: "2", now: "2", typed: null, taken: true }]);
});
test("a second refusal in a row never offers the figure of the first", () => {
  const k = actualKey(row("A", 1));
  const first = mergeActuals([row("A", 1)], { [k]: "0" }, [row("A", 2)]);
  assert.deepEqual(first.changed[k], { was: "1", now: "2", typed: "0", taken: false });
  const twice = (now: number, typed = "0") => mergeActuals([row("A", 2)], { [k]: typed }, [row("A", now)], first.changed).changed[k] ?? null;
  assert.equal(twice(0), null);                                                                    // corrected there to the same figure
  assert.deepEqual(twice(3), { was: "1", now: "3", typed: "0", taken: false });
  assert.deepEqual(twice(2), { was: "1", now: "2", typed: "0", taken: false });                    // another row was the reason
  assert.deepEqual(twice(2, "2"), { was: "1", now: "2", typed: null, taken: false });              // the other figure was chosen
  const took = mergeActuals([row("A", 2)], { [k]: "2" }, [row("A", 2, true, 1)]);
  assert.equal(mergeActuals([row("A", 2, true, 1)], { [k]: "2" }, [row("A", 1, true, 1)], took.changed).changed[k].taken, true);
});
