"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { CalendarDays, ChevronRight, ClipboardCheck, ClipboardList, Download, FileWarning, FolderOpen, Layers, LayoutGrid, Package, Percent, Rows3, Shapes } from "lucide-react";
import { api, urls } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { num, pct } from "@/lib/format";
import { planKpis } from "@/lib/plan";
import { ReleaseBadge } from "@/components/Badge";
import { ErrorState, TableSkeleton } from "@/components/DataTable";
import { Modal } from "@/components/Modal";
import { Kpi, KpiStrip, Ltr, PageTitle, SectionCard, Tabs, type TabItem } from "@/components/primitives";
import { useToast } from "@/components/Toast";
import { DeleteButton } from "@/components/ConfirmDelete";
import { PlanOverview } from "@/components/plan/PlanOverview";
import { PlanDays } from "@/components/plan/PlanDays";
import { PlanNesting } from "@/components/plan/PlanNesting";
import { CheckList } from "@/components/plan/CheckList";
import { AcceptPlan, BacklogConflicts, BalanceTrimmedTable } from "@/components/plan/PlanExtras";
import { PlanCapacity } from "@/components/plan/PlanCapacity";
import { PlanActuals } from "@/components/plan/PlanActuals";

// D178 a plan in three tabs: Overview (with the plan's capacity under it), Days and Nesting. The release check opens
// from its badge, and Actual cuts is a tab only where the cuts are typed here: connected to Production Control they are
// recorded on the machines there (D086), so the tab shows only when an address names it. The tabs and the plan's
// actions are the page's ONE bar (PageTitle), so they go up into the top bar — Production-Control's when framed.

type TabId = "overview" | "days" | "nesting" | "actuals";
const TABS: TabId[] = ["overview", "days", "nesting", "actuals"];

export function PlanView({ path, initialTab, initialDay }: { path: string; initialTab?: string; initialDay?: string }) {
  const plan = useApi(`plan:${path}`, () => api.plan(path));
  const ping = useApi("ping", api.ping);
  const toast = useToast();
  const router = useRouter();
  // an address of the six-tab page still opens: Capacity is on Overview, the release check is the dialog
  const [tab, setTab] = useState<TabId>((TABS.includes(initialTab as TabId) ? initialTab : "overview") as TabId);
  const [checks, setChecks] = useState(initialTab === "check");
  const [day, setDay] = useState<string | undefined>(initialDay);
  const [nestRun, setNestRun] = useState<string | null>(null);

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
  const cutsHere = ping.data ? !ping.data.connected : !!ping.error;   // not known yet: no tab that would go away again
  const tabs: TabItem[] = [
    { id: "overview", label: "Overview", icon: LayoutGrid },
    { id: "days", label: "Days", icon: CalendarDays, count: p.days.length },
    { id: "nesting", label: "Nesting", icon: Shapes },
    ...(cutsHere || tab === "actuals" ? [{ id: "actuals", label: "Actual cuts", icon: ClipboardList }] : []),
  ];

  return (
    <div className="space-y-3 sm:space-y-4">
      <PageTitle
        title={p.title ?? p.name}
        actions={<>
          <AcceptPlan path={p.path} releaseOk={/OK/.test(p.check.verdict ?? "") && !/BLOCKED/.test(p.check.verdict ?? "")} cutsHere={cutsHere} onAccepted={() => { if (cutsHere) setTab("actuals"); }} />
          <a className="btn btn-primary" href={urls.download(p.path)} download><Download size={15} aria-hidden />Excel</a>
          {p.flags_path && <a className="btn btn-secondary" href={urls.download(p.flags_path)} download title="Plan flags (Excel)"><FileWarning size={15} aria-hidden />Flags</a>}
          <button type="button" className="btn btn-secondary" onClick={openFolder} aria-label="Open folder" title="Open the plan folder in Windows"><FolderOpen size={15} aria-hidden /></button>
          <DeleteButton iconOnly what={p.name} detail="This plan file, with its release check and flags (the whole folder when it holds no other plan)." className="!h-[34px]"
            onDelete={() => api.deletePlan(p.path)} onDone={() => router.push("/")} />
        </>}
      >
        <Tabs label="Plan sections" value={tab} onChange={(id) => setTab(id as TabId)} items={tabs} />
        <button type="button" className="pill-btn" onClick={() => setChecks(true)} title="Open the release check">
          <ReleaseBadge verdict={p.check.verdict} passed={p.check.passed} total={p.check.total} />
        </button>
      </PageTitle>

      <nav aria-label="Breadcrumb" className="flex items-center gap-1 text-xs text-muted min-w-0">
        <Link href="/" className="hover:text-foreground hover:underline shrink-0">Plans</Link>
        <ChevronRight size={12} className="shrink-0" aria-hidden />
        <Ltr className="truncate min-w-0 font-semibold text-foreground"><span title={p.path}>{p.title ?? p.name}</span></Ltr>
      </nav>

      <BacklogConflicts path={p.path} />
      <BalanceTrimmedTable path={p.path} />

      <KpiStrip label="Plan figures">
        <Kpi icon={CalendarDays} label="Working days" value={k.days} />
        <Kpi icon={Package} label="Complete sets" value={k.sets} />
        <Kpi icon={Layers} label="Sheets to issue (Bodor)" value={num(k.issue)} sub={`Net ${num(k.net, 1)}`} />
        <Kpi icon={Percent} label="Sheet use (Net ÷ issued)" value={pct(k.use)} tone={k.use !== null && k.use < 85 ? "text-warn-fg" : ""} />
        <Kpi icon={Shapes} label="Models" value={k.models} />
        <Kpi icon={Rows3} label="Bodor lines" value={k.lines} />
      </KpiStrip>

      <div role="tabpanel" aria-label={String(tabs.find((t) => t.id === tab)?.label ?? "")}>
        {tab === "overview" && (
          <div className="space-y-3 sm:space-y-4">
            <PlanOverview plan={p} onDay={openDay} />
            <SectionCard flat padded={false} title="Capacity" description="The library's machines against this plan's load, day by day">
              <PlanCapacity path={p.path} />
            </SectionCard>
          </div>
        )}
        {tab === "actuals" && <PlanActuals path={p.path} />}
        {tab === "days" && <PlanDays plan={p} day={curDay} onDay={setDay} />}
        {tab === "nesting" && <PlanNesting path={p.path} run={nestRun} onRun={setNestRun} />}
      </div>

      {checks && (
        <Modal title="Release check" icon={ClipboardCheck} width="max-w-3xl" onClose={() => setChecks(false)}
          sub={<span className="inline-flex flex-wrap items-center gap-2"><ReleaseBadge verdict={p.check.verdict} passed={p.check.passed} total={p.check.total} />{p.check.verdict && <Ltr>{p.check.verdict}</Ltr>}</span>}>
          <CheckList plan={p} />
        </Modal>
      )}
    </div>
  );
}
