"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowRight, Download, FolderKanban, PlusCircle, RefreshCw, Search, Shapes, Sparkles } from "lucide-react";
import { api, type PlanListItem } from "@/lib/api";
import { useApi, usePoll } from "@/lib/useApi";
import { bytes, fromEpoch, num, pct, planLabel, releaseState } from "@/lib/format";
import { dayStats, planHref, planKpis } from "@/lib/plan";
import { Badge, ReleaseBadge } from "@/components/Badge";
import { DeleteButton } from "@/components/ConfirmDelete";
import { ChartCard, Legend, rechartsTip } from "@/components/charts/kit";
import { DataGrid, ErrorState, type Col } from "@/components/DataTable";
import { EmptyState, Kpi, KpiStrip, Ltr, PageTitle } from "@/components/primitives";

type Src = "all" | "app" | "other";
type Rel = "all" | "ok" | "blocked" | "none";

export default function Plans() {
  const router = useRouter();
  const exportCsv = useRef<() => void>(null);
  const plans = useApi("plans", api.plans);
  const [src, setSrc] = useState<Src>("all");
  const [rel, setRel] = useState<Rel>("all");
  const [query, setQuery] = useState("");
  const reset = () => { setSrc("all"); setRel("all"); setQuery(""); };
  const matches = useMemo(() => {
    const term = query.trim().toLowerCase();
    return (plans.data ?? []).filter((p) =>
      (src === "all" || (src === "app") === !!p.app_run) &&
      [p.name, planLabel(p.name), p.folder].some((v) => v.toLowerCase().includes(term))
    ).sort((a, b) => b.mtime - a.mtime);
  }, [plans.data, src, query]);
  const counts = { all: matches.length, ok: 0, blocked: 0, none: 0 };
  for (const p of matches) counts[releaseState(p.check)]++;
  const rows = rel === "all" ? matches : matches.filter((p) => releaseState(p.check) === rel);
  const latest = rows[0];
  const plan = useApi(latest ? `plan:${latest.path}:${latest.mtime}` : null, () => api.plan(latest!.path));
  const nest = useApi(latest ? `nest:${latest.path}:${latest.mtime}` : null, () => api.nesting(latest!.path));
  const runs = useApi("runs", api.runStatus);
  // laptop test 03-12: a finished build kept showing "Running" until F5. Poll the builds (often while one runs, else
  // now and then, so a build started in another tab shows up too); when a build ends, load the plans again.
  const busy = !!runs.data && (runs.data.running || runs.data.runs.some((r) => r.status === "running"));
  usePoll(runs.reload, busy ? 4000 : 20000, !!runs.data);
  const wasBusy = useRef(busy);
  const reloadPlans = plans.reload;
  useEffect(() => {
    if (wasBusy.current && !busy) reloadPlans();
    wasBusy.current = busy;
  }, [busy, reloadPlans]);
  const k = plan.data ? planKpis(plan.data) : null;
  const stats = plan.data ? dayStats(plan.data) : [];
  const n = nest.data && nest.data.available ? nest.data : null;

  const cols: Col<PlanListItem>[] = [
    {
      key: "name", label: "Plan", start: true, value: (r) => planLabel(r.name),
      render: (r) => (
        <div className="flex flex-col items-start py-0.5">
          <Link href={planHref(r.path)} className="font-semibold text-brand-ink hover:underline" onClick={(e) => e.stopPropagation()}>{planLabel(r.name)}</Link>
          <span className="text-xs text-muted plan-folder">{r.folder}</span>
        </div>
      ),
    },
    { key: "src", label: "Source", value: (r) => (r.app_run ? "app" : "library"), render: (r) => (r.app_run ? <Badge tone="info" icon={<Sparkles size={11} />}>App</Badge> : <Badge>Library</Badge>) },
    { key: "release", label: "Release check", value: (r) => r.check.verdict ?? "", render: (r) => <ReleaseBadge verdict={r.check.verdict} passed={r.check.passed} total={r.check.total} /> },
    { key: "mtime", label: "Last modified", value: (r) => r.mtime, render: (r) => <span className="tabnum">{fromEpoch(r.mtime)}</span> },
    { key: "size", label: "Size", num: true, value: (r) => r.size, render: (r) => <span className="tabnum text-muted">{bytes(r.size)}</span> },
    { key: "del", label: "", noFilter: true, noSort: true, value: () => "", render: (r) => (
      <DeleteButton iconOnly what={planLabel(r.name)} detail={<>Plan file in <b>{r.folder}</b>, with its release check and flags (the whole folder when it holds no other plan).</>}
        check={() => api.deletePlanCheck(r.path)} onDelete={() => api.deletePlan(r.path)} onDone={plans.reload} />
    ) },
  ];

  return (
    <div className="page plan-list space-y-3">
      <PageTitle
        title="Plans"
        sub="Open a plan or review the latest matching plan"
        actions={<>
          <button type="button" className="btn btn-ghost btn-sm" title="Export matching plans as CSV" disabled={!latest} onClick={() => exportCsv.current?.()}><Download size={14} aria-hidden />CSV</button>
          <button type="button" className="btn btn-ghost btn-sm" aria-label="Refresh" onClick={() => { plans.reload(); plan.reload(); nest.reload(); }} disabled={plans.loading}><RefreshCw size={14} className={plans.loading ? "animate-spin" : ""} aria-hidden /></button>
          <Link href="/free-nest/" className="btn btn-secondary" title="Nest any parts and quantities, get the DXF files, no plan"><Shapes size={15} aria-hidden />Free nesting</Link>
          <Link href="/new/" className="btn btn-primary"><PlusCircle size={15} aria-hidden />New plan</Link>
        </>}
      >
        <label className="search-box">
          <Search size={14} aria-hidden />
          <input type="search" data-bar-search maxLength={256} className="ctl" aria-label="Find a plan or folder" placeholder="Plan or folder…" value={query} onChange={(e) => setQuery(e.target.value)} />
        </label>
        <select className="ctl" aria-label="Plans by source" value={src} onChange={(e) => setSrc(e.target.value as Src)}>
          <option value="all">All sources</option>
          <option value="app">From the app</option>
          <option value="other">Library</option>
        </select>
        <select className="ctl" aria-label="Release check" value={rel} onChange={(e) => setRel(e.target.value as Rel)}>
          <option value="all">All checks ({counts.all})</option>
          <option value="ok">Released ({counts.ok})</option>
          <option value="blocked">Blocked ({counts.blocked})</option>
          <option value="none">Unchecked ({counts.none})</option>
        </select>
        {(query || rel !== "all" || src !== "all") && <button className="btn btn-ghost btn-sm" onClick={reset}>Clear all</button>}
      </PageTitle>

      {latest && (
            <DataGrid
              search={false} filters={false}
              maxHeight="min(40dvh, 460px)" cards
              label="Plans"
              rows={rows}
              columns={cols}
              rowKey={(r) => r.path}
              onRowClick={(r) => router.push(planHref(r.path))}
              exportName="plans" exportRef={exportCsv}
              emptyTitle="No plans"
            />
      )}

      {plans.error ? <ErrorState detail={plans.error} onRetry={plans.reload} /> : !plans.data ? <div className="skel h-28 w-full" /> : !latest && plans.data.length ? (
        <EmptyState icon={FolderKanban} title="No matching plans" action={<button className="btn btn-secondary btn-sm" onClick={reset}>Reset filters</button>} />
      ) : !latest ? (
        <div className="card"><EmptyState icon={FolderKanban} title="No plans yet" hint="Build the first plan from the week's plan." action={<Link href="/new/" className="btn btn-primary btn-sm">New plan</Link>} /></div>
      ) : (
        <section aria-label="Latest matching plan" className="space-y-3">
          <div className="plan-summary">
            <div className="min-w-0">
              <span className="text-muted">Latest matching plan</span>
              <h2 className="truncate" title={latest.folder}><Ltr>{planLabel(latest.name)}</Ltr></h2>
            </div>
            <ReleaseBadge verdict={latest.check.verdict} passed={latest.check.passed} total={latest.check.total} />
            <Link href={planHref(latest.path)} className="btn btn-secondary btn-sm ms-auto">Open plan<ArrowRight size={14} aria-hidden /></Link>
          </div>
          {plan.error ? <ErrorState detail={plan.error} onRetry={plan.reload} /> : !k ? <div className="skel h-20 w-full" /> : (
            <div className="space-y-3">
              <KpiStrip label="Latest plan figures">
                <Kpi label="Days" value={k.days} sub={plan.data!.days.length ? `${plan.data!.days[0]} → ${plan.data!.days.at(-1)}` : undefined} />
                <Kpi label="Complete sets" value={k.sets} />
                <Kpi label="Sheets to issue" value={num(k.issue)} sub={`Net ${num(k.net, 1)}`} />
                <Kpi label="Sheet use" value={n?.total.util_issued_pct != null ? pct(n.total.util_issued_pct) : pct(k.use)} sub={n ? `nesting · drawn ${pct(n.total.util_drawn_pct)}` : "Net ÷ issued"} />
                <Kpi label="Models" value={k.models} sub={`${num(k.lines)} cutting lines`} />
              </KpiStrip>
              <ChartCard title="Sheets and sets per day" right={<Legend items={[{ label: "Sets", color: "var(--viz-1)" }, { label: "Sheets issued", color: "var(--viz-2)", line: true }]} />}>
                <div className="h-[clamp(175px,25dvh,280px)]">
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart data={stats.map((s) => ({ name: s.day, sets: s.sets, issue: s.issue ?? 0 }))} margin={{ top: 6, right: 6, bottom: 0, left: 0 }}>
                      <CartesianGrid vertical={false} strokeDasharray="3 3" />
                      <XAxis dataKey="name" tickLine={false} axisLine={{ stroke: "var(--border-strong)" }} />
                      <YAxis yAxisId="l" tickLine={false} axisLine={false} width={36} />
                      <YAxis yAxisId="r" orientation="right" tickLine={false} axisLine={false} width={36} />
                      <Tooltip content={rechartsTip()} cursor={{ fill: "color-mix(in srgb, var(--brand) 8%, transparent)" }} />
                      <Bar yAxisId="l" dataKey="sets" name="Sets" fill="var(--viz-1)" radius={[4, 4, 0, 0]} maxBarSize={48} />
                      <Line yAxisId="r" dataKey="issue" name="Sheets issued" stroke="var(--viz-2)" strokeWidth={2.5} dot={{ r: 3 }} type="monotone" />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              </ChartCard>
            </div>
          )}
        </section>
      )}


    </div>
  );
}
