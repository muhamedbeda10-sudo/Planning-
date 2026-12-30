"use client";

import { useEffect, useMemo, useState } from "react";
import { ArrowRight, Hammer, ScrollText } from "lucide-react";
import { Button, Combobox, Failed, Field, Job, Notice, PageBar, PageHead, Section, Status } from "hadi-ui";
import { Page as Room } from "hadi-ui/templates";
import { DateField, LinkButton, NumberField, Unread } from "@/components/pages/bits";
import { DeletePlan } from "@/components/pages/DeletePlan";
import { Generate, NEST_RUN } from "@/components/pages/nest/Generate";
import { Rough } from "@/components/pages/nest/Rough";
import { Backlog } from "@/components/pages/new/Backlog";
import { Builds } from "@/components/pages/new/Builds";
import { AtFirst } from "@/components/pages/new/AtFirst";
import { Demand, fileName, received, UploadButton } from "@/components/pages/new/Demand";
import { FitPicks } from "@/components/pages/new/FitPicks";
import { Limits } from "@/components/pages/new/Limits";
import { Manual } from "@/components/pages/new/Manual";
import { Method } from "@/components/pages/new/Method";
import { NestSettings } from "@/components/pages/new/NestSettings";
import { Preview } from "@/components/pages/new/Preview";
import { WhatIf } from "@/components/pages/new/WhatIf";
import { FitDays } from "@/components/pages/plan/FitDays";
import { RunJob } from "@/components/pages/RunJob";
import { StopBuild } from "@/components/pages/StopBuild";
import { api, type BuildDays, type DemandPreview, type NestValues, type PendingActuals, type PlanMethod, type RunStatus, type Scenario } from "@/lib/api";
import { progressText } from "@/lib/buildRun";
import { fitBody, fitPicksProblem, keepPicks, orderLines } from "@/lib/fitPicks";
import { isFriday, planHref } from "@/lib/format";
import { sameLayout, type Layout } from "@/lib/manual";
import { nestValuesBad } from "@/lib/nestValues";
import { shownOf, type Started } from "@/lib/planBuild";
import { buildDaysValid, dayUnitsBody, dayUnitsValid, defaultDayUnits, FIT_CHANGE, FIT_DEFAULT, FIT_SHEETS, fitValid, leadValid, weekOver } from "@/lib/planInputs";
import { SEE_LOG, useApi, useNextWorkDay, usePoll } from "@/lib/useApi";

const WAIT_FOR = "Enter the actual cuts of the accepted plan first";

