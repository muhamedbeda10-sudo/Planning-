import assert from "node:assert/strict";
import test from "node:test";
import type { RunRow } from "./api";
import { nestingOf, shownOf, type Started } from "./planBuild.ts";

const row = (id: string, status: string, more: Partial<RunRow> = {}): RunRow => ({
  run_id: id, created_at: "2026-12-30T10:00:00", demand_file: "WEEK - 49 PLAN.xlsx", mode: "auto", per_day: "0", start_date: "", priority_first: "", nesting: "no", folder: "", status, exit_code: "", seconds: "90", excel: status === "done" ? `${id}.xlsx` : "", release: "", ...more,
});
const mine = (more: Partial<Started> = {}): Started => ({ key: "a", runId: "R1", error: null, ...more });

test("nothing is shown before Build is pressed, and what was built goes with a changed input and comes back with it", () => {
  assert.deepEqual(shownOf(null, "a", []), { is: "none" });
  const runs = [row("R1", "done")];
  assert.equal(shownOf(mine(), "b", runs).is, "changed");
  assert.equal(shownOf(mine(), null, runs).is, "changed");
  assert.deepEqual(shownOf(mine(), "a", runs), { is: "done", run: runs[0] });
});

test("with other inputs the words go by what the last build came to: only a plan is said to come back", () => {
  const last = (s: Started, runs: RunRow[]) => { const x = shownOf(s, "b", runs); return x.is === "changed" && x.last; };
  assert.equal(last(mine(), [row("R1", "done")]), "plan");
  assert.equal(last(mine(), [row("R1", "running")]), "running");
  assert.equal(last(mine({ runId: null }), []), "running");
  assert.equal(last(mine(), [row("R1", "cancelled")]), "nothing");
  assert.equal(last(mine({ error: "refused" }), []), "nothing");
});

test("from the press to its end: started, running, then its plan, stopped, or why it failed", () => {
  assert.equal(shownOf(mine({ runId: null }), "a", []).is, "starting");
  assert.deepEqual(shownOf(mine(), "a", []), { is: "running", runId: "R1" });      // the list was read before it began
  assert.equal(shownOf(mine(), "a", [row("R1", "running")]).is, "running");
  assert.equal(shownOf(mine(), "a", [row("R1", "cancelled", { error: "Stopped on request before it was finished" })]).is, "stopped");
  assert.equal(shownOf(mine(), "a", [row("R1", "release_failed", { excel: "p.xlsx" })]).is, "done");
  assert.deepEqual(shownOf(mine(), "a", [row("R1", "failed", { error: "Build it again" })]), { is: "failed", error: "Build it again" });
  assert.match((shownOf(mine(), "a", [row("R1", "failed", { error: "build stopped (exit 1): plan.py" })]) as { error: string }).error, /build log/);
  assert.deepEqual(shownOf(mine({ runId: null, error: "busy" }), "a", []), { is: "failed", error: "busy" });
});

test("a build that is gone from the list was deleted, unless newer ones pushed it out", () => {
  const was = row("R1", "done"), newer = Array.from({ length: 30 }, (_, i) => row(`N${i}`, "done", { created_at: "2026-12-30T11:00:00" }));
  assert.deepEqual(shownOf(mine({ row: was }), "a", newer.slice(0, 3)), { is: "failed", error: "Its build was deleted." });
  assert.deepEqual(shownOf(mine({ row: was }), "a", newer), { is: "done", run: was });
});

test("the nesting that runs of the plan of a file: only its own, only while it runs", () => {
  const runs = [row("N1", "running", { nest_of: "R1" }), row("R1", "done"), row("R2", "done")];
  assert.equal(nestingOf(runs, "R1.xlsx"), "N1");
  assert.equal(nestingOf(runs, "R2.xlsx"), null);
  assert.equal(nestingOf([row("N1", "done", { nest_of: "R1" }), row("R1", "done")], "R1.xlsx"), null);
  assert.equal(nestingOf(undefined, "R1.xlsx"), null);
});
