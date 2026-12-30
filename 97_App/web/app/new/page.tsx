"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowRight, ScrollText } from "lucide-react";
import { Button, Combobox, Empty, Failed, Field, Job, Loading, Notice, PageBar, PageHead, Section, Status } from "hadi-ui";
import { Page as Room } from "hadi-ui/templates";
import { DateField, LinkButton, NumberField, Unread } from "@/components/pages/bits";
import { DeletePlan } from "@/components/pages/DeletePlan";
import { Generate, NEST_RUN } from "@/components/pages/nest/Generate";
import { Rough } from "@/components/pages/nest/Rough";
import { Backlog } from "@/components/pages/new/Backlog";
import { Builds } from "@/components/pages/new/Builds";
import { Demand, fileName, received, UploadButton } from "@/components/pages/new/Demand";
import { FitPicks } from "@/components/pages/new/FitPicks";
import { Limits } from "@/components/pages/new/Limits";
import { Manual } from "@/components/pages/new/Manual";
import { Method } from "@/components/pages/new/Method";
import { NestSettings, nestValuesBad } from "@/components/pages/new/NestSettings";
import { Preview } from "@/components/pages/new/Preview";
import { WhatIf } from "@/components/pages/new/WhatIf";
import { FitDays } from "@/components/pages/plan/FitDays";
import { RunJob } from "@/components/pages/RunJob";
import { api, ApiError, type BuildDays, type DemandPreview, type NestValues, type PendingActuals, type PlanMethod, type RunStatus, type Scenario } from "@/lib/api";
import { progressText } from "@/lib/buildRun";
import { fitBody, fitPicksProblem, keepPicks, orderLines } from "@/lib/fitPicks";
import { isFriday, planHref } from "@/lib/format";
import { sameLayout, type Layout } from "@/lib/manual";
import { buildDaysValid, dayUnitsBody, dayUnitsValid, defaultDayUnits, FIT_CHANGE, FIT_DEFAULT, FIT_SHEETS, fitValid, leadValid, weekOver } from "@/lib/planInputs";
import { SEE_LOG, useApi, useNextWorkDay, usePoll } from "@/lib/useApi";

