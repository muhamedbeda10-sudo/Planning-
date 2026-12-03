"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { FolderKanban, PlusCircle, RefreshCw, Sparkles } from "lucide-react";
import { api, type PlanListItem } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { bytes, fromEpoch, planLabel } from "@/lib/format";
import { planHref } from "@/lib/plan";
import { Badge, ReleaseBadge } from "@/components/Badge";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { Kpi, KpiStrip, PageTitle, Seg } from "@/components/primitives";
import { DeleteButton } from "@/components/ConfirmDelete";

type Src = "all" | "app" | "other";
type Rel = "all" | "ok" | "blocked" | "none";

export default function PlansPage() {
  const router = useRouter();
  const plans = useApi("plans", api.plans);
  const [src, setSrc] = useState<Src>("all");
  const [rel, setRel] = useState<Rel>("all");

  const rows = useMemo(() => (plans.data ?? []).filter((p) => {
    if (src === "app" && !p.app_run) return false;
    if (src === "other" && p.app_run) return false;
    const v = p.check.verdict ?? "";
    if (rel === "ok" && !/OK/.test(v)) return false;
    if (rel === "blocked" && !(v && !/OK/.test(v))) return false;
    if (rel === "none" && p.check.total) return false;
    return true;
  }), [plans.data, src, rel]);

  const all = plans.data ?? [];
  const okCount = all.filter((p) => /OK/.test(p.check.verdict ?? "")).length;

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
        sub="All Cutting_Plan files in 90_Plans — click a plan to open it"
        actions={<>
          <button type="button" className="btn btn-ghost btn-sm" onClick={plans.reload} disabled={plans.loading}><RefreshCw size={14} className={plans.loading ? "animate-spin" : ""} aria-hidden />Refresh</button>
          <Link href="/new/" className="btn btn-primary"><PlusCircle size={15} aria-hidden />New plan</Link>
        </>}
      >
        <Seg<Src> label="Source" value={src} onChange={setSrc} options={[{ value: "all", label: "All" }, { value: "app", label: "From the app" }, { value: "other", label: "Library" }]} />
        <Seg<Rel> label="Release check" value={rel} onChange={setRel} options={[{ value: "all", label: "Any" }, { value: "ok", label: "OK" }, { value: "blocked", label: "BLOCKED" }, { value: "none", label: "No check" }]} />
      </PageTitle>
      {plans.data && (
        <KpiStrip tight label="Plans summary">
          <Kpi label="All plans" value={all.length} icon={FolderKanban} />
          <Kpi label="From the app" value={all.filter((p) => p.app_run).length} />
          <Kpi label="RELEASE OK" value={okCount} tone="text-ok-fg" />
          <Kpi label="BLOCKED" value={all.filter((p) => p.check.verdict && !/OK/.test(p.check.verdict)).length} tone="text-bad-fg" />
        </KpiStrip>
      )}
      {plans.error ? <ErrorState detail={plans.error} onRetry={plans.reload} />
        : !plans.data ? <TableSkeleton rows={10} cols={5} />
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
  );
}
