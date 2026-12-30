"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { CalendarDays, ClipboardList, Download, FileWarning, FolderOpen, LayoutGrid, Shapes } from "lucide-react";
import { Failed, Figure, Figures, IconButton, Loading, PageBar, PageHead, Tabs, useConfirm, type Tab } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { Moved } from "@/components/frame/Moved";
import { Old } from "@/components/frame/Old";
import { PlanNesting } from "@/components/plan/PlanNesting";
import { useToast } from "@/components/Toast";
import { api, urls, type Plan } from "@/lib/api";
import { num, pct, releaseState } from "@/lib/format";
import { nestFigures } from "@/lib/nestFigures";
import { planKpis, weekOf } from "@/lib/plan";
import { useApi } from "@/lib/useApi";
import { LinkButton, Release } from "../bits";
import { DeletePlan } from "../DeletePlan";
import { Accept } from "./Accept";
import { Actuals } from "./Actuals";
import { Conflicts, CutAlready, Trimmed } from "./Before";
import { Capacity, CapacityFirst, useCapacity } from "./Capacity";
import { Checks } from "./Checks";
import { Days } from "./Days";
import { FitDays } from "./FitDays";
import { Overview } from "./Overview";
import { ReplanAction, ReplanBuild, ReplanMoves } from "./Replan";

// A plan: its views and its actions in the page's first line, what must be seen before accepting or cutting above every view,
// then the view. The release check opens from its state (D178), Actual cuts is a view of an accepted plan (ADR 0110). Nesting
// is still drawn with the kit of before (Old), beside what has moved over and never inside it.

type TabId = "overview" | "days" | "nesting" | "actuals";
const TABS: TabId[] = ["overview", "days", "nesting", "actuals"];

export function PlanView({ path, initialTab, initialDay }: { path: string; initialTab?: string; initialDay?: string }) {
  const plan = useApi(`plan:${path}`, () => api.plan(path));
  if (!plan.data) {
    return (
      <Moved>
        <Page>
          <PageHead title="Plan" />
          {plan.error ? <Failed title="The plan could not be read" onRetry={plan.reload}>{plan.error}</Failed> : <Loading rows={12} label="Reading the plan" />}
        </Page>
      </Moved>
    );
  }
  return <Body p={plan.data} path={path} initialTab={initialTab} initialDay={initialDay} />;
}

