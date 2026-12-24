"use client";

import { useMemo } from "react";
import { Check, LayoutPanelTop, TriangleAlert } from "lucide-react";
import { api, type PlanFit, type PlanFitDay, type PlanFitLater, type PlanPicks } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { num } from "@/lib/format";
import { lineKey } from "@/lib/manual";
import { unitsText, unitsTotal } from "@/lib/plan";
import { Badge } from "@/components/Badge";
import { DataGrid, ErrorState, type Col } from "@/components/DataTable";
import { Alert, FieldLabel, Kpi, KpiStrip, Ltr, SectionCard } from "@/components/primitives";

// ADR 0067 a plan of the method Fit the nesting, as the operator will meet it (Beda 12-12: the plan is made for his
// nesting): per day the sheets the rule counted, the units it cuts ahead of later days, the units over the day limit
// (on purpose), and what the rough nesting expects of that day: whole sheets, their use, the programs and the time to change them. A
// day that would nest badly is named here and again before Accept. Read from the server (core/runner.py plan_fit, the
// engine's own day check); nothing is computed or edited here. A plan of another method shows nothing.

const TITLE = "Days for the operator's nesting";
const FLAG: Record<PlanFitDay["flags"][number], string> = { low_use: "Low sheet use", over_limit: "Over the sheets a day" };


/** The days of a Fit-the-nesting plan that would nest badly, in the engine's words ([] = none, or another method);
 *  read only while `on` (the Accept dialog is open). `loading` holds the Accept until they are read; `error` = the
 *  read failed (said in the dialog, the plan can still be accepted). */
export function useFitWarnings(path: string, on: boolean): { warnings: string[]; loading: boolean; error: string | null } {
  const f = useApi(on ? `fit:${path}` : null, () => api.planFit(path));
  return { warnings: f.data?.warnings ?? [], loading: f.loading, error: f.error };
}

/** The days that would nest badly, in the engine's words; `after` = what follows the count (the Accept dialog's). */
export function NestWarnings({ warnings, after }: { warnings: string[]; after?: string }) {
  if (!warnings.length) return null;
  return (
    <Alert tone="warn">
      <b>{warnings.length === 1 ? "One day would nest badly." : `${warnings.length} days would nest badly.`}</b>{after && ` ${after}`}
      <ul className="list-disc ps-5 mt-1">{warnings.map((w) => <li key={w}><Ltr>{w}</Ltr></li>)}</ul>
    </Alert>
  );
}

export function FitDaysCard({ path }: { path: string }) {
  const f = useApi(`fit:${path}`, () => api.planFit(path));
  if (f.error) return <SectionCard icon={LayoutPanelTop} title={TITLE}><ErrorState detail={f.error} onRetry={f.reload} /></SectionCard>;
  if (!f.data?.available) return null;
  return <FitBody fit={f.data} />;
}

