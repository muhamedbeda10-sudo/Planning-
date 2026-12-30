import assert from "node:assert/strict";
import { test } from "node:test";
import { weekOver, buildDaysValid, dayUnitsBody, dayUnitsValid, defaultDayUnits, FIT_DEFAULT, fitValid, leadValid, nestTitle } from "./planInputs.ts";

test("an empty box is not valid, and never 0", () => {
  assert.equal(leadValid(NaN), false);
  assert.equal(buildDaysValid({ mode: "first", n: NaN }), false);
  assert.equal(fitValid({ ...FIT_DEFAULT, sheets_per_day: NaN }), false);
  assert.equal(fitValid({ ...FIT_DEFAULT, change_min: NaN }), false);
  assert.equal(dayUnitsValid({ ...defaultDayUnits(), TN: NaN }), false);
});

test("the limits themselves are allowed, one past them is not", () => {
  assert.deepEqual([-1, 0, 30, 31, 1.5].map(leadValid), [false, true, true, false, false]);
  assert.deepEqual([0, 1, 31, 32].map((n) => buildDaysValid({ mode: "first", n })), [false, true, true, false]);
  assert.deepEqual([0, 1, 500, 501].map((n) => fitValid({ ...FIT_DEFAULT, sheets_per_day: n })), [false, true, true, false]);
  assert.deepEqual([-1, 0, 120, 121].map((n) => fitValid({ ...FIT_DEFAULT, change_min: n })), [false, true, true, false]);
  assert.deepEqual([-1, 0, 1000, 1001].map((n) => dayUnitsValid({ ...defaultDayUnits(), TN: n })), [false, true, true, false]);
  assert.equal(dayUnitsValid({ TN: 0, CB: 0, TC: 0, CF: 0 }), false);
  assert.equal(buildDaysValid({ mode: "week" }), true);
});

test("the day's units are sent only where they differ from 30", () => {
  assert.equal(dayUnitsBody(defaultDayUnits()), null);
  assert.deepEqual(dayUnitsBody({ ...defaultDayUnits(), TN: 25, CB: 0 }), { default: 30, TN: 25, CB: 0 });
});

test("a nesting keeps the name of the way it was made", () => {
  assert.deepEqual([undefined, "repeat_fill", "hybrid", "other"].map(nestTitle), ["Repeat + fill", "Repeat + fill", "Full hybrid", "other"]);
});

test("a first day after the file's last oven day is said at once, and the whole quantity is still open", () => {
  const w = { sheet: "WEEK-50", oven_days: ["2026-12-14", "2026-12-17"] };
  assert.match(weekOver(w, "2026-12-31", { mode: "week" })!, /^WEEK-50 ended on /);
  assert.ok(weekOver(w, "2026-12-18", { mode: "first", n: 2 }));
  assert.equal(weekOver(w, "2026-12-17", { mode: "week" }), null);
  assert.equal(weekOver(w, "2026-12-31", { mode: "all" }), null);
  assert.equal(weekOver(undefined, "2026-12-31", { mode: "week" }), null);
});