const WAIT_FOR = "Enter the actual cuts of the accepted plan first";
/** What the preview is doing. An old result is never shown for new inputs: it goes as soon as one of them changes. */
type Shown = { is: "none" } | { is: "waiting"; why: string } | { is: "running"; runId: string } | { is: "done"; run: RunStatus["runs"][number] } | { is: "failed"; error: string };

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

  // Beda 03-12: the inputs build the plan at once, scheduler only (no nesting, fast), shown as a PREVIEW; Generate
  // nesting then builds the same plan with drawings. One build at a time on the server (409 when busy): it waits for a
  // running build, never fires twice for the same inputs, and gives up after 3 refusals. The key holds EVERY input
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
  const body = { ...base, plan_method: planMethod, build_days: buildDays, ...(manualDays ? { manual_days: manualDays } : {}), ...(fitOn ? { fit: fitBody(fit) } : {}) };
  const autoKey = ready && !missing.length && (planMethod !== "manual" || manualDays) ? JSON.stringify([body, applied]) : null;
  const [auto, setAuto] = useState<{ key: string; runId: string | null; error: string | null; tries: number } | null>(null);
  if (autoKey && auto?.key !== autoKey) setAuto({ key: autoKey, runId: null, error: null, tries: 0 });
  const fireRef = useRef<() => void>(() => {});
  useEffect(() => {
    fireRef.current = () => {
      const key = autoKey;
      if (!key) return;
      api.runStart({ ...body, nesting: false, scenario: applied, nest_settings: null }).then(
        (r) => { setAuto((a) => (a?.key === key ? { ...a, runId: r.run_id } : a)); loadStatus(); },
        (e: Error) => setAuto((a) => (a?.key !== key ? a
          : e instanceof ApiError && e.status === 409 ? { ...a, tries: a.tries + 1, error: a.tries + 1 >= 3 ? e.message : null }
          : { ...a, error: e.message })),
      );
    };
  });
  // only while the inputs are the ones it is for: inputs that came back (Undo) start the wait anew
  const autoReady = !!auto && auto.key === autoKey && !auto.runId && !auto.error && !!status && !running;
  useEffect(() => {
    if (!autoReady) return;
    const t = window.setTimeout(() => fireRef.current(), 1200);   // debounce: a quick change of sheet fires once
    return () => window.clearTimeout(t);
  }, [autoReady, auto?.key, auto?.tries]);
  // its build was in the list and is gone from it: deleted, or, older than all of the list, only pushed out by newer ones
  const listed = auto?.runId ? status?.runs.find((r) => r.run_id === auto.runId) : undefined;
  const [seen, setSeen] = useState(listed);
  if (listed && seen !== listed) setSeen(listed);
  const was = seen?.run_id === auto?.runId ? seen : undefined, row = listed ?? (was && was.status !== "running" && status!.runs.length >= 30 && was.created_at < (status!.runs.at(-1)?.created_at ?? "") ? was : undefined);
  const shown: Shown = !auto || auto.key !== autoKey ? { is: "none" }
    : auto.error ? { is: "failed", error: auto.error }
    : !auto.runId ? { is: "waiting", why: running ? `Another build is running${progressText(status) && ` (${progressText(status)})`}. The preview starts when it ends.` : "It starts in a moment." }
    : !row && was ? { is: "failed", error: "Its build was deleted." }
    : !row || row.status === "running" ? { is: "running", runId: auto.runId }
    : row.status === "done" || (row.status === "release_failed" && row.excel) ? { is: "done", run: row }
    : { is: "failed", error: row.error && !row.error.startsWith("build stopped") ? row.error   // cut by a restart: its log is gone
      : "The build stopped with an error. The build log says where." };
  const previewAgain = () => setAuto((a) => a && { ...a, runId: null, error: null, tries: 0 });
  const done = shown.is === "done" ? shown.run : null, path = done?.excel || null;
  const live = shown.is === "running" && status?.running && status.run_id === shown.runId ? status : null;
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

  // the bar stays in sight while the inputs are changed: what the preview is doing, and the way on
  const state = shown.is === "done" ? (path ? <Status tone="success">Preview ready</Status> : <Status tone="danger">The preview was not built</Status>)
    : shown.is === "failed" ? <Status tone="danger">The preview was not built</Status>
    : shown.is === "none" ? <Status tone="neutral">{missing[0] ?? (preview.loading ? "Reading the demand file" : planMethod === "manual" ? moved ? "The days have changed: build the preview again" : "Place the units, then build the preview" : "No preview yet")}</Status>
    : <Status tone="info">{shown.is === "waiting" ? "The preview waits" : "Working out the plan"}</Status>;

  // what is left out of the plan first: it is what would be missed
  const said = [...(preview.data?.warnings ?? [])].sort((a, b) => Number(b.includes("left out")) - Number(a.includes("left out")));

  return (
    <Room>
      <PageHead named title="New plan" sub="Its plan is worked out as the inputs change. Then on the plan: release check, accept, nesting, actual cuts." />
      <PageBar label="New plan: its preview and the way on" views={<span role="status">{state}</span>}
        actions={path && <LinkButton main icon={<ArrowRight />} href={planHref(path)} title="Its release check, Accept, its days and its nesting">Open the plan</LinkButton>} />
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
          {planMethod === "manual" && <Manual base={pending.length ? null : manualBase} blocked={blocked} building={running && !!manualDays} onLayout={setBoard} onBuild={(layout) => { setBoard(layout); setManual({ key: manualFor, layout }); }} />}
          {nestRun && nestRun.path !== path && <RunJob runId={nestRun.id} words={{ ...NEST_RUN, ended: "It has ended; its row stands under Builds." }} onAgain={() => setNestRun(null)} />}
          {statusErr && (shown.is === "waiting" || shown.is === "running") && <Notice tone="warning" action={<Button onClick={loadStatus}>Try again</Button>}>How far the build is could not be read: {statusErr}</Notice>}
          {shown.is === "none" ? (
            <Section title="Preview">
              {demandId && preview.loading ? <Loading rows={6} label="Reading the demand file" />
                : planMethod === "manual" && !missing.length ? <p className="hd-muted">{moved ? "The days above have changed since the last preview: build it again with" : "It is built from the days above, with"} “Build the preview from this plan”.</p>
                : <Empty title={missing.length ? "The plan stands here once the inputs are complete" : "The plan stands here"}>{missing.map((m) => <span key={m} className="pg-line">{m}</span>)}</Empty>}
            </Section>
          ) : shown.is === "waiting" ? <Section title="Preview"><Job title="The preview waits" state="running" words={shown.why} /></Section>
            : shown.is === "running" ? <Section title="Preview"><Job title="Working out the plan" state="running" words={<>{progressText(live) || "About a minute"} <span className="hd-muted">{shown.runId}</span></>} /></Section>
            : shown.is === "failed" || !path ? (
              <Section title="Preview" end={<Button icon={<ScrollText />} onClick={openLog}>See the build log</Button>}>
                <Failed title="The preview was not built" onRetry={previewAgain}><span className="pg-log">{shown.is === "failed" ? shown.error : "It made no plan file."}</span></Failed>
              </Section>
            ) : (
              <>
                <Preview key={path} run={shown.run} path={path} />
                <FitDays path={path} />
                <Section title="Nesting" note="Now, or on the plan once it is accepted">
                  <Generate key={path} path={path} days={rough.data?.days ?? []} values={nestNow} bad={nestValuesBad(nestNow)} run={nestRun?.path === path ? nestRun.id : null} onRun={(id) => { setNestRun(id ? { path, id } : null); loadStatus(); }}>
                    <p className="hd-muted">The same plan again with sheet drawings: the same inputs, backlog and days. About 5 to 15 minutes; the page can be left meanwhile.</p>
                    <NestSettings settings={settings} value={nestNow} onChange={setNestVals} />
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
