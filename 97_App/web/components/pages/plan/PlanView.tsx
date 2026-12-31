"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { CalendarClock, CalendarDays, ClipboardList, Download, FolderOpen, LayoutGrid, Shapes } from "lucide-react";
import { Failed, IconButton, Loading, PageBar, PageHead, Tabs, useConfirm, type Tab } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { useToast } from "@/components/Toast";
import { api, BASE, urls, type Plan } from "@/lib/api";
import { num, pct, planHref, releaseState, weekOf } from "@/lib/format";
import { nestFigures } from "@/lib/nestFigures";
import { askBeforeLeaving, mayLeave } from "@/lib/leave";
import { FEW, planKpis } from "@/lib/plan";
import { useApi } from "@/lib/useApi";
import { LinkButton, Release } from "../bits";
import { BigFigure } from "../PartSign";
import { DeletePlan } from "../DeletePlan";
import { Accept } from "./Accept";
import { Actuals } from "./Actuals";
import { Conflicts, CutAlready, Trimmed } from "./Before";
import { Capacity, CapacityFirst, useCapacity } from "./Capacity";
import { Checks } from "./Checks";
import { Days } from "./Days";
import { Files } from "./Files";
import { FitDays } from "./FitDays";
import { LeftOver } from "./LeftOver";
import { Nesting, type NestRuns } from "./Nesting";
import { Overview } from "./Overview";
import { HandCarried } from "../hand/Entry";
import { ReplanAction, ReplanBuild, ReplanMoves } from "./Replan";

// A plan: its views and its actions in the page's first line, what must be seen before accepting or cutting above every view,
// then the view. The release check opens from its state (D178), Actual cuts is a view of an accepted plan (ADR 0110).

type TabId = "overview" | "days" | "nesting" | "actuals";
const TABS: TabId[] = ["overview", "days", "nesting", "actuals"];

/** Where the address stands: the plan, its view (`check`: the window of the release check) and its day. A link, a step of the
 *  weekly round and a press on a tab all change the address, and the page follows it. */
interface Place { path: string; at?: string; day?: string; /** the round came for the cutting files */ files?: boolean }

export function PlanView({ path, at, day, files }: Place) {
  const plan = useApi(`plan:${path}`, () => api.plan(path));
  if (!plan.data) {
    return (
      <Page>
        <PageHead title="Plan" />
        {plan.error ? <Failed title="The plan could not be read" onRetry={plan.reload}>{plan.error}</Failed> : <Loading rows={12} label="Reading the plan" />}
      </Page>
    );
  }
  return <Body p={plan.data} path={path} at={at} day={day} files={files} />;
}

