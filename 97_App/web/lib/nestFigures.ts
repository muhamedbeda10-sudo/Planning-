// #699 the plan's sheets and plate use as the operator meets them, shown beside the scheduler's estimate (planKpis in
// plan.ts, Beda 14-12: both side by side). Pure, tested in nestFigures.test.ts.
import type { NestPreview, Nesting } from "./api.ts";

/** the real nesting when the plan is nested (its issued sheets and the use of them), else the rough nesting preview;
 *  null = neither yet */
export function nestFigures(nest: Nesting | null | undefined, pv: NestPreview | null | undefined): { source: "nesting" | "preview"; sheets: number; use: number | null } | null {
  if (nest?.available) return { source: "nesting", sheets: nest.total.issue_sheets, use: nest.total.util_issued_pct };
  if (pv?.available && pv.totals) return { source: "preview", sheets: pv.totals.sheets, use: pv.totals.util_pct };
  return null;
}
