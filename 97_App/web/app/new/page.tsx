"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowRight, Boxes, CalendarClock, FileSpreadsheet, Flag, ListOrdered, Target, Terminal } from "lucide-react";
import { api, ApiError, type BuildDays, type PlanMethod, type RunRow, type RunStatus, type Scenario } from "@/lib/api";
import { useApi, useNextWorkDay, usePoll } from "@/lib/useApi";
import { isFriday, modeText, stamp } from "@/lib/format";
import { planHref } from "@/lib/plan";
import { ReleaseBadge, RunBadge } from "@/components/Badge";
import { DeleteButton } from "@/components/ConfirmDelete";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { Alert, Ltr, PageTitle, SectionCard, PageSection } from "@/components/primitives";
import { NestOptions } from "@/components/NestSettingsCard";
import type { NestValues } from "@/lib/api";
import { DayLimit, dayUnitsBody, dayUnitsValid, defaultDayUnits, DemandPicker, DemandPreviewView, LeadDays, leadValid, PriorityPicker, StartDate, TrackerPicker, WeekSheetPicker, WeeklyPlanNote } from "@/components/planner/Inputs";
import { MethodCompare } from "@/components/planner/ObjectiveCompare";
import { BuildDaysPicker, buildDaysValid, FIT_DEFAULT, FIT_INVALID, FitSettingsPicker, fitValid, PlanMethodPicker } from "@/components/planner/Methods";
import { FitPicksPicker } from "@/components/planner/FitPicks";
import { fitBody, fitPicksProblem, keepPicks, orderLines } from "@/lib/fitPicks";
import { NestPreviewCard } from "@/components/plan/NestPreviewCard";
import { FitDaysCard } from "@/components/plan/FitDaysCard";
import { PlanPreview, type PreviewState } from "@/components/planner/PlanPreview";
import { BacklogCard } from "@/components/planner/BacklogCard";
import { ManualPlan } from "@/components/planner/ManualPlan";
import type { Layout } from "@/lib/manual";
import { WhatIfCard } from "@/components/planner/WhatIfCard";
import { CapacitySummary } from "@/components/plan/PlanCapacity";
import { GenerateNesting } from "@/components/plan/PlanExtras";
import { Old } from "@/components/frame/Old";


const WAIT_FOR = "Enter the actual cuts of the accepted plan first";

export default function Page() { return <Old><NewPlan /></Old>; }

