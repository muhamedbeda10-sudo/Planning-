"use client";

import { Gauge } from "lucide-react";
import { api, type PreviewSheet } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { num } from "@/lib/format";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { SectionCard } from "@/components/primitives";
import { NEST_METHODS } from "@/components/planner/Methods";

// D081 the fast rough nesting of a plan preview (rectangles, seconds, no drawing): per expected sheet the day,
// machine, material + thickness + size, what is on it and the approximate use, plus the totals and the expected
// gap to the final true-shape nest. Generate nesting makes the real one.

const contents = (s: PreviewSheet) => s.parts.map((p) => `${p.model} ${p.assy} ${p.part} ×${p.qty}${p.pulled_from ? ` (from ${p.pulled_from})` : ""}`).join(" · ");

export function NestPreviewCard({ path }: { path: string }) {
  const pv = useApi(`nprev:${path}`, () => api.planNestPreview(path));
  const d = pv.data;
  if (pv.error) return <SectionCard icon={Gauge} tone={3} title="Rough nesting"><ErrorState detail={pv.error} onRetry={pv.reload} /></SectionCard>;
  if (!d) return <SectionCard icon={Gauge} tone={3} title="Rough nesting"><TableSkeleton rows={4} cols={6} /></SectionCard>;
  if (!d.available || !d.totals) return null;
  const t = d.totals, m = NEST_METHODS.find((x) => x.id === d.method);
  const cols: Col<PreviewSheet>[] = [
    { key: "day", label: "Day", className: "tabnum whitespace-nowrap" },
    { key: "machine", label: "Machine" },
    { key: "mat", label: "Sheet", className: "whitespace-nowrap", value: (s) => `${s.mat} ${num(s.thk, 1)} mm ${s.size}` },
    { key: "n", label: "#", num: true, value: (s) => s.n, render: (s) => <span className="tabnum ltr">{s.n}/{s.of}</span> },
    { key: "util", label: "Use %", num: true },
    { key: "layout", label: "Layout" },
    { key: "parts", label: "On the sheet", className: "start", value: contents, render: (s) => <span className="text-xs text-start line-clamp-2 min-w-[28ch] max-w-[80ch]" title={contents(s)}>{contents(s)}</span> },
  ];
  return (
    <SectionCard icon={Gauge} tone={3} title="Rough nesting (preview)"
      description={<>{m?.title ?? d.method}: <b className="tabnum">{t.sheets}</b> sheets (true-area bound {t.lower_bound}), scrap {num(t.scrap_pct, 1)}%, {t.programs} programs{t.pulled_pcs ? `, ${t.pulled_pcs} pieces pulled from later days` : ""}{d.seconds != null ? ` · ${num(d.seconds, 0)} s` : ""}. {t.expected_gap.note}.</>}>
      <DataGrid cards dense rows={d.sheets ?? []} columns={cols} rowKey={(s) => `${s.day}|${s.machine}|${s.mat}|${s.thk}|${s.size}|${s.n}`} exportName="rough_nesting"
        maxHeight="420px" emptyTitle="No sheets" label="Rough nesting sheets" />
    </SectionCard>
  );
}