// One workflow (Beda 03-12): the inputs at the start, what they give beside them. Then on the plan: release check, accept, nesting,
// actual cuts.
export default function NewPlan() {
  const [demandId, setDemandId] = useState("");
  const [sheet, setSheet] = useState(""); // weekly plan workbook: WEEK-nn sheet ("" = newest)
  const pickDemand = (id: string) => { setDemandId(id); setSheet(""); };
  const [trackerId, setTrackerId] = useState("");
  const [planMethod, setPlanMethod] = useState<PlanMethod>("by_model");
  // D190: a link can open this page on the manual method (?method=manual)
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read once from the address after mount (static page)
    if (new URLSearchParams(window.location.search).get("method") === "manual") setPlanMethod("manual");
  }, []);
  // ADR 0067: the settings of Fit the nesting go with that method only (the server refuses them with another)
  const [fit, setFit] = useState(FIT_DEFAULT);
  const fitOn = planMethod === "fit_nesting";
  const [buildDays, setBuildDays] = useState<BuildDays>({ mode: "week" });
  const [first, setFirst] = useState<string[]>([]);
  const [firstFor, setFirstFor] = useState("");
  const defStart = useNextWorkDay();
  const [startPicked, setStart] = useState("");
  const start = startPicked || defStart;
  const [nestVals, setNestVals] = useState<NestValues | null>(null);
  const [nestRun, setNestRun] = useState<{ path: string; id: string } | null>(null);
  const [leadDays, setLeadDays] = useState(4);
  const [dayUnits, setDayUnits] = useState(defaultDayUnits);
  const [applied, setApplied] = useState<Scenario | null>(null);   // what-if changes used in the plan
  const [seeLog, setSeeLog] = useState(0);

  const preview = useApi(demandId ? `prev:${demandId}:${sheet}` : null, () => api.demandPreview(demandId, sheet || undefined));
  // a new demand file: its priority models start from the file's default
  const firstKey = `${demandId}:${sheet}`;
  if (preview.data && firstFor !== firstKey) {
    setFirstFor(firstKey);
    setFirst(preview.data.default_first ?? []);
  }

  const [status, setStatus] = useState<RunStatus | null>(null);
  const [statusErr, setStatusErr] = useState<string | null>(null);
  const loadStatus = () => api.runStatus().then((s) => { setStatus(s); setStatusErr(null); }, (e: Error) => setStatusErr(e.message));
  usePoll(loadStatus, status?.running ? 3000 : 15000, true);
  const running = !!status?.running;

  const fri = isFriday(start);
  const backlog = useApi("backlog", api.backlog);
  const pending = backlog.data?.pending ?? [];
  // ADR 0069: the order lines the plan's own inputs pick from (the demand's + the backlog's the build adds); a pick of a
  // line the demand no longer has (another file or week sheet) is dropped
  const lines = useMemo(() => orderLines(preview.data?.lines ?? [], backlog.data?.rows ?? []), [preview.data, backlog.data]);
  const kept = useMemo(() => keepPicks(fit, lines), [fit, lines]);
  if (preview.data && backlog.data && kept !== fit) setFit(kept);
  const fitBad = !fitOn ? null : !fitValid(fit) ? `Fit the nesting: sheets a day ${FIT_SHEETS[0]} to ${FIT_SHEETS[1]}, program change ${FIT_CHANGE[0]} to ${FIT_CHANGE[1]} minutes` : fitPicksProblem(fit);

  // what the inputs lack for any plan of them (a what-if, a comparison, the manual editor), then for the build
  const inputsBad = !demandId ? "Pick a demand file" : preview.error && !preview.data ? "The demand file could not be read" : preview.data && !preview.data.ok ? "The demand file has errors" : fri ? "The first day cannot be a Friday"
    : !leadValid(leadDays) ? "Cutting lead: a whole number, 0 to 30 days" : !dayUnitsValid(dayUnits) ? "Units a day: whole numbers up to 1,000, at least one above 0" : fitBad;
  const blocked = inputsBad ?? (pending.length ? WAIT_FOR : null);
  const missing = [inputsBad, !buildDaysValid(buildDays) && "Days to build: 1 to 31", !inputsBad && weekOver(preview.data?.weekly, start, buildDays), pending.length > 0 && WAIT_FOR].filter(Boolean) as string[];
  const ready = !inputsBad && !!preview.data && !!start;
  const base = { demand_id: demandId, start_date: start, first, tracker_id: trackerId || null, lead_days: leadDays, sheet: sheet || null, per_day_units: dayUnitsBody(dayUnits) };

  // F1 (efficiency plan, 30-12): a change of an input reads the demand file again and builds nothing; Build builds the plan of
  // the inputs as they stand, scheduler only (no nesting), shown as a PREVIEW; Generate nesting then builds the same plan with
  // drawings. One build at a time on the server. What is shown is always of the inputs on the page: the key holds EVERY input
  // (audit 03-12: a new start date did not rebuild the preview, so preview and nesting could differ).
  // D190 manual: the editor's session is made for these inputs (a new input = a new session, Beda 04-12 grill q12); the
  // preview is built only when Beda builds his layout, and it carries the layout
  const manualBase = ready ? { ...base, scenario: applied } : null;
  const manualFor = JSON.stringify(manualBase);
  const [manual, setManual] = useState<{ key: string; layout: Layout } | null>(null);
  const built = planMethod === "manual" && manual?.key === manualFor ? manual.layout : null;
  // the preview is of the days it was built from: one card moved since, and it goes (Undo brings it back)
  const [board, setBoard] = useState<Layout | null>(null);
  const moved = !!built && !!board && !sameLayout(built, board), manualDays = moved ? null : built;
  const bodyOf = (days: Layout | null) => ({ ...base, plan_method: planMethod, build_days: buildDays, ...(days ? { manual_days: days } : {}), ...(fitOn ? { fit: fitBody(fit) } : {}) });
  const body = bodyOf(manualDays), keyOf = (b: typeof body) => JSON.stringify([b, applied]);
  const complete = ready && !missing.length, key = complete && (planMethod !== "manual" || manualDays) ? keyOf(body) : null;
  const [started, setStarted] = useState<Started | null>(null);
  const listed = started?.runId ? status?.runs.find((r) => r.run_id === started.runId) : undefined;
  if (started && listed && started.row !== listed) setStarted({ ...started, row: listed });
  const shown = shownOf(started, key, status?.runs ?? null);
  const build = async (b: typeof body) => {
    const mine = keyOf(b), put = (s: Partial<Started>) => setStarted((was) => (was?.key === mine ? { ...was, ...s } : was));
    setStarted({ key: mine, runId: null, error: null });
    try { put({ runId: (await api.runStart({ ...b, nesting: false, scenario: applied, nest_settings: null })).run_id }); }
    catch (e) { put({ error: (e as Error).message }); }
    loadStatus();
  };
  const done = shown.is === "done" ? shown.run : null, path = done?.excel || null;
  // a build that runs, of these inputs or not: the server takes one at a time, so the next one waits until it ends or is stopped
  const live = running ? status : null, liveRow = live?.runs.find((r) => r.run_id === live.run_id), ours = shown.is === "running" && live?.run_id === shown.runId;
  const busy = shown.is === "starting" || shown.is === "running", other = !!live && !ours;
  const rough = useApi(path ? `nprev:${path}` : null, () => api.planNestPreview(path!));
  const settings = useApi("nest_settings", api.nestSettings), nestNow = nestVals ?? settings.data?.values ?? null;
  const openLog = () => setSeeLog((n) => n + 1);
  // the frame's "Open the build" leads here: from another page by the address, on this page by its call
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read once from the address after mount (static page)
    if (window.location.hash === "#build-log") openLog();
    window.addEventListener(SEE_LOG, openLog);
    return () => window.removeEventListener(SEE_LOG, openLog);
  }, []);

  // the bar stays in sight while the inputs are changed: where the preview stands, and the way on
  const state = busy ? <Status tone="info">{shown.is === "starting" ? "The build starts" : "Working out the plan"}</Status>
    : shown.is === "done" ? (path ? <Status tone="success">Preview ready</Status> : <Status tone="danger">The preview was not built</Status>)
    : shown.is === "failed" ? <Status tone="danger">The preview was not built</Status>
    : other ? <Status tone="info">Another build is running</Status>
    : <Status tone="neutral">{missing[0] ?? (preview.loading ? "Reading the demand file" : planMethod === "manual" && !manualDays ? moved ? "The days have changed: build the preview again" : "Place the units, then build the preview"
      : shown.is === "changed" && shown.last === "plan" ? "The inputs have changed: press Build" : shown.is === "stopped" ? "The build was stopped" : "Ready to build")}</Status>;
  // the manual plan is built from its days: its own button stands under them; this one repeats it once they are built
  const offer = planMethod !== "manual" || !!manualDays;

  // what is left out of the plan first: it is what would be missed
  const said = [...(preview.data?.warnings ?? [])].sort((a, b) => Number(b.includes("left out")) - Number(a.includes("left out")));

  return (
    <Room>
      <PageHead named title="New plan" sub="Set the inputs, then Build. Then on the plan: release check, accept, nesting, actual cuts." />
      <PageBar label="New plan: its preview and the way on" views={<span role="status">{state}</span>}
        actions={<>
          {live?.run_id && live.run_id !== nestRun?.id && <StopBuild key={live.run_id} runId={live.run_id} nesting={liveRow?.nesting === "yes"} onStopped={loadStatus} />}
          {offer && <Button variant={key && !path ? "main" : undefined} icon={<Hammer />} busy={busy} disabled={!key || other || !status} onClick={() => build(body)} title={path ? "Build it again from the same inputs" : "Work out the plan of these inputs, about a minute or more. No nesting yet"}>{path ? "Build again" : "Build"}</Button>}
          {path && <LinkButton main icon={<ArrowRight />} href={planHref(path)} title="Its release check, Accept, its days and its nesting">Open the plan</LinkButton>}
        </>} />
      {pending.length > 0 && <Waits pending={pending} />}
      {backlog.data?.live_error && <Notice tone="warning">{backlog.data.live_error}</Notice>}
      <div className="pg-new">
        <div className="pg-inputs" role="region" aria-label="Inputs of the plan">
          <Demand id={demandId} onPick={pickDemand} sheet={sheet} onSheet={setSheet} preview={preview} />
          <Dates preview={preview.data} reading={!!demandId && preview.loading && !preview.data} tracker={trackerId} onTracker={setTrackerId} start={start} onStart={setStart} friday={fri} lead={leadDays} onLead={setLeadDays} />
          <Method value={planMethod} onChange={setPlanMethod} fit={fit} onFit={setFit} days={buildDays} onDays={setBuildDays} blocked={inputsBad}
            compare={ready ? (picks) => ({ ...base, ...(fitValid(fit) ? { fit: fitBody(fit, picks) } : {}) }) : null} />
          {fitOn && preview.data && <FitPicks lines={lines} value={fit} onChange={setFit} />}
          <Limits units={dayUnits} onUnits={setDayUnits} models={preview.data ? (preview.data.rows ?? []).filter((r) => r.sets > 0 && r.in_library).map((r) => r.model) : null} first={first} onFirst={setFirst} />
          <Backlog backlog={backlog} />
          <WhatIf base={blocked ? null : body} blocked={blocked} models={(preview.data?.rows ?? []).filter((r) => r.in_library).map((r) => r.model)} start={start} dayUnits={dayUnits} applied={applied} onApply={setApplied} />
        </div>
        <div className="pg-given" role="region" aria-label="What the inputs give">
          {!!said.length && <Notice tone="warning"><b>The demand file: {said.length === 1 ? "one thing" : `${said.length} things`} to look at</b><ul className="pg-list">{said.map((w) => <li key={w}>{w}</li>)}</ul></Notice>}
          {planMethod === "manual" && <Manual base={pending.length ? null : manualBase} blocked={blocked} building={busy || other} onLayout={setBoard} onBuild={(layout) => { setBoard(layout); setManual({ key: manualFor, layout }); void build(bodyOf(layout)); }} />}
          {nestRun && nestRun.path !== path && <RunJob runId={nestRun.id} words={{ ...NEST_RUN, ended: "It has ended; its row stands under Builds." }} onAgain={() => setNestRun(null)} />}
          {statusErr && busy && <Notice tone="warning" action={<Button onClick={loadStatus}>Try again</Button>}>How far the build is could not be read: {statusErr}</Notice>}
          {!path && !busy && other && !nestRun && <Section title="Running now"><Job title={`Another build is running (${live!.run_id})`} state="running" words={`${progressText(live)}${progressText(live) && ". "}One plan is built at a time: Build waits until it ends or is stopped.`} /></Section>}
          {shown.is === "starting" || shown.is === "running" ? <Section title="Preview"><Job title="Working out the plan" state="running" words={<>{(ours && progressText(live)) || "A minute or more"} <span className="hd-muted">{shown.is === "running" && shown.runId}</span></>} /></Section>
            : shown.is !== "done" && shown.is !== "failed" ? (
              <>
                {shown.is === "changed" && shown.last !== "nothing" && !missing.length && <Notice tone="info">{shown.last === "plan" ? "The inputs are not those of the last preview any more, so it is not shown. With the inputs as they were it comes back."
                  : "The build that runs is of the inputs as they were. With those its preview shows here."}{other || !complete ? "" : planMethod === "manual" ? " Build it again from the days above for these." : " Press Build for the plan of these."}</Notice>}
                {shown.is === "stopped" && <Notice tone="info">The build was stopped before it was finished. The inputs are as they were.</Notice>}
                <AtFirst id={demandId} preview={preview} missing={missing} next={other ? "Build waits until the running build ends or is stopped." : planMethod === "manual" ? "Its preview is built from the days above, with “Build the preview from this plan”." : "Press Build: it places them on the days, about a minute or more."} />
              </>
            ) : shown.is === "failed" || !path ? (
              <Section title="Preview" end={<Button icon={<ScrollText />} onClick={openLog}>See the build log</Button>}>
                <Failed title="The preview was not built" onRetry={key ? () => void build(body) : undefined}><span className="pg-log">{shown.is === "failed" ? shown.error : "It made no plan file."}</span></Failed>
              </Section>
            ) : (
              <>
                <Preview key={path} run={shown.run} path={path} />
                <FitDays path={path} />
                <Section title="Nesting" note="Now, or on the plan once it is accepted">
                  <Generate key={path} path={path} days={rough.data?.days ?? []} values={nestNow} bad={nestValuesBad(nestNow, settings.data?.schema ?? [])} run={nestRun?.path === path ? nestRun.id : null} onRun={(id) => { setNestRun(id ? { path, id } : null); loadStatus(); settings.reload(); }}>
                    <p className="hd-muted">The same plan again with sheet drawings: the same inputs, backlog and days. About 5 to 15 minutes; the page can be left meanwhile.</p>
                    <NestSettings settings={settings} value={nestNow} onChange={setNestVals} running={running} />
                  </Generate>
                </Section>
              </>
            )}
        </div>
      </div>
      {path && <Rough key={path} path={path} preview={rough} />}
      <Builds status={status} error={statusErr} onRetry={loadStatus} seeLog={seeLog} />
    </Room>
  );
}

