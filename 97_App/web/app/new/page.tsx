"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ArrowRight, Boxes, CalendarClock, FileSpreadsheet, Flag, Loader2, Target, Terminal } from "lucide-react";
import { api, ApiError, type BuildDays, type NestMethod, type PlanMethod, type RunRow, type RunStatus, type Scenario, type Weights } from "@/lib/api";
import { useApi, useNextWorkDay, usePoll } from "@/lib/useApi";
import { isFriday, modeText, stamp } from "@/lib/format";
import { planHref } from "@/lib/plan";
import { ReleaseBadge, RunBadge } from "@/components/Badge";
import { DeleteButton } from "@/components/ConfirmDelete";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { Alert, Ltr, PageTitle, SectionCard } from "@/components/primitives";
import { NestOptions } from "@/components/NestSettingsCard";
import type { NestValues } from "@/lib/api";
import { DayLimit, dayUnitsBody, dayUnitsValid, defaultDayUnits, DemandPicker, DemandPreviewView, LeadDays, leadValid, PriorityPicker, StartDate, TrackerPicker, WeekSheetPicker, WeeklyPlanNote, weightsValid } from "@/components/planner/Inputs";
import { MethodCompare } from "@/components/planner/ObjectiveCompare";
import { BuildDaysPicker, buildDaysValid, NestMethodPicker, PlanMethodPicker } from "@/components/planner/Methods";
import { NestPreviewCard } from "@/components/plan/NestPreviewCard";
import { PlanPreview, type PreviewState } from "@/components/planner/PlanPreview";
import { BacklogCard } from "@/components/planner/BacklogCard";
import { ManualPlan } from "@/components/planner/ManualPlan";
import type { Layout } from "@/lib/manual";
import { WhatIfCard } from "@/components/planner/WhatIfCard";
import { CapacitySummary } from "@/components/plan/PlanCapacity";
import { GenerateNesting } from "@/components/plan/PlanExtras";


// D080: the nesting method sets these engine switches, so they are not offered twice
const NEST_HIDDEN = ["nest_mode", "repeat_extra_max"];

