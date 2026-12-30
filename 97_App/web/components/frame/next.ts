import { api } from "@/lib/api";
import { planToDecide, plansToAsk } from "@/lib/nextPlan";

/** The plans, and which of them wants a decision now, asked of the server. */
export async function readNext() {
  const [all, status] = await Promise.all([api.plans(), api.runStatus().catch(() => null)]);
  const ask = plansToAsk(all, status?.runs ?? []), can = await Promise.all(ask.map((p) => api.acceptCheck(p.path)));
  const next = planToDecide(ask, can);
  return { all, newest: ask[0] as (typeof ask)[number] | undefined, next, ok: !!next && !!can[ask.indexOf(next)]?.ok };
}