/** The accepted plans whose actual cuts are not entered: the next plan waits for them, their open units are its backlog. */
function Waits({ pending }: { pending: PendingActuals[] }) {
  return (
    <Notice tone="warning">
      <div className="pg-words">
        <p>The next plan waits for the <b>actual cuts</b> of {pending.length === 1 ? "an accepted plan" : `${pending.length} accepted plans`}: the open units are its backlog.</p>
        {pending.map((w) => w.excel ? <div key={w.plan_id}><LinkButton href={planHref(w.excel, "&tab=actuals")}>Enter the actual cuts of {w.plan_id}</LinkButton></div> : (
          <p key={w.plan_id}>The folder of {w.plan_id} was deleted. {w.deleted_to
            ? <>On the server, move <b>{w.deleted_to}</b> back into <b>90_Plans</b>; its actual cuts can be entered then.</>
            : "Put it back into 90_Plans on the server; its actual cuts can be entered then."}</p>
        ))}
      </div>
    </Notice>
  );
}

/** The first day, the lead (D067), and where the due dates come from: the weekly plan itself (D068) or a Plan Tracker. */
function Dates({ preview, reading, tracker, onTracker, start, onStart, friday, lead, onLead }: {
  preview: DemandPreview | null; reading: boolean; tracker: string; onTracker: (id: string) => void; start: string; onStart: (d: string) => void; friday: boolean; lead: number; onLead: (n: number) => void;
}) {
  const w = preview?.kind === "weekly_plan" ? preview.weekly : undefined, weekly = preview?.kind === "weekly_plan";
  return (
    <Section title="Dates">
      <div className="hd-stack">
        <div className="pg-two-fields">
          <DateField label="First cutting day" hint="Friday is a day off" error={friday && "Friday is a day off: pick another day"} value={start} onChange={onStart} />
          <NumberField label="Cutting lead" unit="days" value={lead} onChange={onLead} hint="Cut this long before the plan's date" error={!leadValid(lead) && "A whole number, 0 to 30"} />
        </div>
        {w && <p className="hd-muted">Due dates: the oven loading days of {w.sheet}, {w.oven_days[0]} to {w.oven_days[w.oven_days.length - 1]}. {w.balances} balances of earlier weeks are cut first.</p>}
        {!weekly && !reading && <Tracker value={tracker} onChange={onTracker} />}
      </div>
    </Section>
  );
}

function Tracker({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const list = useApi("trackers", api.trackers);
  return (
    <>
      {list.error && <Unread what="The Plan Trackers" of={list} />}
      <Field label="Due dates from a Plan Tracker"><Combobox label="Plan Tracker" all="No due dates" value={value || null} onChange={(v) => onChange(v ?? "")} options={(list.data ?? []).map((t) => ({ value: t.id, label: `${t.name} · ${received(t)}` }))} /></Field>
      <div className="hd-row">
        <UploadButton label="Upload a Tracker" onFile={async (f) => { const r = await api.uploadTracker(f); list.reload(); onChange(r.id); }} />
        {value && <DeletePlan thing="file" what={fileName(value)} detail="The uploaded Plan Tracker (and any identical copies of it)." onDelete={() => api.deleteUpload("tracker", value)} onDone={() => { onChange(""); list.reload(); }} />}
      </div>
    </>
  );
}
