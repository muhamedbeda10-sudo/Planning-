import { test } from "node:test";
import assert from "node:assert/strict";
import { buildStep, cameText, changedSettings, fileLabel, fileName, leftOutRows, leftOutWhy, sortWarnings, type Settings } from "./newPlan.ts";
import { defaultDayUnits, FIT_DEFAULT } from "./planInputs.ts";

test("a file is called by its week, or by its own name, never by its id", () => {
  assert.equal(fileName("2026-12-30_144001__WEEK - 49 PLAN.xlsx"), "WEEK - 49 PLAN.xlsx");
  assert.equal(fileLabel("WEEK - 49 PLAN.xlsx"), "Week 49");
  assert.equal(fileLabel("Demand_week_2_copy.xlsm"), "Demand_week_2_copy");
  assert.equal(fileLabel("urgent orders.XLSM"), "urgent orders");
  assert.equal(cameText("2026-12-30_144001"), "30 Dec 14:40");
  assert.equal(cameText("2026-03-05T09:07:00"), "5 Mar 09:07");
  assert.equal(cameText("yesterday"), "yesterday");
});

test("only a warning known as 'left out' leaves the rest; an unknown one is never dropped", () => {
  const warnings = [
    "3 rows left out, model not in the library: A1, B2",
    "2 rows left out, no oven day and no balance remark: C3 (M1), D4",
    "Models with every cell blank (finished), left out of the plan: E5, F6",
    "4 models are PARTIAL in the library (some part sizes estimated; listed in the plan flags)",
    "row 7 X1 M9: 2 balances in the remark, each planned: ...",
    "something the server says tomorrow, 3 rows left out",
  ];
  const s = sortWarnings(warnings);
  assert.deepEqual(s.leftOut, warnings.slice(0, 3));
  assert.deepEqual(s.other, warnings.slice(3));
});

test("a sheet that was not read whole is told apart from what a plan leaves out", () => {
  const lost = ["The rows read do not add up to WEEK-52's Total row: units 612 in the sheet, 482 read", "row 25 PF01/MO/1: 40 units left out, the row has no BOM"];
  const s = sortWarnings(["row 23 A1: a balance remark not understood: 'x'", ...lost]);
  assert.deepEqual(s.notRead, lost); assert.equal(s.other.length, 1); assert.equal(s.leftOut.length, 0);
});

test("the orders left out, each with its reason", () => {
  const weekly = { sheet: "WEEK-49", sheets: [], week: 49, oven_days: [], orders: 0, balances: 0,
    undated: [{ model: "C3", mo: "M1", row: 9 }], not_in_library: [{ model: "A1", mo: "M2", row: 4 }] };
  const rows = leftOutRows({ weekly, warnings: [] });
  assert.deepEqual(rows.map((r) => [r.model, r.why]), [["C3", "No oven day"], ["A1", "Not in the library"]]);
  assert.equal(leftOutWhy(rows), "1 no oven day, 1 not in the library");
  assert.equal(leftOutWhy(rows.slice(0, 1)), "The file gives them no oven day");
  const blank = leftOutRows({ warnings: ["Models with every cell blank (finished), left out of the plan: E5, F6"] });
  assert.deepEqual(blank.map((r) => [r.model, r.why]), [["E5", "Every cell blank (finished)"], ["F6", "Every cell blank (finished)"]]);
  assert.deepEqual(leftOutRows({ warnings: [] }), []);
});

test("the step of a build from its log; a line not known changes nothing", () => {
  const lines = [
    "  [/data/90_Plans/TX_APP_1/make_demand.py rates 1 s] exit 0",
    "  [plan.py 7 s] exit 0",
    "  [batch_study.py /data/90_Plans/TX_APP_1/_run/plan/L_rates.pkl /data/out 134 s] exit 0",
    "  [/data/90_Plans/TX_APP_1/make_demand.py 1 s] exit 0",
    "inputs fingerprint: a59e | schedule: 8dc7",
    "step: the workbook",
  ];
  assert.equal(buildStep(""), 0);
  assert.equal(buildStep("something new\n"), 0);
  assert.equal(buildStep(lines[0]), 0);
  assert.equal(buildStep(lines.slice(0, 2).join("\n")), 1);
  assert.equal(buildStep(lines.slice(0, 3).join("\n")), 1);
  assert.equal(buildStep(lines.slice(0, 4).join("\n")), 2);
  assert.equal(buildStep(lines[4]), 2);
  assert.equal(buildStep(lines.join("\n")), 3);
  assert.equal(buildStep([...lines.slice(0, 2), "a step: not at the start"].join("\n")), 1);
});

test("the settings that differ from the usual ones are named and counted", () => {
  const usual: Settings = { method: "by_model", lead: 4, days: { mode: "week" }, units: defaultDayUnits(), first: ["A"], usualFirst: ["A"], tracker: false, whatIf: false, fit: FIT_DEFAULT };
  assert.deepEqual(changedSettings(usual), []);
  assert.deepEqual(changedSettings({ ...usual, lead: 6, units: { ...defaultDayUnits(), TN: 25 } }), ["Cutting lead 6 days", "Units a day: TN 25"]);
  assert.deepEqual(changedSettings({ ...usual, days: { mode: "first", n: 1 }, first: [], tracker: true, whatIf: true }),
    ["The first 1 day only", "No model is cut first", "Plan Tracker given", "What-if changes"]);
  const fit = { ...FIT_DEFAULT, sheets_per_day: 80, orders_first: [{ model: "A", so: "1", mo: "2" }] };
  assert.deepEqual(changedSettings({ ...usual, fit }), [], "settings of another method do not count");
  assert.deepEqual(changedSettings({ ...usual, method: "fit_nesting", fit }), ["80 sheets a day", "1 order first"]);
});