function Body({ p, path, at, day, files }: Place & { p: Plan }) {
  const ping = useApi("ping", api.ping);
  const nest = useApi(`nest:${path}`, () => api.nesting(path));                 // both for the figures and the Nesting view
  const pv = useApi(nest.data && !nest.data.available ? `nprev:${path}` : null, () => api.planNestPreview(path));   // only while not nested
  const replan = useApi(p.app_run ? `replan:${path}` : null, () => api.planReplan(path));      // ADR 0072: read once for Accept, Re-plan and what a re-plan moves
  const cuts = useApi(p.app_run ? `act:${path}` : null, () => api.planActuals(path));      // accepted, and its actual cuts in or due
  const cap = useCapacity(path);
  const toast = useToast();
  const router = useRouter();
  // an address of the six-tab page still opens: Capacity is on Overview, the release check is its window
  const selected = (TABS.includes(at as TabId) ? at : "overview") as TabId;
  // an answer that comes when the person is on another page already leaves the address as it is
  const show = (to: TabId, on = day) => new URLSearchParams(window.location.search).get("path") === path && window.history.replaceState(null, "", BASE + planHref(path, `${to === "overview" ? "" : `&tab=${to}`}${on ? `&day=${encodeURIComponent(on)}` : ""}`));
  const [checks, setChecks] = useState(false);
  const [runs, setRuns] = useState<NestRuns>({ nest: null, batch: null, settings: null });
  const [replanRun, setReplanRun] = useState<string | null>(null);

  const tab = !p.app_run && selected === "actuals" ? "overview" : selected;
  const k = planKpis(p), nf = nestFigures(nest.data, pv.data);
  // the nesting's own figures stand once there is one, else the estimate, each with the other beside it (#699)
  const nested = nf?.source === "nesting" ? nf : null, rough = nf ? null : (nest.data || nest.error) && !pv.loading ? "No nesting yet" : "Reading the nesting";
  // actual cuts typed and not saved are asked about before another view takes their place
  const [typed, setTyped] = useState(false);
  const [confirm, question] = useConfirm();
  const sure = useRef(() => Promise.resolve(true));
  useEffect(() => { sure.current = () => confirm({ title: "Leave without saving?", body: "The actual cuts typed here are not saved. They are gone when you leave this view.", confirm: "Leave without saving", cancel: "Stay", danger: true }); });
  useEffect(() => (typed ? askBeforeLeaving(() => sure.current()) : undefined), [typed]);
  const go = async (to: TabId) => { if (to !== tab && await mayLeave()) show(to); };
  const openDay = (d: string) => show("days", d);
  const tabs: Tab[] = [
    { value: "overview", label: "Overview", icon: <LayoutGrid /> },
    { value: "days", label: "Days", icon: <CalendarDays /> },
    { value: "nesting", label: "Nesting", icon: <Shapes /> },
    ...(p.app_run ? [{ value: "actuals", label: "Actual cuts", icon: <ClipboardList /> }] : []),
  ];
  const name = [weekOf(p.name), p.days.length > 1 ? `${p.days[0]} to ${p.days.at(-1)}` : p.days[0]].filter(Boolean).join(", ") || p.name;

  return (
    <div className="pg-plan">
      <PageBar label="Plan: its views and actions" views={<Tabs look="filled" label="Plan sections" value={tab} onChange={(id) => void go(id as TabId)} tabs={tabs} />}
        actions={<>
          <button type="button" className="pg-state" onClick={() => setChecks(true)} title="Open the release check"><Release check={p.check} /></button>
          {/* a re-plan that was started stands under the bar: a second one would be a plan of its own */}
          {p.app_run && !replanRun && <ReplanAction path={p.path} rp={replan} onStarted={setReplanRun} />}
          {p.app_run && !replan.data?.replaced_by && <LinkButton icon={<CalendarClock />} href={`/change/?path=${encodeURIComponent(p.path)}`} title="A laser is down, or an order is urgent">Change the plan</LinkButton>}
          <Files plan={p} />
          <LinkButton download icon={<Download />} href={urls.download(p.path)} title="The plan's workshop file">Excel</LinkButton>
          {/* only where the planner runs on this computer: the server has no screen to open a folder on (open_folder_here) */}
          {ping.data?.open_folder && <IconButton label="Open the plan folder in Windows" icon={<FolderOpen />} onClick={() => api.openFolder(p.path).then(() => toast("Folder opened in Windows"), (e: Error) => toast(e.message, true))} />}
          <DeletePlan what={p.name} detail="This plan file, with its release check and flags (the whole folder when it holds no other plan)."
            check={() => api.deletePlanCheck(p.path)} onActuals={() => show("actuals")} onDelete={() => api.deletePlan(p.path)} onDone={() => router.push("/")} />
          {p.app_run && <Accept path={p.path} act={cuts} releaseOk={releaseState(p.check) === "ok"} rp={replan} onAccepted={() => show("actuals")} />}
        </>} />
      <Page>
        <PageHead named title={name} sub={p.title ?? p.name} />
        {replanRun && <ReplanBuild runId={replanRun} onAgain={() => setReplanRun(null)} />}
        {p.app_run && <Conflicts path={p.path} />}
        <Trimmed path={p.path} />
        <HandCarried nest={path} />
        <ReplanMoves rp={replan.data} />
        <CutAlready rows={p.cut_already} />
        {tab === "overview" && (
          <>
            <ul className="pg-bigs" aria-label="Plan figures">
              <BigFigure value={num(k.sets)} label="Complete sets" note={`${k.models} model${k.models === 1 ? "" : "s"}`} />
              <BigFigure hue={1} value={num(nested ? nested.sheets : k.issue)} label="Sheets to issue" note={nested ? `From the nesting. The estimate was ${num(k.issue)}` : `An estimate. ${rough ?? `Rough nesting: ${num(nf!.sheets)}`}`} />
              <BigFigure hue={2} share={(nested ? nested.use : k.use) == null ? null : (nested ? nested.use : k.use)! / 100} value={pct(nested ? nested.use : k.use)} label="Plate use" note={nested ? `From the nesting. The estimate was ${pct(k.use)}` : `An estimate. ${rough ?? `Rough nesting: ${pct(nf!.use)}`}`} />
              <BigFigure hue={3} value={k.days} label={k.days === 1 ? "Working day" : "Working days"} note={p.days.length > 1 ? `${p.days[0]} to ${p.days.at(-1)}` : p.days[0]} />
              <BigFigure hue={4} value={num(k.lines)} label="Laser lines" note="Parts to cut, by order" />
            </ul>
            <div className="pg-says"><CapacityFirst cap={cap} /><LeftOver plan={p} cap={cap} /></div>
            <FitDays path={p.path} />
            <div className="pg-plan-day" data-few={p.days.length <= FEW || undefined}><Overview plan={p} onDay={openDay} /><Capacity cap={cap} onDay={openDay} /></div>
          </>
        )}
        {tab === "days" && <Days plan={p} day={day && p.days.includes(day) ? day : p.days[0]} onDay={openDay} />}
        {tab === "nesting" && <Nesting path={p.path} nest={nest} preview={pv} runs={runs} onRuns={setRuns} files={files} />}
        {tab === "actuals" && <Actuals path={p.path} onTyped={setTyped} onSaved={cuts.reload} />}
        <Checks plan={p} open={checks || at === "check"} onClose={() => { setChecks(false); if (at === "check") show("overview"); }} />
      </Page>
      {question}
    </div>
  );
}
