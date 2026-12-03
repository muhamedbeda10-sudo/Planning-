"use client";

import type { ReactNode } from "react";
import { Badge } from "@/components/Badge";

// The dashboards' shared parts (Production-Control components/charts/kit):
// the validated categorical palette, a chart card, a legend, a tooltip shell
// and a change badge.

export const CAT = ["var(--viz-1)", "var(--viz-2)", "var(--viz-3)", "var(--viz-4)", "var(--viz-5)", "var(--viz-6)"] as const;
export const OTHER = "var(--viz-other)";
export const catColor = (i: number) => (i >= 0 && i < CAT.length ? CAT[i] : OTHER);

export function ChartCard({ title, sub, right, className = "", children }: { title: ReactNode; sub?: ReactNode; right?: ReactNode; className?: string; children: ReactNode }) {
  return (
    <section className={`section-card p-4 min-w-0 ${className}`}>
      <div className="flex flex-wrap items-start justify-between gap-2 mb-3">
        <div className="min-w-0">
          <h3 className="section-title">{title}</h3>
          {sub && <p className="text-xs text-muted mt-0.5">{sub}</p>}
        </div>
        {right && <div className="flex flex-wrap items-center gap-2 min-w-0 max-w-full">{right}</div>}
      </div>
      {/* recharts measures and places its tooltip left-to-right */}
      <div dir="ltr">{children}</div>
    </section>
  );
}

export function Legend({ items }: { items: { label: string; color: string; value?: string; line?: boolean }[] }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
      {items.map((it) => (
        <li key={it.label} className="inline-flex items-center gap-1.5">
          <span className={it.line ? "inline-block w-4 h-0.5 rounded" : "inline-block w-2.5 h-2.5 rounded-sm"} style={{ background: it.color }} aria-hidden />
          <span>{it.label}</span>
          {it.value && <span className="font-bold tabnum">{it.value}</span>}
        </li>
      ))}
    </ul>
  );
}

export function TipBox({ title, rows }: { title: ReactNode; rows: { label: string; value: string; color?: string }[] }) {
  return (
    <div className="bg-surface border rounded-lg shadow-md px-3 py-2 text-xs min-w-[10rem] max-w-[18rem]" dir="ltr">
      <div className="font-bold mb-1">{title}</div>
      {rows.map((r) => (
        <div key={r.label} className="flex items-center gap-2">
          {r.color && <span className="inline-block w-2 h-2 rounded-sm" style={{ background: r.color }} />}
          <span className="text-muted flex-1">{r.label}</span>
          <span className="font-extrabold tabnum">{r.value}</span>
        </div>
      ))}
    </div>
  );
}

/** A change as a badge — "▲ 3", "▼ 12" — green where it is good news, red where bad. */
export function DeltaChip({ value, unit = "", up, digits = 1 }: { value: number; unit?: string; up?: "good" | "bad"; digits?: number }) {
  const r = Math.round(value * 10 ** digits) / 10 ** digits;
  const arrow = r > 0 ? "▲" : r < 0 ? "▼" : "•";
  const tone = !up || r === 0 ? "neutral" : (r > 0) === (up === "good") ? "success" : "danger";
  return <Badge tone={tone} className="tabnum"><span className="ltr">{arrow} {Math.abs(r).toLocaleString("en-US")}{unit}</span></Badge>;
}

/** Recharts tooltip content in the house look. */
export function rechartsTip(format: (v: number) => string = (v) => v.toLocaleString("en-US", { maximumFractionDigits: 2 })) {
  return function Tip({ active, payload, label }: { active?: boolean; payload?: readonly { name?: unknown; value?: unknown; color?: string }[]; label?: unknown }) {
    if (!active || !payload?.length) return null;
    return <TipBox title={label === undefined ? "" : String(label)} rows={payload.map((p) => ({ label: String(p.name ?? ""), value: format(Number(p.value ?? 0)), color: p.color }))} />;
  };
}
