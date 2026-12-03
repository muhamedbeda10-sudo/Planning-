"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowRight, CalendarDays, FolderKanban, Layers, Package, Percent, PlusCircle, RefreshCw, Sparkles, TriangleAlert } from "lucide-react";
import { api, type PlanListItem } from "@/lib/api";
import { useApi, usePoll } from "@/lib/useApi";
import { bytes, fromEpoch, num, pct, planLabel, releaseTone } from "@/lib/format";
import { dayStats, planHref, planKpis } from "@/lib/plan";
import { Badge, ReleaseBadge } from "@/components/Badge";
import { DeleteButton } from "@/components/ConfirmDelete";
import { ChartCard, Legend, rechartsTip } from "@/components/charts/kit";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { EmptyState, Kpi, KpiStrip, Ltr, PageTitle, SectionCard, Seg } from "@/components/primitives";

type Src = "all" | "app" | "other";
type Rel = "all" | "ok" | "blocked" | "none";

// Plans: the planner's home and its one list of plans (Beda 03-12: one place per function). The latest plan in
// figures on top, every plan under it. The builds list lives on New plan, the what-if is its step 5, so neither is
// repeated here; /plans/ comes here too.
export default function Plans() {
  const router = useRouter();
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
  // the late units of the latest plan come from the last what-if (not recorded in the plan file)
  const lastSim = useApi("lastsim", async () => {
    const ids = await api.sims();
    return ids.length ? api.simStatus(ids[0]) : null;
  });

  const k = plan.data ? planKpis(plan.data) : null;
  const stats = plan.data ? dayStats(plan.data) : [];
  const n = nest.data && nest.data.available ? nest.data : null;
  const simK = lastSim.data?.result?.base.kpis;

  const [src, setSrc] = useState<Src>("all");
  const [rel, setRel] = useState<Rel>("all");
  const rows = useMemo(() => (plans.data ?? []).filter((p) => {
    if (src === "app" && !p.app_run) return false;
    if (src === "other" && p.app_run) return false;
    const tone = releaseTone(p.check.verdict);
    if (rel === "ok" && tone !== "success") return false;
    if (rel === "blocked" && tone !== "danger") return false;
    if (rel === "none" && p.check.total) return false;
    return true;
  }), [plans.data, src, rel]);
  const all = plans.data ?? [];
  const count = useMemo(() => {
    const c = { app: 0, ok: 0, blocked: 0 };
    for (const p of plans.data ?? []) {
      if (p.app_run) c.app++;
      const tone = releaseTone(p.check.verdict);
      if (tone === "success") c.ok++; else if (tone === "danger") c.blocked++;
    }
    return c;
  }, [plans.data]);

  const cols: Col<PlanListItem>[] = [
    {
      key: "name", label: "Plan", start: true, value: (r) => planLabel(r.name),
      render: (r) => (
        <div className="flex flex-col items-start py-0.5">
          <Link href={planHref(r.path)} className="font-semibold text-brand-ink hover:underline" onClick={(e) => e.stopPropagation()}>{planLabel(r.name)}</Link>
          <span className="text-xs text-muted">{r.folder}</span>
        </div>
      ),
    },
    { key: "src", label: "Source", value: (r) => (r.app_run ? "app" : "library"), render: (r) => (r.app_run ? <Badge tone="brand" icon={<Sparkles size={11} />}>App</Badge> : <Badge>Library</Badge>) },
    { key: "release", label: "Release check", value: (r) => r.check.verdict ?? "", render: (r) => <ReleaseBadge verdict={r.check.verdict} passed={r.check.passed} total={r.check.total} /> },
    { key: "mtime", label: "Last modified", value: (r) => r.mtime, render: (r) => <span className="tabnum">{fromEpoch(r.mtime)}</span> },
    { key: "size", label: "Size", num: true, value: (r) => r.size, render: (r) => <span className="tabnum text-muted">{bytes(r.size)}</span> },
    { key: "del", label: "", noFilter: true, value: () => "", render: (r) => (
      <DeleteButton iconOnly what={planLabel(r.name)} detail={<>Plan file in <b>{r.folder}</b>, with its release check and flags (the whole folder when it holds no other plan).</>}
        onDelete={() => api.deletePlan(r.path)} onDone={plans.reload} />
    ) },
  ];

  return (
    <div className="page space-y-3 sm:space-y-4">
      <PageTitle
        title="Plans"
        sub="Every Cutting_Plan file in 90_Plans, the latest one in figures — click a plan to open it"
        actions={<>
          <button type="button" className="btn btn-ghost btn-sm" onClick={plans.reload} disabled={plans.loading}><RefreshCw size={14} className={plans.loading ? "animate-spin" : ""} aria-hidden />Refresh</button>
          <Link href="/new/" className="btn btn-primary"><PlusCircle size={15} aria-hidden />New plan</Link>
        </>}
      />

      {plans.error ? <ErrorState detail={plans.error} onRetry={plans.reload} /> : !plans.data ? <div className="skel h-28 w-full" /> : !latest ? (
        <div className="card"><EmptyState icon={FolderKanban} title="No plans yet" hint="Build the first plan from the week's plan." action={<Link href="/new/" className="btn btn-primary btn-sm">New plan</Link>} /></div>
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

      <SectionCard icon={FolderKanban} tone={2} title="All plans"
        end={<span className="flex flex-wrap items-center gap-2">
          <Seg<Src> label="Source" value={src} onChange={setSrc} options={[{ value: "all", label: "All" }, { value: "app", label: "From the app" }, { value: "other", label: "Library" }]} />
          <Seg<Rel> label="Release check" value={rel} onChange={setRel} options={[{ value: "all", label: "Any" }, { value: "ok", label: "OK" }, { value: "blocked", label: "BLOCKED" }, { value: "none", label: "No check" }]} />
        </span>}>
        <div className="space-y-3">
          {plans.data && (
            <KpiStrip tight label="Plans summary">
              <Kpi label="All plans" value={all.length} icon={FolderKanban} />
              <Kpi label="From the app" value={count.app} />
              <Kpi label="RELEASE OK" value={count.ok} tone="text-ok-fg" />
              <Kpi label="BLOCKED" value={count.blocked} tone="text-bad-fg" />
            </KpiStrip>
          )}
          {/* a failed load is shown once, on top */}
          {plans.error ? null
            : !plans.data ? <TableSkeleton rows={8} cols={5} />
            : (
              <DataGrid
                cards
                label="Plans"
                rows={rows}
                columns={cols}
                rowKey={(r) => r.path}
                onRowClick={(r) => router.push(planHref(r.path))}
                exportName="plans"
                emptyTitle="No plans"
              />
            )}
        </div>
      </SectionCard>
    </div>
  );
}
