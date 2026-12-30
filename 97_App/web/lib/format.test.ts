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
  assert.equal(planTitle("Cutting_Plan_TX_WEEK-49PLAN_by_model-repeat_fill_v2.xlsx"), "Week 49 · Batch by model · 2");
  assert.equal(planTitle("Cutting_Plan_TX_WEEK-50PLAN_fit_nesting.xlsx"), "Week 50 · Fit the nesting");
  assert.equal(planTitle("Cutting_Plan_TX_W48_v3.xlsx"), "W48_v3");
});
