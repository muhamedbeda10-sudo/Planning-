"use client";

import { useState } from "react";
import { Check, GitCompareArrows, Loader2 } from "lucide-react";
import { api, type CompareKpis, type CompareStartBody, type CompareStatus, type NestMethod, type PlanMethod } from "@/lib/api";
import { usePoll } from "@/lib/useApi";
import { num } from "@/lib/format";
import { Alert } from "@/components/primitives";
import { useToast } from "@/components/Toast";
import { NEST_METHODS, PLAN_METHODS } from "@/components/planner/Methods";

// Compare the methods (Beda 03-12, D079-D081): the same demand planned once per plan method (the four in parallel,
// scheduler only), each with the fast rough nesting preview of the four nesting methods = 16 combinations.
// Sheets are the rectangle preview before the true-shape nesting. Click a cell to use that plan + nesting method.

type PlanCol = { label: string; hint?: string; get: (k: CompareKpis) => number | null | undefined; better: "low" | "high"; digits?: number };
const PLAN_COLS: PlanCol[] = [
  { label: "Days", get: (k) => k.days, better: "low" },
  { label: "Sets / day", hint: "Complete sets per day (TN + TC + CF + CB of one unit)", get: (k) => k.complete_sets_per_day, better: "high", digits: 1 },
  { label: "Late", hint: "Units later than their cutting due day", get: (k) => k.late_units, better: "low" },
];

export function MethodCompare({ body, blocked, plan, nest, onPick }: {
  body: CompareStartBody | null; blocked?: string | null; plan: PlanMethod; nest: NestMethod; onPick: (p: PlanMethod, n: NestMethod) => void;
}) {
  const toast = useToast();
  const [st, setSt] = useState<CompareStatus | null>(null);
  const [starting, setStarting] = useState(false);
  const running = !!st?.running;
  usePoll(() => { if (st?.compare_id) api.compareStatus(st.compare_id).then(setSt, () => undefined); }, 3000, running);

  const start = async () => {
    if (!body) return;
    setStarting(true);
    try {
      const r = await api.compareStart(body);
      setSt(await api.compareStatus(r.compare_id));
    } catch (e) { toast((e as Error).message, true); }
    setStarting(false);
  };

  const rows = st?.rows ?? [];
  const row = (p: PlanMethod) => rows.find((x) => (x.plan_method ?? x.objective) === p);
  const all = rows.flatMap((r) => (r.nest ? Object.values(r.nest).map((t) => t.sheets) : []));
  const bestSheets = all.length ? Math.min(...all) : null;
  const bestCol = (c: PlanCol) => {
    const v = rows.map((r) => (r.kpis ? c.get(r.kpis) : null)).filter((x): x is number => typeof x === "number");
    return v.length < 2 ? null : c.better === "low" ? Math.min(...v) : Math.max(...v);
  };

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="btn btn-secondary btn-sm" onClick={start} disabled={!body || !!blocked || running || starting}
          title="Plans the same demand once per plan method, in parallel, each with the rough nesting of the four nesting methods">
          {running || starting ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <GitCompareArrows size={14} aria-hidden />}
          {running ? "Comparing…" : "Compare methods (4 × 4)"}
        </button>
        <span className="text-xs text-muted">{blocked ?? "Scheduler + rough nesting, about 1–3 minutes. Sheets before the true-shape nesting."}</span>
      </div>
      {rows.length > 0 && (
        <div className="dt" dir="ltr" data-dense>
          <table className="cmp-table" aria-label="Plan and nesting methods compared">
            <thead>
              <tr>
                <th className="start" scope="col">Plan method</th>
                {PLAN_COLS.map((c) => <th key={c.label} scope="col" title={c.hint}>{c.label}</th>)}
                {NEST_METHODS.map((n) => (
                  <th key={n.id} scope="col" title={`${n.title}: ${n.hint}. Sheets · scrap · programs`}>
                    <span className="inline-flex items-center gap-1"><n.icon size={13} aria-hidden /><span className="cmp-name">{n.title}</span></span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {PLAN_METHODS.map((p) => {
                const r = row(p.id);
                return (
                  <tr key={p.id}>
                    <th scope="row" className="start font-semibold" title={p.hint}>
                      <span className="inline-flex items-center gap-1"><p.icon size={13} aria-hidden />{p.title}</span>
                      {r?.running && <Loader2 size={12} className="animate-spin inline ms-1" aria-label="running" />}
                    </th>
                    {PLAN_COLS.map((c) => {
                      const v = r?.kpis ? c.get(r.kpis) : null, b = bestCol(c);
                      const on = typeof v === "number" && b !== null && Math.abs(v - b) < 1e-9;
                      return <td key={c.label} className={`tabnum ${on ? "cmp-best" : ""}`}>{r?.error ? <span className="text-bad-fg text-xs" title={r.error}>failed</span> : typeof v === "number" ? num(v, c.digits ?? 0) : "—"}</td>;
                    })}
                    {NEST_METHODS.map((n) => {
                      const t = r?.nest?.[n.id];
                      const chosen = plan === p.id && nest === n.id;
                      const best = t && bestSheets !== null && t.sheets === bestSheets;
                      return (
                        <td key={n.id} className={`tabnum ${best ? "cmp-best" : ""}`}>
                          {t ? (
                            <button type="button" className={`btn btn-sm ${chosen ? "btn-primary" : "btn-ghost"} tabnum`} aria-pressed={chosen}
                              title={`Use ${p.title} + ${n.title}: ${t.sheets} sheets (true-area bound ${t.lower_bound}), scrap ${t.scrap_pct}%, ${t.programs} programs`}
                              onClick={() => onPick(p.id, n.id)}>
                              {chosen && <Check size={12} aria-hidden />}{t.sheets}<span className="text-muted font-normal">· {num(t.scrap_pct, 1)}% · {t.programs}p</span>
                            </button>
                          ) : r?.error ? "" : "—"}
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {rows.some((r) => r.error) && <Alert tone="bad">One plan method failed; hover “failed” for the log.</Alert>}
      {rows.length > 0 && !running && (
        <p className="text-xs text-muted">Cells: sheets · scrap · programs (rough rectangles; the true-shape nest is typically ~5% fewer sheets). Best in green. Click a cell to use it.</p>
      )}
    </div>
  );
}