function Body({ p, path, initialTab, initialDay }: { p: Plan; path: string; initialTab?: string; initialDay?: string }) {
  const ping = useApi("ping", api.ping);
  const nest = useApi(`nest:${path}`, () => api.nesting(path));                 // the Nesting view's own reads (same keys)
  const pv = useApi(nest.data && !nest.data.available ? `nprev:${path}` : null, () => api.planNestPreview(path));   // only while not nested
  const replan = useApi(p.app_run ? `replan:${path}` : null, () => api.planReplan(path));      // ADR 0072: read once for Accept, Re-plan and what a re-plan moves
  const cuts = useApi(p.app_run ? `act:${path}` : null, () => api.planActuals(path));      // accepted, and its actual cuts in or due
  const cap = useCapacity(path);
  const toast = useToast();
  const router = useRouter();
  // an address of the six-tab page still opens: Capacity is on Overview, the release check is its window
  const [selected, setTab] = useState<TabId>((TABS.includes(initialTab as TabId) ? initialTab : "overview") as TabId);
  const [checks, setChecks] = useState(initialTab === "check");
  const [day, setDay] = useState<string | undefined>(initialDay);
  const [nestRun, setNestRun] = useState<string | null>(null);
  const [replanRun, setReplanRun] = useState<string | null>(null);

  const tab = !p.app_run && selected === "actuals" ? "overview" : selected;
  const k = planKpis(p), nf = nestFigures(nest.data, pv.data);
  const from = nf ? (nf.source === "nesting" ? "real nesting" : "rough nesting") : (nest.data || nest.error) && !pv.loading ? "no nesting yet" : "reading";
  // actual cuts typed and not saved are asked about before another view takes their place
  const [typed, setTyped] = useState(false);
  const [confirm, question] = useConfirm();
  const go = async (to: TabId) => {
    if (to === tab || (typed && !(await confirm({ title: "Leave without saving?", body: "The actual cuts typed here are not saved. They are gone when you leave this view.", confirm: "Leave without saving", cancel: "Stay", danger: true })))) return;
    setTab(to);
  };
  const openDay = (d: string) => { setDay(d); setTab("days"); };
  const tabs: Tab[] = [
    { value: "overview", label: "Overview", icon: <LayoutGrid /> },
    { value: "days", label: "Days", icon: <CalendarDays /> },
    { value: "nesting", label: "Nesting", icon: <Shapes /> },
    ...(p.app_run ? [{ value: "actuals", label: "Actual cuts", icon: <ClipboardList /> }] : []),
  ];
  const name = [weekOf(p.name), p.days.length ? `${p.days[0]} to ${p.days.at(-1)}` : ""].filter(Boolean).join(", ") || p.name;

  return (
    <div className="pg-plan">
      <PageBar label="Plan: its views and actions" views={<Tabs look="filled" label="Plan sections" value={tab} onChange={(id) => void go(id as TabId)} tabs={tabs} />}
        actions={<>
          <button type="button" className="pg-state" onClick={() => setChecks(true)} title="Open the release check"><Release check={p.check} /></button>
          {/* a re-plan that was started stands under the bar: a second one would be a plan of its own */}
          {p.app_run && !replanRun && <ReplanAction path={p.path} rp={replan} onStarted={setReplanRun} />}
          {p.flags_path && <LinkButton download icon={<FileWarning />} href={urls.download(p.flags_path)} title="Plan flags (Excel)">Flags</LinkButton>}
          <LinkButton download icon={<Download />} href={urls.download(p.path)} title="The plan's workshop file">Excel</LinkButton>
          {/* only where the planner runs on this computer: the server has no screen to open a folder on (open_folder_here) */}
          {ping.data?.open_folder && <IconButton label="Open the plan folder in Windows" icon={<FolderOpen />} onClick={() => api.openFolder(p.path).then(() => toast("Folder opened in Windows"), (e: Error) => toast(e.message, true))} />}
          <DeletePlan what={p.name} detail="This plan file, with its release check and flags (the whole folder when it holds no other plan)."
            check={() => api.deletePlanCheck(p.path)} onActuals={() => setTab("actuals")} onDelete={() => api.deletePlan(p.path)} onDone={() => router.push("/")} />
          {p.app_run && <Accept path={p.path} act={cuts} releaseOk={releaseState(p.check) === "ok"} rp={replan} onAccepted={() => setTab("actuals")} />}
        </>} />
      <Moved>
        <Page>
          <PageHead named title={name} sub={p.title ?? p.name} />
          {replanRun && <ReplanBuild runId={replanRun} />}
          {p.app_run && <Conflicts path={p.path} />}
          <Trimmed path={p.path} />
          <CutAlready rows={p.cut_already} />
          <ReplanMoves rp={replan.data} />
          <Figures label="Plan figures">
            <Figure value={k.days} label="Working days" />
            <Figure value={num(k.sets)} label="Complete sets" />
            <Figure value={num(k.issue)} label="Sheets, estimate" note={`Net ${num(k.net, 1)}`} />
            <Figure value={pct(k.use)} label="Plate use, estimate" note="Net of issued" />
            <Figure value={nf ? num(nf.sheets) : "—"} label="Sheets, nesting" note={from} />
            <Figure value={nf ? pct(nf.use) : "—"} label="Plate use, nesting" note={from} />
            <Figure value={k.models} label="Models" />
            <Figure value={num(k.lines)} label="Laser lines" />
          </Figures>
          {tab === "overview" && (
            <>
              <CapacityFirst cap={cap} />
              <FitDays path={p.path} />
              <Overview plan={p} onDay={openDay} />
              <Capacity cap={cap} onDay={openDay} />
            </>
          )}
          {tab === "days" && <Days plan={p} day={day && p.days.includes(day) ? day : p.days[0]} onDay={setDay} />}
          {tab === "actuals" && <Actuals path={p.path} onTyped={setTyped} onSaved={cuts.reload} />}
          <Checks plan={p} open={checks} onClose={() => setChecks(false)} />
        </Page>
      </Moved>
      {question}
      {tab === "nesting" && (
        <Old>
          <div className="page">
            <PlanNesting path={p.path} run={nestRun} onRun={setNestRun} />
          </div>
        </Old>
      )}
    </div>
  );
}
