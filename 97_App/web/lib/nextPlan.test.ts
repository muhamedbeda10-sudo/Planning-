import assert from "node:assert/strict";
import test from "node:test";
import type { PlanListItem, RunRow } from "./api";
import { daysOver, planToDecide, plansToAsk } from "./nextPlan.ts";

const plan = (path: string, mtime: number, verdict = "RELEASE OK (13/13)", app_run = true) => ({ path, name: path, mtime, app_run, check: { verdict, passed: 13, total: 13 } }) as PlanListItem;
const runs = [{ excel: "nested", nesting: "yes" }, { excel: "preview", nesting: "no" }] as RunRow[];
const yes = { ok: true }, no = { ok: false };

test("a plan that was nested before it was accepted: the plan under the nesting waits for the yes", () => {
  const ask = plansToAsk([plan("preview", 1), plan("nested", 2), plan("library", 3, undefined, false)], runs);
  assert.deepEqual(ask.map((p) => p.path), ["nested", "preview"]);
  assert.equal(planToDecide(ask, [no, yes])?.path, "preview");
  assert.equal(planToDecide(ask, [no, no]), null);
});
test("the newest plan held back by its release check wants a decision too", () => {
  const ask = plansToAsk([plan("preview", 1, "RELEASE NOT OK (12/13)")], runs);
  assert.equal(planToDecide(ask, [no])?.path, "preview");
  assert.equal(planToDecide([], []), null);
});
test("a plan whose last day is before today is over; its year is the one nearest to the day it was made", () => {
  const made = +new Date("2026-12-20T10:00:00") / 1000;
  assert.equal(daysOver(["5-Dec Sat", "10-Dec Thu"], made, new Date("2026-12-30T09:00:00")), true);
  assert.equal(daysOver(["28-Dec Mon", "30-Dec Wed"], made, new Date("2026-12-30T09:00:00")), false);
  assert.equal(daysOver(["31-Dec Thu", "2-Jan Sat"], made, new Date("2026-12-30T09:00:00")), false);
  assert.equal(daysOver(["31-Dec Thu", "2-Jan Sat"], made, new Date("2027-01-03T09:00:00")), true);
  assert.equal(daysOver([], made, new Date("2027-06-01T09:00:00")), false);
});
