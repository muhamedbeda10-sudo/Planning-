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

/** An accepted plan that waits for its actual cuts: its name, and where they are entered. */
export const cutsDue = (w: PendingActuals) => ({ name: weekOf(w.source_plan) || w.plan_id, href: w.excel ? planHref(w.excel, "&tab=actuals") : "/" });
