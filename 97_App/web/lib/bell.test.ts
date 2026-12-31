import assert from "node:assert/strict";
import test from "node:test";
import type { FreeJob, PendingActuals, RunRow } from "./api";
import { bellNotes, bellTasks, nowRead, pastPreviews } from "./bell.ts";

const run = (id: string, at: string, more: Partial<RunRow> = {}): RunRow => ({
  run_id: id, created_at: at, demand_file: "WEEK - 49 PLAN.xlsx", mode: "auto", per_day: "0", start_date: "", priority_first: "", nesting: "no", folder: "", status: "done", exit_code: "0", seconds: "90", excel: `${id}.xlsx`, release: "RELEASE OK", ...more,
});

test("the bell: nestings each, of the previews only the last, nothing that still runs, the newest first", () => {
  const n = bellNotes([
    run("P1", "2026-12-29T10:00:00"), run("P2", "2026-12-29T11:00:00"), run("N1", "2026-12-29T10:30:00", { nesting: "yes" }), run("N2", "2026-12-29T12:00:00", { nesting: "yes", status: "running" }),
  ], [], []);
  assert.deepEqual(n.map((x) => [x.id, x.title, x.when, x.read]), [["P2:done", "Week 49 is planned", "2026-12-29T11:01:30", false], ["N1:done", "Week 49 is nested", "2026-12-29T10:31:30", false]]);
  assert.equal(n[1].href, "/plans/view/?path=N1.xlsx");
});

test("the bell: a build that stopped leads to its log, one that failed its release check to the plan", () => {
  const [bad, stopped] = bellNotes([run("A", "2026-12-29T12:00:00", { nesting: "yes", status: "release_failed" }), run("B", "2026-12-29T11:00:00", { status: "failed", excel: "" })], [], []);
  assert.equal(bad.title, "Week 49 did not pass its release check");
  assert.deepEqual([stopped.title, stopped.href], ["The build of Week 49 stopped", "/new/#build-log"]);
});

test("the bell: a build stopped on request is no news", () => {
  assert.deepEqual(bellNotes([run("A", "2026-12-29T12:00:00", { nesting: "yes", status: "cancelled", excel: "" })], [], []), []);
});

test("the bell: trials, and a first visit begins with everything read", () => {
  const jobs = [{ id: "F1", created: "2026-12-29T09:00:00", method: "", lines: 1, pieces: 6, models: ["M"], state: "done", seconds: 5 }, { id: "F2", created: "2026-12-29T09:30:00", method: "", lines: 1, pieces: 6, models: ["M"], state: "running" }] as FreeJob[];
  assert.deepEqual(bellNotes([], jobs, null).map((x) => [x.id, x.read, x.body]), [["F1:done", true, "6 pieces of M"]]);
  assert.equal(bellNotes([], jobs, null)[0].href, "/nest/");
  assert.equal(bellNotes([run("N", "2026-12-29T09:00:00", { nest_of: "P", nesting: "yes", status: "running" }), run("P", "2026-12-29T08:00:00")], [], null)[0].body, "Its nesting is running");
});

test("what was read is kept once each, the newest last, and never without end", () => {
  assert.deepEqual(nowRead(["a", "b"], ["a", "c"]), ["b", "a", "c"]);
  assert.equal(nowRead(Array.from({ length: 400 }, (_, i) => String(i)), ["x"]).length, 300);
});

test("actual cuts that wait, with the day of their plan", () => {
  const [t] = bellTasks([{ plan_id: "R20261222-101500", source_plan: "WEEK - 48 PLAN.xlsx", rows: 3, units: 58, excel: "p.xlsx" }] as PendingActuals[]);
  assert.deepEqual([t.title, t.when, t.href], ["Enter the actual cuts of Week 48", "2026-12-22", "/plans/view/?path=p.xlsx&tab=actuals"]);
});

test("the previews before the last one are no news again when it is deleted, and a build that is not the last tells its reason itself", () => {
  const runs = [run("P2", "2026-12-29T11:00:00"), run("P1", "2026-12-29T10:00:00"), run("N1", "2026-12-29T09:00:00", { nesting: "yes", status: "failed", excel: "", error: "no plate" })];
  assert.deepEqual(pastPreviews(runs, []), ["P1:done"]);
  assert.deepEqual(pastPreviews(runs, ["P1:done"]), []);
  assert.equal(bellNotes(runs, [], [])[1].body, "no plate");
});
