import type { FreeJob, PendingActuals, RunRow } from "./api";
import { planHref, weekOf } from "./format.ts";
import { cutsDue } from "./nextPlan.ts";

// What the bell tells: a build or a nesting that ended, and over it the actual cuts that wait. What was read is kept in this
// browser, by the names of the notes.

export interface BellNote { id: string; title: string; body?: string; when: string; read: boolean; href: string; preview?: boolean }
const MOST = 12, KEPT = 300;

/** When it ended, by the server's clock as everywhere in the planner: the time it began, and how long it took. */
const endedAt = (began: string, seconds?: number | string) => {
  const at = new Date(`${began.slice(0, 19)}Z`), s = Number(seconds) || 0;
  return Number.isNaN(at.getTime()) ? began : new Date(at.getTime() + s * 1000).toISOString().slice(0, 19);
};

const idOf = (r: RunRow) => `${r.run_id}:${r.status}`;
function ofRun(r: RunRow, last: boolean, nesting: boolean): Omit<BellNote, "read"> {
  const nest = r.nesting === "yes", preview = !nest, what = `${weekOf(r.demand_file) || r.demand_file || r.run_id}`, when = endedAt(r.created_at, r.seconds);
  const id = idOf(r);
  if (r.excel && r.status === "done") return { id, when, preview, title: nest ? `${what} is nested` : `${what} is planned`, body: nest ? "Its drawings and DXF files are ready" : nesting ? "Its nesting is running" : "A preview, not nested yet", href: planHref(r.excel) };
  if (r.excel) return { id, when, preview, title: `${what} did not pass its release check`, body: "It cannot be accepted", href: planHref(r.excel) };
  return { id, when, preview, title: `The ${nest ? "nesting" : "build"} of ${what} stopped`, body: last || !r.error ? "The build log says why" : r.error, href: "/new/#build-log" };
}

/** One that was stopped on request is no news: the person did it. */
const ended = (runs: RunRow[]) => runs.filter((r) => r.status !== "running" && r.status !== "cancelled").sort((a, b) => b.created_at.localeCompare(a.created_at));
/** The previews before the last one: they are over, and no news again when the last one is deleted. */
export const pastPreviews = (runs: RunRow[], read: readonly string[]) => ended(runs).filter((r) => r.nesting !== "yes").slice(1).map(idOf).filter((id) => !read.includes(id));

/** The newest first. A week is tried in several previews: only the last one of them is told. */
export function bellNotes(runs: RunRow[], jobs: FreeJob[], read: readonly string[] | null): BellNote[] {
  const over = ended(runs), preview = over.find((r) => r.nesting !== "yes");
  const free = jobs.filter((j) => j.state === "done" || j.state === "failed").map((j) => ({
    id: `${j.id}:${j.state}`, when: endedAt(j.created, j.seconds), title: j.state === "done" ? "A trial is ready" : "A trial stopped",
    body: j.state === "done" ? `${j.pieces} pieces of ${j.models.join(", ")}` : j.error, href: "/nest/",
  }));
  return [...over.filter((r) => r.nesting === "yes" || r === preview).map((r) => ofRun(r, r.run_id === runs[0].run_id, runs.some((x) => x.status === "running" && x.nest_of === r.run_id))), ...free]
    .sort((a, b) => b.when.localeCompare(a.when)).slice(0, MOST).map((n) => ({ ...n, read: read === null || read.includes(n.id) }));
}

/** What is kept once these were read: the newest last, and never without end. */
export const nowRead = (read: readonly string[] | null, ids: string[]) => [...(read ?? []).filter((x) => !ids.includes(x)), ...ids].slice(-KEPT);

/** An accepted plan that waits for its actual cuts stands in the bell until they are in. Its day is the one its plan was built
 *  on (`R20261229-164101`), and the words before it say so. */
export const bellTasks = (pending: PendingActuals[]) => pending.map((w) => ({
  id: `cuts:${w.plan_id}`, title: `Enter the actual cuts of ${cutsDue(w).name}`, body: `${w.units} units. The next plan waits for them. Its plan was built on`,
  when: /^R(\d{4})(\d\d)(\d\d)/.exec(w.plan_id)?.slice(1).join("-") ?? "", href: cutsDue(w).href,
}));