function FitBody({ fit }: { fit: PlanFit }) {
  const days = fit.days ?? [], later = fit.later ?? [], warnings = fit.warnings ?? [];
  const nested = days.some((d) => d.expected);
  const dayCols = useMemo<Col<PlanFitDay>[]>(() => [
    { key: "day", label: "Day", className: "tabnum whitespace-nowrap", pin: true },
    { key: "sheets", label: "Sheets (net)", num: true, title: "The day's net sheets, as the rule counted them against the sheets a day", render: (d) => num(d.sheets, 1) },
    { key: "ahead", label: "Cut ahead", title: "Units this day cuts earlier than Batch by model had them", value: (d) => unitsTotal(d.ahead) || null,
      render: (d) => (unitsTotal(d.ahead) ? <Ltr className="tabnum">{unitsText(d.ahead)}</Ltr> : <span className="cell-dim">—</span>) },
    { key: "over", label: "Over the day limit", title: "Units over the day's units of an assembly, on purpose (this method only)", value: (d) => unitsTotal(d.over) || null,
      render: (d) => (unitsTotal(d.over) ? <Ltr className="tabnum">{unitsText(d.over)}</Ltr> : <span className="cell-dim">—</span>) },
    { key: "exp", label: "Expected sheets", num: true, title: "Whole sheets by the rough nesting", value: (d) => d.expected?.sheets ?? null },
    { key: "use", label: "Use %", num: true, value: (d) => d.expected?.use_pct ?? null, render: (d) => (d.expected?.use_pct == null ? "" : num(d.expected.use_pct, 1)) },
    { key: "programs", label: "Programs", num: true, value: (d) => d.expected?.programs ?? null },
    { key: "change", label: "Change time (h)", num: true, title: `Programs × ${fit.change_min} minutes`, value: (d) => d.expected?.change_h ?? null,
      render: (d) => (d.expected ? num(d.expected.change_h, 1) : "") },
    { key: "flags", label: "Check", value: (d) => (d.flags.length ? d.flags.map((x) => FLAG[x]).join(", ") : d.expected ? "OK" : ""),
      render: (d) => (d.flags.length
        ? <span className="inline-flex flex-wrap gap-1">{d.flags.map((x) => <Badge key={x} tone="warning" icon={<TriangleAlert size={12} />}>{FLAG[x]}</Badge>)}</span>
        : d.expected ? <Badge tone="success" icon={<Check size={12} />}>OK</Badge> : <span className="cell-dim" title="A day this build did not make">—</span>) },
  ], [fit.change_min]);
  const laterCols = useMemo<Col<PlanFitLater>[]>(() => [
    { key: "model", label: "Model", className: "code", pin: true },
    { key: "so", label: "SO", className: "code" },
    { key: "mo", label: "MO", className: "code" },
    { key: "assy", label: "Assemblies", className: "tabnum" },
    { key: "units", label: "Units", num: true },
    { key: "was", label: "Batch by model", className: "tabnum whitespace-nowrap" },
    { key: "now", label: "This plan", className: "tabnum whitespace-nowrap" },
  ], []);

  return (
    <SectionCard icon={LayoutPanelTop} title={TITLE}
      description={<>Plan method Fit the nesting: each day is held to <b className="tabnum">{fit.sheets_per_day}</b> net sheets and a light day cuts whole later BoMs ahead.</>}>
      <div className="space-y-3">
        <KpiStrip label="Fit the nesting" tight>
          <Kpi label="Sheets a day" value={fit.sheets_per_day ?? "—"} />
          <Kpi label="Plan days" hint="The days this plan takes; Batch by model's days beside it"
            value={<>{fit.days_after ?? days.length}{fit.days_before !== fit.days_after && <span className="text-sm font-normal text-muted"> was {fit.days_before}</span>}</>} />
          <Kpi label="Cut ahead" value={unitsTotal(fit.ahead_units)} hint={`Units cut on an earlier day than Batch by model had them${unitsText(fit.ahead_units) ? `: ${unitsText(fit.ahead_units)}` : ""}`} />
          <Kpi label="Moved later" value={fit.later_sets ?? 0} tone={fit.later_sets ? "text-warn-fg" : ""} hint="Sets the sheets a day moved later than Batch by model had them" />
        </KpiStrip>
        <NestWarnings warnings={warnings} />
        {fit.picks && <PicksBlock picks={fit.picks} />}
        {!nested && <Alert tone="info">The expected sheets, their use and the programs show once the plan&apos;s rough nesting is made.</Alert>}
        <DataGrid dense cards rows={days} columns={dayCols} rowKey={(d) => d.day} exportName="fit_days" maxHeight="420px" filters={false} search={false}
          label="Days for the operator's nesting" emptyTitle="No days" />
        {later.length > 0 && (
          <div className="space-y-1">
            <FieldLabel>Moved later by the sheets a day</FieldLabel>
            <DataGrid dense cards rows={later} columns={laterCols} rowKey={(r, i) => `${r.model}|${r.so}|${r.mo}|${r.assy}|${r.was}|${r.now}|${i}`} exportName="fit_later" maxHeight="260px"
              filters={false} search={false} label="Sets moved later by the sheets a day" />
          </div>
        )}
      </div>
    </SectionCard>
  );
}