export default function NewPlan() {
  const [demandId, setDemandId] = useState("");
  const [sheet, setSheet] = useState(""); // weekly plan workbook: WEEK-nn sheet ("" = newest)
  const pickDemand = (id: string) => { setDemandId(id); setSheet(""); };
  const [trackerId, setTrackerId] = useState("");
  const weights: Weights = "balanced";        // D079: the plan method sets the objective (kept for the what-if)
  const [planMethod, setPlanMethod] = useState<PlanMethod>("by_model");
  // D190: Production Control's "Manual plan" opens this page on the manual method (?method=manual)
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read once from the address after mount (static page)
    if (new URLSearchParams(window.location.search).get("method") === "manual") setPlanMethod("manual");
  }, []);
  const [nestMethod, setNestMethod] = useState<NestMethod>("repeat_fill");
  const [buildDays, setBuildDays] = useState<BuildDays>({ mode: "week" });
  const pickMethods = (p: PlanMethod, n: NestMethod) => { setPlanMethod(p); setNestMethod(n); };
  const NEST_HIDE = NEST_HIDDEN;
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
  // spec #124: connected to Production Control, a plan's actual cuts are read live from its machines there
  const fromPc = !!useApi("ping", api.ping).data?.connected;
  const waitFor = fromPc ? "Bring the accepted plan onto the machines in Production Control first" : "Enter the actual cuts of the accepted plan first";
  const problems = [
    !demandId && "Select a demand file",
    demandId && preview.data && !preview.data.ok && "The demand file has errors",
    !start && "Select the first day",
    fri && "The first day cannot be a Friday",
    !weightsValid(weights) && "All custom objective weights are zero",
    !buildDaysValid(buildDays) && "Days to build: 1–31",
    !leadValid(leadDays) && "Cutting lead must be 0–30 days",
    !dayUnitsValid(dayUnits) && "Day limit: whole numbers, at least one above zero",
    pending.length > 0 && waitFor,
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
  const body = { demand_id: demandId, start_date: start, first, weights, tracker_id: trackerId || null, lead_days: leadDays, sheet: sheet || null,
    per_day_units: dayUnitsBody(dayUnits), plan_method: planMethod, nest_method: nestMethod, build_days: buildDays,
    ...(manualDays ? { manual_days: manualDays } : {}) };
  const autoKey = demandId && preview.data?.ok && start && !fri && leadValid(leadDays) && dayUnitsValid(dayUnits) && weightsValid(weights) && buildDaysValid(buildDays) && !pending.length
    && (planMethod !== "manual" || manualDays) ? JSON.stringify([body, applied]) : null;
  const [auto, setAuto] = useState<{ key: string; runId: string | null; error: string | null; tries: number } | null>(null);
  if (autoKey && auto?.key !== autoKey) setAuto({ key: autoKey, runId: null, error: null, tries: 0 });
  const fireRef = useRef<() => void>(() => {});
  useEffect(() => {
    fireRef.current = () => {
      const key = autoKey;
      if (!key) return;
      api.runStart({ ...body, mode: "auto", per_day: 0, nesting: false, scenario: applied, nest_settings: null }).then(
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
    : { kind: "failed", run: autoRow, error: "The build stopped with an error. See the build log below." };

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
          onDelete={() => api.deleteRun(r.run_id)} onDone={loadStatus} />}
      </span>
    ) },
  ];

  const doneRun = previewState.kind === "done" ? previewState.run : null;
  const simBlocked = !demandId ? "Select a demand file first" : preview.data && !preview.data.ok ? "The demand file has errors" : fri ? "The first day cannot be a Friday"
    : !leadValid(leadDays) ? "Cutting lead must be 0–30 whole days" : !dayUnitsValid(dayUnits) ? "Day limit: whole numbers, at least one above zero" : null;

  return (
    <div className="page space-y-3 sm:space-y-4">
      <PageTitle title="New plan" sub="One workflow: demand file → inputs → preview with capacity → optional what-if → nesting. Then on the plan: release check → accept → actual cuts." />

      {pending.length > 0 && (
        <Alert tone="warn">
          The next plan waits for the <b>actual cuts</b> of {pending.map((w, i) => (
            <span key={w.plan_id}>{i ? ", " : ""}{w.excel ? <Link className="underline font-semibold" href={planHref(w.excel, "&tab=actuals")}><Ltr>{w.plan_id}</Ltr></Link> : <Ltr>{w.plan_id}</Ltr>}</span>
          ))}: its open units are this plan&apos;s backlog.
          {fromPc && <> They come from its machines in Production Control: bring it there first (Machine plan → From Planning).</>}
        </Alert>
      )}
      {backlog.data?.live_error && (
        <Alert tone="warn">The machines&apos; records could not be read just now ({backlog.data.live_error}). The backlog shown is the last one read; a build reads them again and waits if they still cannot be read.</Alert>
      )}

      <SectionCard icon={FileSpreadsheet} tone={1} title="1. Demand file" description="Excel with the models, SO and TN / CB / TC / CF quantities, or the weekly plan workbook (WEEK-nn sheet)">
        <div className="space-y-4">
          <DemandPicker value={demandId} onChange={pickDemand} />
          <WeekSheetPicker demandId={demandId} preview={preview.data} value={sheet} onChange={setSheet} />
          <DemandPreviewView id={demandId} preview={preview.data} error={preview.error} onRetry={preview.reload} />
        </div>
      </SectionCard>

      <div className="grid gap-3 sm:gap-4 xl:grid-cols-2 items-start">
        <SectionCard icon={Target} tone={2} title="2. Plan method, nesting method and days" description="Every method keeps the hard rules: 30 of each assembly per day, nothing after its due day, TN + TC of one MO on the same day, one week, backlog first">
          <div className="space-y-3">
            <PlanMethodPicker value={planMethod} onChange={setPlanMethod} />
            <NestMethodPicker value={nestMethod} onChange={setNestMethod} />
            <BuildDaysPicker value={buildDays} onChange={setBuildDays} />
            <MethodCompare plan={planMethod} nest={nestMethod} onPick={pickMethods}
              blocked={simBlocked}
              body={demandId && preview.data?.ok && dayUnitsValid(dayUnits) ? { demand_id: demandId, start_date: start, first, tracker_id: trackerId || null, lead_days: leadDays, sheet: sheet || null, per_day_units: dayUnitsBody(dayUnits), nest_method: nestMethod } : null} />
          </div>
        </SectionCard>
        <div className="flex flex-col gap-3 sm:gap-4 min-w-0">
          <SectionCard icon={CalendarClock} tone={3} title="3. Due dates, start and day limit">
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
          <SectionCard icon={Flag} tone={4} title="4. Models to cut first" description="In order. Click a model to remove or add it.">
            {!demandId ? <p className="text-sm text-muted">Select a demand file first.</p> : !preview.data ? <div className="skel h-16" /> : (
              <PriorityPicker all={models} value={first} onChange={setFirst} />
            )}
          </SectionCard>
          <BacklogCard />
        </div>
      </div>

      {planMethod === "manual" && (
        <SectionCard icon={Target} tone={2} title="Manual plan" description="You place the units on the days. Hard rules block the build (30 of each assembly per day, TN + TC on one day, every unit once); late and backlog-not-first are warnings">
          <ManualPlan base={pending.length ? null : manualBase} blocked={simBlocked ?? (pending.length ? waitFor : null)}
            building={running && !!manualDays} onBuild={(layout) => setManual({ key: manualFor, layout })} />
        </SectionCard>
      )}

      <div id="what-if" className="scroll-mt-16">
      <WhatIfCard base={!simBlocked && !pending.length ? body : null} blocked={simBlocked ?? (pending.length ? waitFor : null)}
        models={(preview.data?.rows ?? []).filter((r) => r.in_library).map((r) => r.model)} start={start} dayUnits={dayUnits} applied={applied} onApply={setApplied} />
      </div>

      <PlanPreview state={previewState} />
      {doneRun?.excel && <NestPreviewCard path={doneRun.excel} />}
      {doneRun?.excel && <CapacitySummary path={doneRun.excel} />}

      <SectionCard icon={Boxes} tone={4} title="6. Nesting" description="The same plan again with sheet drawings (same inputs, same backlog, same days). Then open the plan for release, accept and actual cuts.">
        <div className="space-y-3">
          <NestOptions value={nestVals} onChange={setNestVals} disabled={!doneRun?.excel} hide={NEST_HIDE} />
          <div className="run-bar pt-3 border-t flex flex-wrap items-center gap-3">
            {doneRun?.excel ? <GenerateNesting path={doneRun.excel} nestVals={nestVals} nestMethod={nestMethod} label="Generate nesting for this plan" className="btn btn-primary btn-lg" /> : (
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

      <SectionCard icon={Terminal} tone={5} title="Build log"
        description={running ? <>Running: <Ltr>{status?.run_id}</Ltr> since <Ltr>{stamp(status?.started)}</Ltr> — refreshes every 3 seconds</> : "Last build"}
        end={running ? <span className="pill pill-info"><Loader2 size={12} className="animate-spin" aria-hidden />Running</span> : undefined}>
        {statusErr ? <ErrorState detail={statusErr} onRetry={loadStatus} /> : !status ? <div className="skel h-24" /> : status.log ? (
          <pre className="log max-h-80" aria-live="polite">{status.log}</pre>
        ) : <p className="text-sm text-muted">No log yet.</p>}
      </SectionCard>

      <SectionCard flat padded={false} title="Builds" description="All plans built by the app">
        {statusErr && !status ? <ErrorState detail={statusErr} onRetry={loadStatus} /> : !status ? <TableSkeleton rows={4} cols={8} /> : (
          <DataGrid cards rows={status.runs} columns={runCols} rowKey={(r) => r.run_id} exportName="runs" maxHeight="420px" emptyTitle="No builds yet" label="Builds"
            toolbarStart={<span className="inline-flex items-center gap-1.5 text-sm text-muted"><Boxes size={14} aria-hidden />{status.runs.length} builds</span>} />
        )}
      </SectionCard>
    </div>
  );
}
