import { test } from "node:test";
import assert from "node:assert/strict";
import { planTitle, releaseState, stamp } from "./format.ts";

test("release filters are mutually exclusive and fail closed", () => {
  assert.equal(releaseState({}), "none");
  assert.equal(releaseState({ verdict: "RELEASE NOT OK" }), "blocked");
  assert.equal(releaseState({ verdict: "RELEASE OK (3/4)" }), "blocked");
  assert.equal(releaseState({ verdict: "RELEASE OK", passed: 1, total: 2 }), "blocked");
  assert.equal(releaseState({ verdict: "RELEASE OK (3/3)" }), "ok");
});

test("a workbook's time of coming in reads as a time", () => {
  assert.equal(stamp("2026-12-29_163833"), "29-Dec 16:38");
  assert.equal(stamp("2026-12-29T16:41:01"), "29-Dec 16:41");
});

test("a plan's name as a person says it; a name made another way stays", () => {
  assert.equal(planTitle("Cutting_Plan_TX_WEEK-49PLAN_by_model-repeat_fill_v2.xlsx"), "Week 49 · One model at a time · version 2");
  assert.equal(planTitle("Cutting_Plan_TX_WEEK-50PLAN_fit_nesting.xlsx"), "Week 50 · By sheets a day");
  assert.equal(planTitle("Cutting_Plan_TX_WEEK-50_manual-repeat_fill_nest_v1.xlsx"), "Week 50 · Placed by hand · nested");
  assert.equal(planTitle("Cutting_Plan_TX_Another_demand_fit_nesting-repeat_fill_v1.xlsx"), "Another demand · By sheets a day");
  const said = (x: string) => planTitle(`Cutting_Plan_TX_WEEK-50_${x}_v1.xlsx`);
  assert.equal(said("fit_nesting-repeat_fill_replan"), "Week 50 · By sheets a day · planned again");
  assert.equal(said("by_model-repeat_fill_all"), "Week 50 · One model at a time · whole quantity");
  assert.equal(said("by_model-repeat_fill_d3"), "Week 50 · One model at a time · first 3 days");
  assert.equal(said("by_model-repeat_fill_d1"), "Week 50 · One model at a time · first day");
  assert.equal(said("by_model-repeat_fill_1d1214_nest"), "Week 50 · One model at a time · 1 day · nested");
  assert.equal(planTitle("Cutting_Plan_TX_W48_v3.xlsx"), "W48_v3");
});
