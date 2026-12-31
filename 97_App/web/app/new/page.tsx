"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Hammer, ScrollText, SlidersHorizontal } from "lucide-react";
import { Button, Checkbox, Failed, Field, Notice, PageBar, PageHead, Select } from "hadi-ui";
import { NEST_RUN } from "@/components/pages/nest/Generate";
import { RunJob } from "@/components/pages/RunJob";
import { Page as Room } from "hadi-ui/templates";
import { DateField, LinkButton } from "@/components/pages/bits";
import { AtFirst } from "@/components/pages/new/AtFirst";
import { Builds } from "@/components/pages/new/Builds";
import { Look } from "@/components/pages/new/Look";
import { Manual } from "@/components/pages/new/Manual";
import { More } from "@/components/pages/new/More";
import { Preview } from "@/components/pages/new/Preview";
import { lastTook, Steps } from "@/components/pages/new/Steps";
import { UploadButton } from "@/components/pages/new/Demand";
import { WeekPick } from "@/components/pages/new/WeekPick";
import { FitDays } from "@/components/pages/plan/FitDays";
import { StopBuild } from "@/components/pages/StopBuild";
import { api, type BuildDays, type PendingActuals, type PlanMethod, type RunStatus, type Scenario } from "@/lib/api";
import { progressText } from "@/lib/buildRun";
import { fitBody, fitPicksProblem, keepPicks, orderLines } from "@/lib/fitPicks";
import { changedSettings, fileLabel, fileName } from "@/lib/newPlan";
import { isFriday, isoDay, nextWorkDay, planHref, weekOf } from "@/lib/format";
import { sameLayout, type Layout } from "@/lib/manual";
import { shownOf, type Started } from "@/lib/planBuild";
import { buildDaysValid, dayUnitsBody, dayUnitsValid, defaultDayUnits, FIT_CHANGE, FIT_DEFAULT, FIT_SHEETS, fitValid, leadValid, PICK_METHODS, weekOver } from "@/lib/planInputs";
import { changed, SEE_LOG, useApi, useNextWorkDay, usePoll, useStored } from "@/lib/useApi";

const WAIT_FOR = "Enter the actual cuts of the accepted plan first";
const NEST_HINT = "The nesting of a week takes long and goes on by itself; a plan can be nested later too, on its Nesting tab.";
const NOT_NESTED = "The plan is built, but its nesting did not start";

