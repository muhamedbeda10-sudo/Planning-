"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { CalendarDays, ChevronRight, ClipboardCheck, ClipboardList, Download, FileWarning, FolderOpen, Gauge, Layers, LayoutGrid, Package, Percent, Rows3, Shapes } from "lucide-react";
import { api, urls } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { num, pct } from "@/lib/format";
import { planKpis } from "@/lib/plan";
import { ReleaseBadge } from "@/components/Badge";
import { ErrorState, TableSkeleton } from "@/components/DataTable";
import { Kpi, KpiStrip, Ltr, Tabs } from "@/components/primitives";
import { useToast } from "@/components/Toast";
import { DeleteButton } from "@/components/ConfirmDelete";
import { PlanOverview } from "@/components/plan/PlanOverview";
import { PlanDays } from "@/components/plan/PlanDays";
import { PlanNesting } from "@/components/plan/PlanNesting";
import { CheckList } from "@/components/plan/CheckList";
import { AcceptPlan, BacklogConflicts, GenerateNesting } from "@/components/plan/PlanExtras";
import { PlanCapacity } from "@/components/plan/PlanCapacity";
import { PlanActuals } from "@/components/plan/PlanActuals";

type TabId = "overview" | "capacity" | "days" | "nesting" | "check" | "actuals";
const TABS: TabId[] = ["overview", "capacity", "days", "nesting", "check", "actuals"];

export function PlanView({ path, initialTab, initialDay }: { path: string; initialTab?: string; initialDay?: string }) {
  const plan = useApi(`plan:${path}`, () => api.plan(path));
  const toast = useToast();
  const router = useRouter();
  const [tab, setTab] = useState<TabId>((TABS.includes(initialTab as TabId) ? initialTab : "overview") as TabId);
  const [day, setDay] = useState<string | undefined>(initialDay);

  if (plan.error) return <ErrorState title="Could not read the plan" detail={plan.error} onRetry={plan.reload} />;
  if (!plan.data) {
    return (
      <div className="space-y-4" aria-busy="true">
        <div className="skel h-8 w-96" />
        <div className="skel h-20 w-full" />
        <TableSkeleton rows={10} cols={8} />
      </div>
    );
  }
  const p = plan.data;
  const k = planKpis(p);
  const curDay = day && p.days.includes(day) ? day : p.days[0];
  const openDay = (d: string) => { setDay(d); setTab("days"); };
  const openFolder = () => api.openFolder(p.path).then(() => toast("Folder opened in Windows"), (e: Error) => toast(e.message, true));

  return (
    <div className="space-y-3 sm:space-y-4">
      <nav aria-label="Breadcrumb" className="flex items-center gap-1 text-xs text-muted min-w-0">
        <Link href="/plans/" className="hover:text-foreground hover:underline shrink-0">Plans</Link>
        <ChevronRight size={12} className="shrink-0" aria-hidden />
        <Ltr className="truncate min-w-0">{p.name}</Ltr>
      </nav>

      <div className="flex flex-wrap items-start gap-x-3 gap-y-2">
        <div className="min-w-0 flex-[1_1_22rem]">
          <h1 className="text-[15px] sm:text-[18px] font-bold leading-snug [overflow-wrap:anywhere]"><Ltr>{p.title ?? p.name}</Ltr></h1>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted min-w-0">
            <ReleaseBadge verdict={p.check.verdict} passed={p.check.passed} total={p.check.total} />
            <Ltr className="code truncate min-w-0 max-w-full hidden sm:inline">{p.path}</Ltr>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto [&>.btn]:flex-1 sm:[&>.btn]:flex-none [&>.btn]:justify-center">
          <a className="btn btn-primary" href={urls.download(p.path)} download><Download size={15} aria-hidden />Excel</a>
          {p.flags_path && <a className="btn btn-secondary" href={urls.download(p.flags_path)} download title="Plan flags (Excel)"><FileWarning size={15} aria-hidden />Flags</a>}
          <AcceptPlan path={p.path} releaseOk={/OK/.test(p.check.verdict ?? "") && !/BLOCKED/.test(p.check.verdict ?? "")} onAccepted={() => setTab("actuals")} />
          <GenerateNesting path={p.path} />
          <button type="button" className="btn btn-secondary" onClick={openFolder} title="Open the plan folder in Windows"><FolderOpen size={15} aria-hidden />Folder</button>
          <DeleteButton what={p.name} detail="This plan file, with its release check and flags (the whole folder when it holds no other plan)." className="!h-[34px]"
            onDelete={() => api.deletePlan(p.path)} onDone={() => router.push("/plans/")} />
        </div>
      </div>

      <BacklogConflicts path={p.path} />

      <KpiStrip label="Plan figures">
        <Kpi icon={CalendarDays} label="Working days" value={k.days} />
        <Kpi icon={Package} label="Complete sets" value={k.sets} />
        <Kpi icon={Layers} label="Sheets to issue (Bodor)" value={num(k.issue)} sub={`Net ${num(k.net, 1)}`} />
        <Kpi icon={Percent} label="Sheet use (Net ÷ issued)" value={pct(k.use)} tone={k.use !== null && k.use < 85 ? "text-warn-fg" : ""} />
        <Kpi icon={Shapes} label="Models" value={k.models} />
        <Kpi icon={Rows3} label="Bodor lines" value={k.lines} />
      </KpiStrip>

      <Tabs
        label="Plan sections"
        value={tab}
        onChange={(id) => setTab(id as TabId)}
        items={[
          { id: "overview", label: "Overview", icon: LayoutGrid },
          { id: "capacity", label: "Capacity", icon: Gauge },
          { id: "days", label: "Days", icon: CalendarDays, count: p.days.length },
          { id: "nesting", label: "Nesting", icon: Shapes },
          { id: "check", label: "Release check", icon: ClipboardCheck, count: p.check.total ? p.check.total - p.check.passed : undefined },
          { id: "actuals", label: "Actual cuts", icon: ClipboardList },
        ]}
      />

      <div role="tabpanel">
        {tab === "overview" && <PlanOverview plan={p} onDay={openDay} />}
        {tab === "capacity" && <PlanCapacity path={p.path} />}
        {tab === "actuals" && <PlanActuals path={p.path} />}
        {tab === "days" && <PlanDays plan={p} day={curDay} onDay={setDay} />}
        {tab === "nesting" && <PlanNesting path={p.path} />}
        {tab === "check" && <CheckList plan={p} />}
      </div>
    </div>
  );
}
