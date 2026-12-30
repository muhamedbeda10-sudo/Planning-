import assert from "node:assert/strict";
import test from "node:test";
import type { PlanListItem, RunRow } from "./api";
import { planToDecide, plansToAsk } from "./nextPlan.ts";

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
