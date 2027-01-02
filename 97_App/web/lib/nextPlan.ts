import type { PendingActuals, PlanListItem, RunRow } from "./api";
import { planHref, releaseState, weekOf } from "./format.ts";

// The plan that wants a decision, one rule for the cards on Plans, the page's story and the weekly round.

/** The app's own plans, the newest first. */
const built = (plans: PlanListItem[]) => plans.filter((p) => p.app_run).sort((a, b) => b.mtime - a.mtime);
export const isPreview = (p: PlanListItem, runs: RunRow[]) => runs.some((r) => r.excel === p.path && r.nesting === "no");

/** The plans to ask whether they can be accepted, the newest first: a nesting is a plan of its own in the list, newer than the
 *  plan it nests, and it is that plan which is accepted. */
export function plansToAsk(plans: PlanListItem[], runs: RunRow[]): PlanListItem[] {
  const all = built(plans), under = all.find((p) => isPreview(p, runs));
  return [...new Set([all[0], under])].filter((p) => p !== undefined);
}
/** Of these the one that waits for a yes, or the newest where its release check holds it back. */
export const planToDecide = (asked: PlanListItem[], can: { ok: boolean }[]): PlanListItem | null =>
  asked.find((_, i) => can[i]?.ok) ?? (asked[0] && releaseState(asked[0].check) === "blocked" ? asked[0] : null);

/** The plan's last day is before today: it can still be accepted, to enter what was cut, but there is nothing left to plan with it.
 *  A plan's days are written without their year ("5-Dec Sat"): it is the one nearest to the day the plan was made. */
export function daysOver(days: string[], mtime: number, today = new Date()): boolean {
  const made = new Date(mtime * 1000), text = days.at(-1)?.split(" ")[0];
  if (!text) return false;      // no day: a browser reads a year alone as its first of January
  const near = [-1, 0, 1].map((y) => new Date(`${text}-${made.getFullYear() + y} 23:59:59`.replace(/-/g, " "))).filter((d) => !Number.isNaN(+d)).sort((a, b) => Math.abs(+a - +made) - Math.abs(+b - +made))[0];
  return !!near && near < today;
}

/** An accepted plan that waits for its actual cuts: its name, and where they are entered. */
export const cutsDue = (w: PendingActuals) => ({ name: weekOf(w.source_plan) || w.plan_id, href: w.excel ? planHref(w.excel, "&tab=actuals") : "/" });
