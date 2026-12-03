"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";
import { Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowRight, CalendarDays, Clock, FlaskConical, FolderKanban, History, Layers, Library, Package, Percent, PlusCircle, Shapes, TriangleAlert } from "lucide-react";
import { api, type RunRow } from "@/lib/api";
import { useApi, usePoll } from "@/lib/useApi";
import { fromEpoch, modeText, num, pct, planLabel, stamp } from "@/lib/format";
import { dayStats, planHref, planKpis } from "@/lib/plan";
import { ReleaseBadge, RunBadge } from "@/components/Badge";
import { DeleteButton } from "@/components/ConfirmDelete";
import { ChartCard, Legend, rechartsTip } from "@/components/charts/kit";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { EmptyState, Kpi, KpiStrip, Ltr, PageTitle, SectionCard } from "@/components/primitives";
import { Ring } from "@/components/ProgressRing";

export default function Dashboard() {
  const plans = useApi("plans", api.plans);
  const latest = plans.data?.[0];
  const plan = useApi(latest ? `plan:${latest.path}` : null, () => api.plan(latest!.path));
  const nest = useApi(latest ? `nest:${latest.path}` : null, () => api.nesting(latest!.path));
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
  const lastSim = useApi("lastsim", async () => {
    const ids = await api.sims();
    return ids.length ? api.simStatus(ids[0]) : null;
  });

  const k = plan.data ? planKpis(plan.data) : null;
  const stats = plan.data ? dayStats(plan.data) : [];
  const n = nest.data && nest.data.available ? nest.data : null;
  const simK = lastSim.data?.result?.base.kpis;
  const all = plans.data ?? [];
  const okN = all.filter((p) => /OK/.test(p.check.verdict ?? "")).length;
  const blockedN = all.filter((p) => p.check.verdict && !/OK/.test(p.check.verdict)).length;

  const runCols: Col<RunRow>[] = [
    { key: "created_at", label: "Time", render: (r) => <span className="tabnum ltr">{stamp(r.created_at)}</span> },
    { key: "demand_file", label: "Demand file", render: (r) => <Ltr>{r.demand_file}</Ltr> },
    { key: "mode", label: "Method", value: (r) => modeText(r) },
    { key: "nesting", label: "Nesting", value: (r) => (r.nesting === "yes" ? "Yes" : "No") },
    { key: "status", label: "Status", render: (r) => <RunBadge status={r.status} /> },
    { key: "release", label: "Release check", render: (r) => (r.release ? <ReleaseBadge verdict={r.release} /> : <span className="cell-dim">—</span>) },
    { key: "excel", label: "", noFilter: true, render: (r) => (
      <span className="inline-flex items-center gap-1">
        {r.excel ? <Link className="btn btn-ghost btn-sm" href={planHref(r.excel)}>Open<ArrowRight size={13} aria-hidden /></Link> : null}
        {r.status !== "running" && <DeleteButton iconOnly what={`Build ${r.run_id}`} detail={r.excel ? "The build row and its plan file (moved to 98_Backup)." : "The build row (no plan file was made)."}
          onDelete={() => api.deleteRun(r.run_id)} onDone={() => { runs.reload(); plans.reload(); }} />}
      </span>
    ) },
  ];

  return (
    <div className="page space-y-3 sm:space-y-4">
      <PageTitle
        title="Home"
        sub="Transformer (TX) steel cutting planning — built only from the library and the rules"
        actions={<>
          <Link href="/new/#what-if" className="btn btn-secondary"><FlaskConical size={15} aria-hidden />What-if</Link>
          <Link href="/library/" className="btn btn-secondary"><Library size={15} aria-hidden />Library</Link>
          <Link href="/new/" className="btn btn-primary"><PlusCircle size={15} aria-hidden />New plan</Link>
        </>}
      />

      {plans.error ? <ErrorState detail={plans.error} onRetry={plans.reload} /> : !plans.data ? <div className="skel h-28 w-full" /> : !latest ? (
        <div className="card"><EmptyState icon={FolderKanban} title="No plans yet" hint="Upload a demand file and build the first plan." action={<Link href="/new/" className="btn btn-primary btn-sm">New plan</Link>} /></div>
      ) : (
        <SectionCard
          icon={FolderKanban} tone={1}
          title={<span className="flex flex-wrap items-center gap-2">Latest plan <Ltr className="text-brand-ink">{planLabel(latest.name)}</Ltr> <ReleaseBadge verdict={latest.check.verdict} passed={latest.check.passed} total={latest.check.total} /></span>}
          description={<><Ltr>{latest.folder}</Ltr> · <Ltr>{fromEpoch(latest.mtime)}</Ltr></>}
          end={<Link href={planHref(latest.path)} className="btn btn-secondary btn-sm">Open plan<ArrowRight size={14} aria-hidden /></Link>}
        >
          {plan.error ? <ErrorState detail={plan.error} onRetry={plan.reload} /> : !k ? <div className="skel h-20 w-full" /> : (
            <div className="space-y-4">
              <KpiStrip label="Latest plan figures">
                <Kpi icon={CalendarDays} label="Days" value={k.days} sub={plan.data!.days.length ? <Ltr>{plan.data!.days[0]} → {plan.data!.days.at(-1)}</Ltr> : undefined} />
                <Kpi icon={Package} label="Complete sets" value={k.sets} />
                <Kpi icon={Layers} label="Sheets to issue" value={num(k.issue)} sub={`Net ${num(k.net, 1)}`} />
                <Kpi icon={Percent} label="Sheet use" value={n?.total.util_issued_pct != null ? pct(n.total.util_issued_pct) : pct(k.use)} sub={n ? `nesting · drawn ${pct(n.total.util_drawn_pct)}` : "Net ÷ issued"} />
                <Kpi icon={TriangleAlert} label="Late units" value={simK ? simK.late_units : "—"} tone={simK?.late_units ? "text-warn-fg" : ""}
                  sub={simK ? `From last what-if · max ${simK.max_late_days} days` : "Not recorded in the plan file"} />
              </KpiStrip>
              <ChartCard title="Sheets and sets per day" right={<Legend items={[{ label: "Sets", color: "var(--viz-1)" }, { label: "Sheets issued", color: "var(--viz-2)", line: true }]} />} className="!shadow-none !animate-none">
                <div className="h-[220px]">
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
        </SectionCard>
      )}

      <div className="grid gap-3 sm:gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)] items-start">
        <SectionCard icon={History} tone={2} title="Latest builds" description="Plans built by the app" end={<Link href="/new/" className="btn btn-ghost btn-sm">All builds</Link>}>
          {runs.error ? <ErrorState detail={runs.error} onRetry={runs.reload} /> : !runs.data ? <TableSkeleton rows={4} cols={6} /> : (
            <DataGrid cards rows={runs.data.runs.slice(0, 8)} columns={runCols} rowKey={(r) => r.run_id} search={false} filters={false} maxHeight="360px" emptyTitle="No builds yet" label="Latest builds" />
          )}
        </SectionCard>
        <div className="space-y-4">
          <SectionCard icon={Shapes} tone={4} title="Release check across plans">
            {plans.data ? (
              <div className="flex items-center gap-4">
                <Ring pct={all.length ? okN / all.length : null} size={72} color="var(--ok-fg)" />
                <dl className="grid grid-cols-[auto_auto] gap-x-4 gap-y-1 text-sm">
                  <dt className="text-muted">RELEASE OK</dt><dd className="font-bold tabnum text-ok-fg">{okN}</dd>
                  <dt className="text-muted">BLOCKED</dt><dd className="font-bold tabnum text-bad-fg">{blockedN}</dd>
                  <dt className="text-muted">No check</dt><dd className="font-bold tabnum">{all.length - okN - blockedN}</dd>
                </dl>
              </div>
            ) : <div className="skel h-16" />}
          </SectionCard>
          <SectionCard icon={FlaskConical} tone={5} title="Latest what-if" end={<Link href="/new/#what-if" className="btn btn-ghost btn-sm">Open</Link>}>
            {lastSim.loading && !lastSim.data ? <div className="skel h-16" /> : !lastSim.data?.result ? (
              <p className="text-sm text-muted">No what-if run yet. Try one from the What-if page.</p>
            ) : (
              <dl className="grid grid-cols-3 gap-2 text-center">
                {([["Days", "days"], ["Sets", "sets"], ["Late", "late_units"]] as const).map(([l, key]) => {
                  const b = lastSim.data!.result!.base.kpis[key], s = lastSim.data!.result!.scenario.kpis[key];
                  return (
                    <div key={key} className="rounded-lg bg-surface-2 p-2">
                      <dt className="text-xs text-muted">{l}</dt>
                      <dd className="tabnum font-bold ltr">{b} → {s}</dd>
                    </div>
                  );
                })}
                <div className="col-span-3 text-xs text-muted flex items-center justify-center gap-1"><Clock size={12} aria-hidden /><Ltr>{lastSim.data.sim_id}</Ltr></div>
              </dl>
            )}
          </SectionCard>
        </div>
      </div>
    </div>
  );
}
