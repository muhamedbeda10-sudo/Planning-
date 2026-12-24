"use client";

import Link from "next/link";
import { ArrowRight, Eye, Loader2 } from "lucide-react";
import { api, type Plan, type RunRow } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { num } from "@/lib/format";
import { planHref, planKpis } from "@/lib/plan";
import { Badge, ReleaseBadge } from "@/components/Badge";
import { ErrorState, TableFrame, TableSkeleton } from "@/components/DataTable";
import { EmptyState, Kpi, KpiStrip, SectionCard } from "@/components/primitives";

// Beda 03-12 two-step flow: picking a demand file (or a week sheet) builds the
// plan at once with the scheduler only (no nesting, fast). This card shows that
// build as a PREVIEW: the sheets to issue per day and thickness. Nesting is then
// generated on the plan page ("Generate nesting").

export type PreviewState =
  | { kind: "idle" }
  | { kind: "waiting"; why: string }
  | { kind: "running"; runId: string }
  | { kind: "done"; run: RunRow }
  | { kind: "failed"; run?: RunRow; error: string };

export function PlanPreview({ state, onRetry }: { state: PreviewState; onRetry: () => void }) {
  if (state.kind === "idle") return null;
  const run = state.kind === "done" ? state.run : null;
  return (
    <SectionCard icon={Eye}
      title={<span className="inline-flex items-center gap-2">Plan preview <Badge tone="info">PREVIEW</Badge></span>}
      description="Built at once from the file: scheduler only, no nesting. Sheets are the plan's own count before nesting."
      end={run?.excel ? <Link href={planHref(run.excel)} className="btn btn-secondary btn-sm">Open plan<ArrowRight size={13} aria-hidden /></Link> : undefined}>
      {state.kind === "waiting" ? <p className="text-sm text-muted inline-flex items-center gap-1.5"><Loader2 size={14} className="animate-spin" aria-hidden />{state.why}</p>
        : state.kind === "running" ? <EmptyState compact icon={<Loader2 size={18} className="animate-spin" aria-hidden />} title="Building the preview…" hint={<>Run <span className="ltr">{state.runId}</span> · about a minute</>} />
        : state.kind === "failed" ? <ErrorState title="The preview build failed" detail={state.error} onRetry={onRetry} />
        : run && run.excel ? <PreviewSheets path={run.excel} release={run.release} />
        : <ErrorState title="The preview made no plan file" detail="See the build log below." />}
    </SectionCard>
  );
}

/** Sheets to issue per day and thickness (material + mm; sheet sizes added together). */
function PreviewSheets({ path, release }: { path: string; release?: string }) {
  const plan = useApi(`plan:${path}`, () => api.plan(path));
  if (plan.error) return <ErrorState title="Could not read the preview plan" detail={plan.error} onRetry={plan.reload} />;
  if (!plan.data) return <TableSkeleton rows={4} cols={8} />;
  const p = plan.data;
  const k = planKpis(p);
  const { rows, days, dayTot, total } = pivot(p);
  return (
    <div className="space-y-3">
      <KpiStrip tight label="Preview figures">
        <Kpi label="Days" value={k.days} />
        <Kpi label="Complete sets" value={k.sets} />
        <Kpi label="Sheets to issue" value={num(k.issue)} sub={`Net ${num(k.net, 1)}`} />
        <Kpi label="Release check" value={<ReleaseBadge verdict={p.check.verdict ?? release ?? null} passed={p.check.passed} total={p.check.total} />} />
      </KpiStrip>
      <TableFrame maxHeight="360px" dense>
        <table aria-label="Preview: sheets to issue per day and thickness">
          <thead>
            <tr>
              <th className="start pin">Thickness</th>
              {days.map((d) => <th key={d} className="tabnum"><span className="ltr">{d}</span></th>)}
              <th>Total</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key}>
                <td className="start pin"><b className="tabnum">{r.thk} mm</b> <span className="text-muted text-xs">{r.material}</span></td>
                {days.map((d) => <td key={d} className={`tabnum ${r.byDay[d] ? "" : "cell-dim"}`}>{r.byDay[d] ? num(r.byDay[d]) : "·"}</td>)}
                <td className="tabnum font-bold">{num(r.total)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <td className="start pin">Total</td>
              {days.map((d) => <td key={d} className="tabnum">{num(dayTot[d] ?? 0)}</td>)}
              <td className="tabnum">{num(total)}</td>
            </tr>
          </tfoot>
        </table>
      </TableFrame>
    </div>
  );
}

function pivot(p: Plan) {
  const map = new Map<string, { key: string; material: string; thk: number; byDay: Record<string, number>; total: number }>();
  const dayTot: Record<string, number> = {};
  let total = 0;
  for (const d of p.days) {
    for (const r of p.issue[d] ?? []) {
      if (r.machine === "Total" || !r.issue) continue;
      const material = r.material ?? "", thk = r.thk ?? 0, key = `${thk}|${material}`;
      const row = map.get(key) ?? { key, material, thk, byDay: {}, total: 0 };
      row.byDay[d] = (row.byDay[d] ?? 0) + r.issue;
      row.total += r.issue;
      map.set(key, row);
      dayTot[d] = (dayTot[d] ?? 0) + r.issue;
      total += r.issue;
    }
  }
  const rows = [...map.values()].sort((a, b) => a.thk - b.thk || a.material.localeCompare(b.material));
  return { rows, days: p.days.filter((d) => dayTot[d]), dayTot, total };
}