// One workflow (Beda 03-12): the week, its first day and the order of work on one line, everything else under More; what they
// give takes the whole width. Then on the plan: release check, accept, nesting, actual cuts.
export default function NewPlan() {
  const router = useRouter();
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
  const [leadDays, setLeadDays] = useState(4);
  const [dayUnits, setDayUnits] = useState(defaultDayUnits);
  const [applied, setApplied] = useState<Scenario | null>(null);   // what-if changes used in the plan
  const [seeLog, setSeeLog] = useState(0);
  const [more, setMore] = useState(false);
  const [nestToo, setNestToo] = useStored("new-nest-too", true);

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
  // while a build that nests by itself has just ended, its nesting is about to appear: asked often until it does
  const [awaited, setAwaited] = useState(false);
  usePoll(loadStatus, status?.running || awaited ? 3000 : 15000, true);
  const running = !!status?.running;

  const fri = isFriday(start);
  const backlog = useApi("backlog", api.backlog);
  const pending = backlog.data?.pending ?? [];
  // ADR 0069: the order lines the plan's own inputs pick from (the demand's + the backlog's the build adds); a pick of a
  // line the demand no longer has (another file or week sheet) is dropped
  const lines = useMemo(() => orderLines(preview.data?.lines ?? [], backlog.data?.rows ?? []), [preview.data, backlog.data]);
  const kept = useMemo(() => keepPicks(fit, lines), [fit, lines]);
  if (preview.data && backlog.data && kept !== fit) setFit(kept);
  const fitBad = !fitOn ? null : !fitValid(fit) ? `By sheets a day: sheets a day ${FIT_SHEETS[0]} to ${FIT_SHEETS[1]}, program change ${FIT_CHANGE[0]} to ${FIT_CHANGE[1]} minutes` : fitPicksProblem(fit);

  // what the inputs lack for any plan of them (a what-if, a comparison, the manual editor), then for the build
  const inputsBad = !demandId ? "Pick the week, or upload its file" : preview.error && !preview.data ? "The demand file could not be read" : preview.data && !preview.data.ok ? "The demand file has errors" : fri ? "The first day cannot be a Friday"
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
    setStarted({ key: mine, runId: null, error: null, nest: nestToo });
    try { put({ runId: (await api.runStart({ ...b, nesting: false, scenario: applied, nest_settings: null, then_nest: nestToo })).run_id }); }
    catch (e) { put({ error: (e as Error).message }); }
    loadStatus();
  };
  const done = shown.is === "done" ? shown.run : null, path = done?.excel || null;
  // a build that runs, of these inputs or not: the server takes one at a time, so the next one waits until it ends or is stopped
  const live = running ? status : null, liveRow = live?.runs.find((r) => r.run_id === live.run_id), ours = shown.is === "running" && live?.run_id === shown.runId;
  // the nesting of the plan that is shown, running or ended
  const nesting = done ? status?.runs.find((r) => r.nest_of === done.run_id) : undefined, nestingNow = !!live && nesting?.run_id === live.run_id;
  const busy = shown.is === "starting" || shown.is === "running", other = !!live && !ours && !nestingNow;
  const notNested = !nesting && done?.error?.startsWith(NOT_NESTED) ? done.error : null;
  const wait = !!started?.nest && !!done && !nesting && !notNested && done.status === "done";
  if (wait !== awaited) setAwaited(wait);
  const capacity = useApi(path ? `cap:${path}` : null, () => api.planCapacity(path!));      // the same answer as the plan's page reads
  const openLog = () => setSeeLog((n) => n + 1);
  // the frame's "Open the build" leads here: from another page by the address, on this page by its call
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read once from the address after mount (static page)
    if (window.location.hash === "#build-log") openLog();
    window.addEventListener(SEE_LOG, openLog);
    return () => window.removeEventListener(SEE_LOG, openLog);
  }, []);

  const manualOn = planMethod === "manual";
  // the manual plan is built from its days: its own button stands under them; the bar's repeats it once they are built
  const offer = !manualOn || !!manualDays;
  // where the preview stands, in words for a screen reader; what stops the build is said on the page
  const state = busy ? (shown.is === "starting" ? "The build starts" : "Working out the plan")
    : shown.is === "done" ? (!path ? "The preview was not built" : nestingNow ? "The plan is ready and its nesting is running" : "Preview ready")
    : shown.is === "failed" ? "The preview was not built"
    : other ? (liveRow?.nest_of ? "The nesting of a plan is running" : "Another build is running")
    : missing[0] ?? (preview.loading ? "Reading the demand file" : manualOn && !manualDays ? (moved ? "The days have changed: build the preview again" : "Place the units, then build the preview")
      : shown.is === "changed" && shown.last === "plan" ? "The inputs have changed: press Build" : shown.is === "stopped" ? "The build was stopped" : "Ready to build");

  const changes = changedSettings({ method: planMethod, lead: leadDays, days: buildDays, units: dayUnits, first, usualFirst: preview.data ? preview.data.default_first ?? [] : first, tracker: !!trackerId && preview.data?.kind !== "weekly_plan", whatIf: !!applied, fit });
  const week = preview.data?.weekly?.sheet;
  const title = `Building ${(week && weekOf(week)) || (demandId ? fileLabel(fileName(demandId)) : "the plan")}`;
  const onPreview = !!path && !busy;

  // what stops the build, the first thing under the bar, in red, each with what to do
  const friNext = fri ? nextWorkDay(new Date(`${start}T00:00`)) : "";
  const over = !inputsBad ? weekOver(preview.data?.weekly, start, buildDays) : null;
  const openMore = <Button onClick={() => setMore(true)}>Open More</Button>;
  const typed = !leadValid(leadDays) || !dayUnitsValid(dayUnits) || !buildDaysValid(buildDays) || !!fitBad;

  return (
    <Room>
      <PageHead title="New plan" />
      <PageBar label="New plan: the week, its first day, the order of work, and the way on"
        views={
          <div className="pg-ask">
            <WeekPick id={demandId} sheet={sheet} preview={preview} onPick={pickDemand} onSheet={setSheet} />
            <DateField label="First cutting day" value={start} onChange={setStart} />
            <Field label="Order of work"><Select value={planMethod} onChange={(e) => setPlanMethod(e.target.value as PlanMethod)} options={PICK_METHODS.map((m) => ({ value: m.id, label: m.title }))} /></Field>
            <Button variant="quiet" icon={<SlidersHorizontal />} onClick={() => setMore(true)}>{changes.length ? `More, ${changes.length} changed` : "More"}</Button>
          </div>
        }
        actions={<>
          {live?.run_id && !nestingNow && <StopBuild key={live.run_id} runId={live.run_id} nesting={liveRow?.nesting === "yes"} onStopped={loadStatus} />}
          {offer && <span title={NEST_HINT}><Checkbox label="Nest it too" checked={nestToo} onChange={(e) => setNestToo(e.target.checked)} /></span>}
          {offer && <Button busy={busy} variant={path || !demandId ? undefined : "main"} icon={<Hammer />} disabled={!busy && (!key || other || nestingNow || !status)} onClick={() => build(body)} title={path ? "Build it again from the same inputs" : "Work out the plan of these inputs, about a minute or more. No nesting yet"}>{busy ? "Building" : path ? "Build again" : "Build"}</Button>}
          {onPreview && <LinkButton main icon={<ArrowRight />} href={planHref(path)} title="Its release check, Accept, its days and its nesting">Open the plan</LinkButton>}
        </>} />
      <span role="status" className="hd-sr">{state}</span>
      {offer && nestToo && demandId && !done && !busy && <p className="hd-note pg-changed">{NEST_HINT}</p>}
      {changes.length > 0 && <p className="hd-note pg-changed">Changed under More: {changes.join(" · ")}</p>}
      {preview.error && !preview.data && demandId && <Failed title="The demand file could not be read" onRetry={preview.reload}>{preview.error}</Failed>}
      {preview.data?.errors.map((e) => <Notice key={e} tone="danger">{e}</Notice>)}
      {preview.data && !preview.data.ok && <div><UploadButton label="Upload another file" onFile={async (f) => { const r = await api.uploadDemand(f); changed("demand"); pickDemand(r.id); }} /></div>}
      {pending.length > 0 && <Waits pending={pending} />}
      {fri && <Notice tone="danger" action={<Button onClick={() => setStart(friNext)}>Take {isoDay(friNext)}</Button>}>The first cutting day is a Friday, a day off.</Notice>}
      {over && <Notice tone="danger" action={<Button onClick={() => setBuildDays({ mode: "all" })}>Build the whole quantity</Button>}>{over}</Notice>}
      {typed && <Notice tone="danger" action={openMore}>{!leadValid(leadDays) ? "Cutting lead: a whole number, 0 to 30 days" : !dayUnitsValid(dayUnits) ? "Units a day: whole numbers up to 1,000, at least one above 0" : !buildDaysValid(buildDays) ? "Days to build: 1 to 31" : fitBad}</Notice>}
      {backlog.data?.live_error && <Notice tone="warning">{backlog.data.live_error}</Notice>}
      {statusErr && (busy || !status) && <Notice tone="warning" action={<Button onClick={loadStatus}>Try again</Button>}>{status ? "How far the build is could not be read" : "The builds could not be read, so nothing can be built yet"}: {statusErr}</Notice>}
      {!busy && other && <Notice tone="info" action={<Button icon={<ScrollText />} onClick={openLog}>See the build log</Button>}><b>{liveRow?.nest_of ? "The nesting of a plan is running" : "Another build is running"}</b> ({live!.run_id}). {progressText(live)}{progressText(live) && ". "}One plan is built at a time: Build waits until it ends or is stopped.</Notice>}
      {shown.is === "changed" && shown.last !== "nothing" && !missing.length && <Notice tone="info">{shown.last === "plan" ? "The inputs are not those of the last preview any more, so it is not shown. With the inputs as they were it comes back."
        : "The build that runs is of the inputs as they were. With those its preview shows here."}{other || !complete ? "" : manualOn ? " Build it again from the days below for these." : " Press Build for the plan of these."}</Notice>}
      {shown.is === "stopped" && <Notice tone="info">The build was stopped before it was finished. The inputs are as they were.</Notice>}
      {nestingNow && <Notice tone="info">The plan is ready. Its nesting is running; it goes on if you leave the page.</Notice>}
      {nesting && <RunJob runId={nesting.run_id} words={NEST_RUN} />}
      {notNested && <Notice tone="warning" action={<LinkButton href={planHref(path!, "&tab=nesting")}>Open its nesting</LinkButton>}>{notNested}</Notice>}
      <Look preview={preview.data} cap={onPreview ? capacity : null} onDay={(d) => router.push(planHref(path!, `&tab=days&day=${encodeURIComponent(d)}`))} />
      {manualOn && demandId && <Manual base={pending.length ? null : manualBase} blocked={blocked} stopped={missing.length > 0} building={busy || other} built={onPreview} onLayout={setBoard} onBuild={(layout) => { setBoard(layout); setManual({ key: manualFor, layout }); void build(bodyOf(layout)); }} />}
      <div className="pg-result">
      {busy ? <Steps title={title} runId={shown.is === "running" ? shown.runId : null} live={ours ? live : null} took={lastTook(status?.runs)} onLog={openLog} />
        : shown.is === "failed" || (shown.is === "done" && !path) ? (
          <Failed title="The preview was not built" onRetry={key ? () => void build(body) : undefined}>
            <span className="pg-log">{shown.is === "failed" ? shown.error : "It made no plan file."}</span>
            <Button icon={<ScrollText />} onClick={openLog}>See the build log</Button>
          </Failed>
        ) : shown.is === "done" ? (
          <>
            <Preview key={path} run={shown.run} path={path!} cap={capacity} />
            <FitDays path={path!} />
          </>
        ) : <AtFirst id={demandId} preview={preview} onPick={pickDemand} />}
      </div>
      <Builds status={status} error={statusErr} onRetry={loadStatus} seeLog={seeLog} unfolded={!demandId} />
      <More open={more} onClose={() => setMore(false)} fit={fit} onFit={setFit} lines={lines} lead={leadDays} onLead={setLeadDays} days={buildDays} onDays={setBuildDays}
        units={dayUnits} onUnits={setDayUnits} models={preview.data ? (preview.data.rows ?? []).filter((r) => r.sets > 0 && r.in_library).map((r) => r.model) : null} first={first} onFirst={setFirst}
        tracker={trackerId} onTracker={setTrackerId} demandId={demandId} preview={preview} onDeleted={() => pickDemand("")} backlog={backlog}
        compare={{ bodyOf: ready ? (picks) => ({ ...base, ...(fitValid(fit) ? { fit: fitBody(fit, picks) } : {}) }) : null, blocked: inputsBad, value: planMethod, onPick: setPlanMethod }}
        whatIf={{ base: blocked ? null : body, blocked, models: (preview.data?.rows ?? []).filter((r) => r.in_library).map((r) => r.model), start, dayUnits, applied, onApply: setApplied }} />
    </Room>
  );
}

/** The accepted plans whose actual cuts are not entered: the next plan waits for them, their open units are its backlog. */
function Waits({ pending }: { pending: PendingActuals[] }) {
  return (
    <Notice tone="danger">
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