type FirstRow = PlanPicks["orders_first"][number] & { place: number };
type OvenRow = PlanPicks["oven_days"][number];
type LaterRow = PlanPicks["later"][number];
const LINE_COLS = [
  { key: "model", label: "Model", className: "code whitespace-nowrap", pin: true },
  { key: "so", label: "SO", className: "code whitespace-nowrap" },
  { key: "mo", label: "MO", className: "code whitespace-nowrap" },
] as const;
type Cut = Pick<FirstRow, "units" | "first_day" | "last_day" | "late">;
const CUT_COLS: Col<Cut>[] = [
  { key: "units", label: "Units", value: (r) => unitsTotal(r.units), className: "whitespace-nowrap", render: (r) => <Ltr className="tabnum">{unitsText(r.units)}</Ltr> },
  { key: "first_day", label: "First cut", className: "tabnum whitespace-nowrap" },
  { key: "last_day", label: "Last cut", className: "tabnum whitespace-nowrap" },
  { key: "late", label: "Late units", title: "Units of the line cut after their cutting due in this plan", value: (r) => r.late || null,
    render: (r) => (r.late ? <Badge tone="warning" icon={<TriangleAlert size={12} />}>{r.late} late</Badge> : <Badge tone="success" icon={<Check size={12} />}>On time</Badge>) },
];

/** ADR 0069 the plan's own inputs as the plan cut them, and their price (the engine's figures: fit_nesting.picks_report). */
function PicksBlock({ picks }: { picks: PlanPicks }) {
  const first = useMemo<FirstRow[]>(() => picks.orders_first.map((r, i) => ({ ...r, place: i + 1 })), [picks.orders_first]);
  const firstCols = useMemo<Col<FirstRow>[]>(() => [{ key: "place", label: "#", num: true }, ...LINE_COLS, ...CUT_COLS], []);
  const ovenCols = useMemo<Col<OvenRow>[]>(() => [
    ...LINE_COLS,
    { key: "sheet_due", label: "Cutting due on the sheet", className: "tabnum", value: (r) => r.sheet_due.join(", ") },
    { key: "day", label: "Oven day typed", className: "tabnum whitespace-nowrap" },
    { key: "cut_due", label: "Cutting due in this plan", className: "tabnum whitespace-nowrap" },
    ...CUT_COLS,
  ], []);
  const laterCols = useMemo<Col<LaterRow>[]>(() => [
    ...LINE_COLS,
    { key: "late", label: "Late units", num: true },
    { key: "late_without", label: "Without them", num: true },
  ], []);
  const more = picks.late_units - picks.late_units_without, out = picks.left_out;
  return (
    <div className="space-y-2">
      <FieldLabel>This plan&apos;s own inputs</FieldLabel>
      <Alert tone={more > 0 ? "warn" : "info"}>
        Units cut after their cutting due: <b className="tabnum">{picks.late_units}</b> in this plan, <b className="tabnum">{picks.late_units_without}</b> in the same plan without these inputs
        {more > 0 ? <> (<b className="tabnum">{more}</b> more).</> : more < 0 ? <> (<b className="tabnum">{-more}</b> fewer).</> : <> (the same).</>}
        {picks.oven_days.length > 0 && " A line with a typed oven day is counted against that day."}
      </Alert>
      {out.length > 0 && (
        <Alert tone="warn">
          <b>{out.length === 1 ? "One picked line has nothing to cut in this plan" : `${out.length} picked lines have nothing to cut in this plan`}</b> (cut already, or left out by the build), so the plan was made without {out.length === 1 ? "it" : "them"}:{" "}
          <Ltr>{out.map((l) => [l.model, l.so, l.mo].filter(Boolean).join(" / ")).join("; ")}</Ltr>
        </Alert>
      )}
      {first.length > 0 && (
        <div className="space-y-1">
          <FieldLabel>Orders first</FieldLabel>
          <DataGrid dense cards rows={first} columns={firstCols} rowKey={lineKey} exportName="fit_orders_first" maxHeight="260px" filters={false} search={false} label="Orders first in this plan" />
        </div>
      )}
      {picks.oven_days.length > 0 && (
        <div className="space-y-1">
          <FieldLabel>Oven days typed for this plan</FieldLabel>
          <DataGrid dense cards rows={picks.oven_days} columns={ovenCols} rowKey={lineKey} exportName="fit_oven_days" maxHeight="260px" filters={false} search={false} label="Oven days typed for this plan" />
        </div>
      )}
      {picks.later.length > 0 && (
        <div className="space-y-1">
          <FieldLabel>Order lines with more late units than without these inputs</FieldLabel>
          <DataGrid dense cards rows={picks.later} columns={laterCols} rowKey={lineKey} exportName="fit_picks_later" maxHeight="260px" filters={false} search={false} label="Order lines with more late units" />
        </div>
      )}
    </div>
  );
}
