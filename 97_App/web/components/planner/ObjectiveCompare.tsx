"use client";

import { useState } from "react";
import { Check, GitCompareArrows, Layers, Loader2, Package, Scale, Truck } from "lucide-react";
import { api, type CompareStartBody, type CompareStatus, type Preset, type SimKpis, type Weights } from "@/lib/api";
import { usePoll } from "@/lib/useApi";
import { num } from "@/lib/format";
import { Alert } from "@/components/primitives";
import { useToast } from "@/components/Toast";

// Compare the planning objectives (Beda 03-12): the same demand planned once per objective, the four in parallel
// (scheduler only: sheets are the area estimate, before nesting). Pick one to build with it.

const OBJ: { id: Preset; title: string; icon: typeof Scale }[] = [
  { id: "balanced", title: "Balanced", icon: Scale },
  { id: "delivery", title: "Due dates", icon: Truck },
  { id: "sets", title: "Complete sets", icon: Package },
  { id: "sheets", title: "Sheet use", icon: Layers },
];

type Row = { label: string; hint?: string; get: (k: SimKpis) => number | null; better: "low" | "high"; digits?: number; pct?: boolean };
const ROWS: Row[] = [
  { label: "Days", get: (k) => k.days, better: "low" },
  { label: "Complete sets", get: (k) => k.sets, better: "high" },
  { label: "Sets / day", get: (k) => (k.days ? k.sets / k.days : null), better: "high", digits: 1 },
  { label: "Sheets to issue", get: (k) => k.issued, better: "low" },
  { label: "Scrap (sheets)", hint: "Empty part of the last sheet of every block (estimate)", get: (k) => k.waste, better: "low", digits: 1 },
  { label: "Sheet use", hint: "Net ÷ issued (estimate)", get: (k) => (k.issued ? (100 * k.net) / k.issued : null), better: "high", digits: 1, pct: true },
  { label: "Late units", get: (k) => k.late_units, better: "low" },
  { label: "Max days late", get: (k) => k.max_late_days, better: "low" },
  { label: "Avg set day", hint: "Average day a set completes (lower = earlier)", get: (k) => k.avg_set_day, better: "low", digits: 1 },
];

export function ObjectiveCompare({ body, blocked, value, onPick }: {
  body: CompareStartBody | null; blocked?: string | null; value: Weights; onPick: (p: Preset) => void;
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
  const best = (row: Row) => {
    const v = rows.map((r) => (r.kpis ? row.get(r.kpis) : null)).filter((x): x is number => x !== null);
    if (v.length < 2) return null;
    return row.better === "low" ? Math.min(...v) : Math.max(...v);
  };
  const fmt = (row: Row, v: number | null) => (v === null ? "—" : `${num(v, row.digits ?? 0)}${row.pct ? "%" : ""}`);

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="btn btn-secondary btn-sm" onClick={start} disabled={!body || !!blocked || running || starting}
          title="Plans the same demand once per objective, in parallel, and shows the results side by side">
          {running || starting ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <GitCompareArrows size={14} aria-hidden />}
          {running ? "Comparing…" : "Compare objectives"}
        </button>
        <span className="text-xs text-muted">{blocked ?? "Scheduler only, about 1–3 minutes. Sheets are the estimate before nesting."}</span>
      </div>
      {rows.length > 0 && (
        <div className="dt" dir="ltr" data-dense>
          <table className="cmp-table" aria-label="Objectives compared">
            <thead>
              <tr>
                <th className="start">Objective</th>
                {OBJ.map((o) => {
                  const r = rows.find((x) => x.objective === o.id);
                  return (
                    <th key={o.id} scope="col" title={o.title}>
                      <span className="inline-flex items-center gap-1"><o.icon size={13} aria-hidden /><span className="cmp-name">{o.title}</span></span>
                      {r?.running && <Loader2 size={12} className="animate-spin inline ms-1" aria-label="running" />}
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {ROWS.map((row) => {
                const b = best(row);
                return (
                  <tr key={row.label}>
                    <th scope="row" className="start text-muted font-semibold" title={row.hint}>{row.label}</th>
                    {OBJ.map((o) => {
                      const r = rows.find((x) => x.objective === o.id);
                      const v = r?.kpis ? row.get(r.kpis) : null;
                      const on = b !== null && v !== null && Math.abs(v - b) < 1e-9;
                      return <td key={o.id} className={`tabnum ${on ? "cmp-best" : ""}`}>{r?.error ? <span className="text-bad-fg text-xs" title={r.error}>failed</span> : fmt(row, v)}</td>;
                    })}
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr>
                <th className="start" />
                {OBJ.map((o) => {
                  const r = rows.find((x) => x.objective === o.id);
                  const on = value === o.id;
                  return (
                    <td key={o.id}>
                      <button type="button" className={`btn btn-sm ${on ? "btn-primary" : "btn-secondary"}`} disabled={!r?.kpis} onClick={() => onPick(o.id)} aria-pressed={on}>
                        {on ? <><Check size={13} aria-hidden />Chosen</> : "Use"}
                      </button>
                    </td>
                  );
                })}
              </tr>
            </tfoot>
          </table>
        </div>
      )}
      {rows.some((r) => r.error) && <Alert tone="bad">One objective failed to plan; hover “failed” for the log.</Alert>}
      {rows.length > 0 && !running && <p className="text-xs text-muted">Best value per row in green. The plan build nests the chosen plan afterwards, so its final sheets can differ.</p>}
    </div>
  );
}
