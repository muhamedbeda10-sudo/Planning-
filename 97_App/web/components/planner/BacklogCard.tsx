"use client";

import { Inbox, Undo2 } from "lucide-react";
import { api, ASSY, type BacklogPlan, type BacklogRow } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { ASSY_NAME } from "@/lib/plan";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { EmptyState, Kpi, KpiStrip, Ltr, SectionCard } from "@/components/primitives";

// Backlog (Beda 03-12, rolling carry-over): the units an accepted plan did not
// really cut (its actual cuts, entered on the plan) stay open, and the next
// plan takes them first. Read only here.

export function BacklogCard() {
  const b = useApi("backlog", api.backlog);
  const d = b.data;
  const sum = d ? ASSY.reduce((a, x) => a + (d.total[x] ?? 0), 0) : 0;

  const planCols: Col<BacklogPlan>[] = [
    { key: "plan_id", label: "Plan", className: "code" },
    { key: "source_plan", label: "Plan file", render: (r) => <Ltr>{r.source_plan}</Ltr> },
    ...ASSY.map((a): Col<BacklogPlan> => ({ key: a, label: a, num: true, title: ASSY_NAME[a], className: `assy-${a}`, value: (r) => r.units[a] ?? 0 })),
    { key: "oldest_due", label: "Oldest due", className: "tabnum", value: (r) => r.oldest_due ?? "—" },
  ];
  const rowCols: Col<BacklogRow>[] = [
    { key: "model", label: "Bom", className: "code font-semibold" },
    { key: "so", label: "SO", className: "code" },
    { key: "mo", label: "MO", className: "code" },
    { key: "assy", label: "Assy", className: "font-bold" },
    { key: "open_units", label: "Open units", num: true },
    { key: "cut_pcs", label: "Cut already (pcs)", num: true, title: "Pieces of these units cut already (the cutting papers, an older plan's nesting): the next plan leaves them out", value: (r) => r.cut_pcs ?? 0 },
    { key: "due", label: "Due", className: "tabnum", value: (r) => r.due ?? "—" },
    { key: "plan_id", label: "From plan", className: "code" },
  ];

  return (
    <SectionCard icon={Undo2} title="Backlog" description="Open units of accepted plans (planned − actually cut). The next plan takes them first."
      end={d && sum > 0 ? <span className="text-xs text-muted tabnum">{sum} units{d.cut_pcs ? ` · ${d.cut_pcs} pcs cut already` : ""}</span> : undefined}>
      {b.error ? <ErrorState detail={b.error} onRetry={b.reload} />
        : !d ? <TableSkeleton rows={2} cols={6} />
        : d.plans.length === 0 && sum === 0 ? <EmptyState compact icon={Inbox} title="No backlog" hint="Every accepted plan was cut in full (by its actual cuts), so nothing is carried into the next plan." />
        : (
          <div className="space-y-3">
            <KpiStrip tight label="Backlog units per assembly">
              {ASSY.map((a) => <Kpi key={a} label={<><Ltr>{a}</Ltr> {ASSY_NAME[a]}</>} value={d.total[a] ?? 0} />)}
            </KpiStrip>
            <DataGrid rows={d.plans} columns={planCols} rowKey={(r) => r.plan_id} search={false} filters={false} dense maxHeight="240px" label="Backlog per plan" />
            {d.rows.length > 0 && (
              <details className="rounded-md border px-3 py-2">
                <summary className="cursor-pointer text-sm text-muted">Open rows ({d.rows.length})</summary>
                <div className="pt-2">
                  <DataGrid rows={d.rows} columns={rowCols} rowKey={(r, i) => `${r.plan_id}|${r.model}|${r.so}|${r.mo}|${r.assy}|${i}`} exportName="backlog" dense maxHeight="320px" label="Backlog rows" />
                </div>
              </details>
            )}
          </div>
        )}
    </SectionCard>
  );
}