function NewPlan() {
  const [demandId, setDemandId] = useState("");
  const [sheet, setSheet] = useState(""); // weekly plan workbook: WEEK-nn sheet ("" = newest)
  const pickDemand = (id: string) => { setDemandId(id); setSheet(""); };
  const [trackerId, setTrackerId] = useState("");
  const [planMethod, setPlanMethod] = useState<PlanMethod>("by_model");
  // D190: Production Control's "Manual plan" opens this page on the manual method (?method=manual)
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
  const [leadDays, setLeadDays] = useState(4);
  const [dayUnits, setDayUnits] = useState(defaultDayUnits);
  const [applied, setApplied] = useState<Scenario | null>(null);   // what-if changes used in the plan (step 5)

  const preview = useApi(demandId ? `prev:${demandId}:${sheet}` : null, () => api.demandPreview(demandId, sheet || undefined));
  // a new demand file: its priority models start from the file's default
  const firstKey = `${demandId}:${sheet}`;
  if (preview.data && firstFor !== firstKey) {
    setFirstFor(firstKey);
    setFirst(preview.data.default_first ?? []);
  }
  const models = (preview.data?.rows ?? []).filter((r) => r.sets > 0 && r.in_library).map((r) => r.model);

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
  const fitBad = !fitOn ? null : !fitValid(fit) ? FIT_INVALID : fitPicksProblem(fit);
  const problems = [
    !demandId && "Select a demand file",
    demandId && preview.data && !preview.data.ok && "The demand file has errors",
    !start && "Select the first day",
    fri && "The first day cannot be a Friday",
    !buildDaysValid(buildDays) && "Days to build: 1–31",
    fitBad,
    !leadValid(leadDays) && "Cutting lead must be 0–30 days",
    !dayUnitsValid(dayUnits) && "Day limit: whole numbers, at least one above zero",
    pending.length > 0 && WAIT_FOR,
  ].filter(Boolean) as string[];

  // Beda 03-12: the inputs build the plan at once, scheduler only (no nesting, fast), shown as a PREVIEW; Generate
  // nesting then builds the same plan with drawings. One build at a time on the server (409 when busy): it waits for a
  // running build, never fires twice for the same inputs, and gives up after 3 refusals. The key holds EVERY input
  // (audit 03-12: a new start date did not rebuild the preview, so preview and nesting could differ).
  // D190 manual: the editor's session is made for these inputs (a new input = a new session, Beda 04-12 grill q12); the
  // preview is built only when Beda builds his layout, and it carries the layout
  const manualBase = demandId && preview.data?.ok && start && !fri && leadValid(leadDays) && dayUnitsValid(dayUnits)
    ? { demand_id: demandId, start_date: start, first, tracker_id: trackerId || null, lead_days: leadDays, sheet: sheet || null, per_day_units: dayUnitsBody(dayUnits), scenario: applied }
    : null;
  const manualFor = JSON.stringify(manualBase);
  const [manual, setManual] = useState<{ key: string; layout: Layout } | null>(null);
  const manualDays = planMethod === "manual" && manual?.key === manualFor ? manual.layout : null;
  const body = { demand_id: demandId, start_date: start, first, tracker_id: trackerId || null, lead_days: leadDays, sheet: sheet || null,
    per_day_units: dayUnitsBody(dayUnits), plan_method: planMethod, build_days: buildDays,
    ...(manualDays ? { manual_days: manualDays } : {}), ...(fitOn ? { fit: fitBody(fit) } : {}) };
  const autoKey = demandId && preview.data?.ok && start && !fri && leadValid(leadDays) && dayUnitsValid(dayUnits) && buildDaysValid(buildDays) && !pending.length
    && (planMethod !== "manual" || manualDays) && !fitBad ? JSON.stringify([body, applied]) : null;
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
  const autoReady = !!auto && !auto.runId && !auto.error && !!status && !running;
  useEffect(() => {
    if (!autoReady) return;
    const t = window.setTimeout(() => fireRef.current(), 1200);   // debounce: a quick change of sheet fires once
    return () => window.clearTimeout(t);
  }, [autoReady, auto?.key, auto?.tries]);
  const autoRow = auto?.runId ? status?.runs.find((r) => r.run_id === auto.runId) : undefined;
  const previewState: PreviewState = !auto || auto.key !== autoKey ? { kind: "idle" }
    : auto.error ? { kind: "failed", error: auto.error }
    : !auto.runId ? { kind: "waiting", why: running ? "Another build is running. The preview starts when it ends." : "Starting the preview…" }
    : !autoRow || autoRow.status === "running" ? { kind: "running", runId: auto.runId }
    : autoRow.status === "done" || (autoRow.status === "release_failed" && autoRow.excel) ? { kind: "done", run: autoRow }
    : { kind: "failed", run: autoRow, error: autoRow.error && !autoRow.error.startsWith("build stopped") ? autoRow.error   // cut by a restart: its log is gone
      : "The build stopped with an error. See the build log below." };
  const previewAgain = () => setAuto((a) => a && { ...a, runId: null, error: null, tries: 0 });

  const runCols: Col<RunRow>[] = [
    { key: "created_at", label: "Time", render: (r) => <span className="tabnum ltr">{stamp(r.created_at)}</span> },
    { key: "run_id", label: "Run", className: "code" },
    { key: "demand_file", label: "Demand file", render: (r) => <Ltr>{r.demand_file}</Ltr> },
    { key: "mode", label: "Method", value: (r) => modeText(r) },
    { key: "start_date", label: "First day", className: "tabnum" },
    { key: "nesting", label: "Nesting", value: (r) => (r.nesting === "yes" ? "Yes" : "No") },
    { key: "seconds", label: "Seconds", num: true, value: (r) => (r.seconds ? Number(r.seconds) : null) },
    { key: "status", label: "Status", render: (r) => <span className="inline-flex flex-col items-start gap-0.5"><RunBadge status={r.status} />{r.error ? <span className="text-xs text-bad-fg max-w-72 truncate" title={r.error}>{r.error}</span> : null}</span> },
    { key: "release", label: "Release check", render: (r) => (r.release ? <ReleaseBadge verdict={r.release} /> : <span className="cell-dim">—</span>) },
    { key: "excel", label: "", noFilter: true, render: (r) => (
      <span className="inline-flex items-center gap-1">
        {r.excel ? <Link className="btn btn-ghost btn-sm" href={planHref(r.excel)}>Open<ArrowRight size={13} aria-hidden /></Link> : null}
        {r.status !== "running" && <DeleteButton iconOnly what={`Build ${r.run_id}`} detail={r.excel ? "The build row and its plan file (moved to 98_Backup)." : "The build row (no plan file was made)."}
          check={() => api.deleteRunCheck(r.run_id)} onDelete={() => api.deleteRun(r.run_id)} onDone={loadStatus} />}
      </span>
    ) },
  ];

  const doneRun = previewState.kind === "done" ? previewState.run : null;
  const simBlocked = !demandId ? "Select a demand file first" : preview.data && !preview.data.ok ? "The demand file has errors" : fri ? "The first day cannot be a Friday"
    : !leadValid(leadDays) ? "Cutting lead must be 0–30 whole days" : !dayUnitsValid(dayUnits) ? "Day limit: whole numbers, at least one above zero"
    : fitBad;

  return (
    <div className="page space-y-3 sm:space-y-4">
      <PageTitle title="New plan" sub="One workflow: demand file → inputs → preview with capacity → optional what-if. Then on the plan: release check → accept → nesting (day by day if you like) → actual cuts." />

      {pending.length > 0 && (
        <Alert tone="warn">
          The next plan waits for the <b>actual cuts</b> of {pending.map((w, i) => (
            <span key={w.plan_id}>{i ? ", " : ""}{w.excel ? <Link className="underline font-semibold" href={planHref(w.excel, "&tab=actuals")}><Ltr>{w.plan_id}</Ltr></Link> : <Ltr>{w.plan_id}</Ltr>}</span>
          ))}: its open units are this plan&apos;s backlog.
          {pending.filter((w) => !w.excel).map((w) => (
            <p key={w.plan_id} className="mt-1">The folder of <Ltr>{w.plan_id}</Ltr> was deleted. {w.deleted_to
              ? <>On the server, move <b className="break-all"><Ltr>{w.deleted_to}</Ltr></b> back into <b>90_Plans</b>; its actual cuts can be entered then.</>
              : "Put it back into 90_Plans on the server; its actual cuts can be entered then."}</p>
          ))}
        </Alert>
      )}
      {backlog.data?.live_error && <Alert tone="warn">{backlog.data.live_error}</Alert>}

      <SectionCard icon={FileSpreadsheet} title="1. Demand file" description="Excel with the models, SO and TN / CB / TC / CF quantities, or the weekly plan workbook (WEEK-nn sheet)">
        <div className="space-y-4">
          <DemandPicker value={demandId} onChange={pickDemand} />
          <WeekSheetPicker demandId={demandId} preview={preview.data} value={sheet} onChange={setSheet} />
          <DemandPreviewView id={demandId} preview={preview.data} error={preview.error} onRetry={preview.reload} />
        </div>
      </SectionCard>

      <div className="grid grid-cols-1 gap-3 sm:gap-4 xl:grid-cols-2 items-start">{/* one column that cannot grow past the screen: a wide table scrolls inside its card */}
        <SectionCard icon={Target} title="2. Plan method and days" description="Every method keeps the hard rules: 30 of each assembly per day, nothing after its due day, TN + TC of one MO on the same day, one week, backlog first. Fit the nesting is the one exception: it cuts later units ahead over the 30, and its sheets a day can move a set later (both listed on the plan).">
          <div className="space-y-3">
            <PlanMethodPicker value={planMethod} onChange={setPlanMethod} />
            {fitOn && <FitSettingsPicker value={fit} onChange={setFit} />}
            <BuildDaysPicker value={buildDays} onChange={setBuildDays} />
            <MethodCompare plan={planMethod} onPick={setPlanMethod}
              blocked={simBlocked}
              body={demandId && preview.data?.ok && dayUnitsValid(dayUnits) ? { demand_id: demandId, start_date: start, first, tracker_id: trackerId || null, lead_days: leadDays, sheet: sheet || null, per_day_units: dayUnitsBody(dayUnits), ...(fitValid(fit) ? { fit: fitBody(fit, fitOn) } : {}) } : null} />
          </div>
        </SectionCard>
        <div className="flex flex-col gap-3 sm:gap-4">
          <SectionCard icon={CalendarClock} title="3. Due dates, start and day limit">
            <div className="space-y-4">
              <WeeklyPlanNote preview={preview.data} />
              {preview.data?.kind !== "weekly_plan" && <TrackerPicker value={trackerId} onChange={setTrackerId} />}
              <div className="flex flex-wrap items-start gap-6">
                <StartDate value={start} onChange={setStart} />
                <LeadDays value={leadDays} onChange={setLeadDays} />
              </div>
              <DayLimit value={dayUnits} onChange={setDayUnits} />
            </div>
          </SectionCard>
          <SectionCard icon={Flag} title="4. Models to cut first" description="In order. Click a model to remove or add it.">
            {!demandId ? <p className="text-sm text-muted">Select a demand file first.</p> : !preview.data ? <div className="skel h-16" /> : (
              <PriorityPicker all={models} value={first} onChange={setFirst} />
            )}
          </SectionCard>
          <BacklogCard />
        </div>
      </div>

      {fitOn && (
        <SectionCard icon={ListOrdered} title="Orders first and oven days for this plan"
          description="Fit the nesting only, for this plan only: the weekly sheet and the Plan Tracker do not change. The plan lists them and what they cost: the units late with them and without them.">
          {!demandId ? <p className="text-sm text-muted">Select a demand file first.</p> : !preview.data ? <div className="skel h-16" /> : (
            <FitPicksPicker lines={lines} value={fit} onChange={setFit} />
          )}
        </SectionCard>
      )}

      {planMethod === "manual" && (
        <SectionCard icon={Target} title="Manual plan" description="You place the units on the days. Hard rules block the build (30 of each assembly per day, TN + TC on one day, every unit once); late and backlog-not-first are warnings">
          <ManualPlan base={pending.length ? null : manualBase} blocked={simBlocked ?? (pending.length ? WAIT_FOR : null)}
            building={running && !!manualDays} onBuild={(layout) => setManual({ key: manualFor, layout })} />
        </SectionCard>
      )}

      <div id="what-if" className="scroll-mt-24">
      <WhatIfCard base={!simBlocked && !pending.length ? body : null} blocked={simBlocked ?? (pending.length ? WAIT_FOR : null)}
        models={(preview.data?.rows ?? []).filter((r) => r.in_library).map((r) => r.model)} start={start} dayUnits={dayUnits} applied={applied} onApply={setApplied} />
      </div>

      <PlanPreview state={previewState} onRetry={previewAgain} />
      {doneRun?.excel && <FitDaysCard path={doneRun.excel} />}
      {doneRun?.excel && <NestPreviewCard path={doneRun.excel} />}
      {doneRun?.excel && <CapacitySummary path={doneRun.excel} />}

      <SectionCard icon={Boxes} title="6. Nesting" description="The same plan again with sheet drawings (same inputs, same backlog, same days). Optional here: the plan can be accepted first and nested after, from its Nesting tab.">
        <div className="space-y-3">
          <NestOptions value={nestVals} onChange={setNestVals} disabled={!doneRun?.excel} />
          <div className="run-bar pt-3 border-t flex flex-wrap items-center gap-3">
            {doneRun?.excel ? <GenerateNesting path={doneRun.excel} nestVals={nestVals} label="Generate nesting for this plan" className="btn btn-primary btn-lg" /> : (
              <button type="button" className="btn btn-primary btn-lg" disabled><Boxes size={17} aria-hidden />Generate nesting for this plan</button>
            )}
            {doneRun?.excel && <Link className="btn btn-secondary" href={planHref(doneRun.excel)}>Open the plan<ArrowRight size={14} aria-hidden /></Link>}
            <div className="text-sm min-w-0 flex-1">
              {problems.length ? <span className="text-warn-fg font-semibold">{problems.join(" · ")}</span>
                : !doneRun ? <span className="text-muted">Waiting for the preview.</span>
                : <span className="text-muted">About 5–15 minutes. You can leave this page and come back.</span>}
            </div>
          </div>
        </div>
      </SectionCard>

      <SectionCard icon={Terminal} title="Build log"
        description={running ? <>Running: <Ltr>{status?.run_id}</Ltr> since <Ltr>{stamp(status?.started)}</Ltr>{status?.progress ? <> · <span className="tabnum">{status.progress}</span></> : null} — refreshes every 3 seconds</> : "Last build"}
        end={running ? <RunBadge status="running" /> : undefined}>
        {statusErr ? <ErrorState detail={statusErr} onRetry={loadStatus} /> : !status ? <div className="skel h-24" /> : status.log ? (
          <pre className="log max-h-80" aria-live="polite">{status.log}</pre>
        ) : <p className="text-sm text-muted">No log yet.</p>}
      </SectionCard>

      <PageSection title="Builds" description="All plans built by the app">
        {statusErr && !status ? <ErrorState detail={statusErr} onRetry={loadStatus} /> : !status ? <TableSkeleton rows={4} cols={8} /> : (
          <DataGrid cards rows={status.runs} columns={runCols} rowKey={(r) => r.run_id} exportName="runs" maxHeight="420px" emptyTitle="No builds yet" label="Builds"
            toolbarStart={<span className="inline-flex items-center gap-1.5 text-sm text-muted"><Boxes size={14} aria-hidden />{status.runs.length} builds</span>} />
        )}
      </PageSection>
    </div>
  );
}
