import type { RunRow } from "./api";

// New plan starts a build only when Build is pressed. The page keeps the last one it started, with the inputs it was started for
// (`key`), and shows what it gave only beside those inputs: a change takes it away, and it comes back when they come back.

/** The build the page started. `row` is its row as the list of builds last had it. */
export interface Started { key: string; runId: string | null; error: string | null; row?: RunRow; /** it goes on into its nesting */ nest?: boolean }
/** `changed`: the inputs are others than those of the last build; `last` = what that one is, for the words beside it: a plan that comes
 *  back with its inputs, a build that still runs, or nothing to come back to. */
export type Shown = { is: "none" | "starting" | "stopped" } | { is: "changed"; last: "plan" | "running" | "nothing" } | { is: "running"; runId: string } | { is: "done"; run: RunRow } | { is: "failed"; error: string };

/** The nesting that runs now of the plan of this file, else none. */
export function nestingOf(runs: readonly RunRow[] | undefined, excel: string): string | null {
  const plan = runs?.find((r) => r.excel === excel)?.run_id;
  return (plan && runs?.find((r) => r.status === "running" && r.nest_of === plan)?.run_id) || null;
}

/** The list holds this many builds: an older one leaves it without being deleted (runner.status). */
const LISTED = 30;

export function shownOf(started: Started | null, key: string | null, runs: readonly RunRow[] | null): Shown {
  if (!started) return { is: "none" };
  if (started.key !== key) {
    const was = shownOf(started, started.key, runs).is;
    return { is: "changed", last: was === "done" ? "plan" : was === "running" || was === "starting" ? "running" : "nothing" };
  }
  if (started.error) return { is: "failed", error: started.error };
  if (!started.runId) return { is: "starting" };
  const listed = runs?.find((r) => r.run_id === started.runId), was = started.row;
  const pushedOut = !!was && was.status !== "running" && !!runs && runs.length >= LISTED && was.created_at < (runs.at(-1)?.created_at ?? "");
  const row = listed ?? (pushedOut ? was : undefined);
  if (!row && was) return { is: "failed", error: "Its build was deleted." };
  if (!row || row.status === "running") return { is: "running", runId: started.runId };
  if (row.status === "cancelled") return { is: "stopped" };
  if (row.status === "done" || (row.status === "release_failed" && row.excel)) return { is: "done", run: row };
  return { is: "failed", error: row.error && !row.error.startsWith("build stopped") ? row.error : "The build stopped with an error. The build log says where." };      // cut by a restart: its log is gone
}
