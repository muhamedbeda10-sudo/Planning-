"use client";

import { useMemo } from "react";
import { DataTable, Failed, Figure, Figures, Notice, Section, Status, type Column } from "hadi-ui";
import { api, type PlanFit, type PlanFitDay, type PlanFitLater, type PlanPicks } from "@/lib/api";
import { num } from "@/lib/format";
import { lineKey } from "@/lib/manual";
import { unitsText, unitsTotal } from "@/lib/plan";
import { useApi } from "@/lib/useApi";
import { Code, exportAs } from "../bits";

// ADR 0067 a plan of the method Fit the nesting, as the operator will meet it (Beda 12-12: the plan is made for his nesting):
// per day the sheets the rule counted, the units it cuts ahead of later days, the units over the day limit (on purpose), and
// what the rough nesting expects of that day: whole sheets, their use, the programs and the time to change them. A day that
// would nest badly is named here and again before Accept. Read from the server (core/runner.py plan_fit, the engine's own day
// check); nothing is computed or edited here. A plan of another method shows nothing.

const TITLE = "Days for the operator's nesting";
const FLAG: Record<PlanFitDay["flags"][number], string> = { low_use: "Low sheet use", over_limit: "Over the sheets a day" };
const units = (u: PlanFitDay["ahead"]) => (unitsTotal(u) ? <Code>{unitsText(u)}</Code> : undefined);

/** The days that would nest badly, in the engine's words; `after` = what follows the count (the Accept window's). */
export function BadDays({ warnings, after }: { warnings: string[]; after?: string }) {
  if (!warnings.length) return null;
  return (
    <Notice tone="warning">
      <b>{warnings.length === 1 ? "One day would nest badly." : `${warnings.length} days would nest badly.`}</b>{after && ` ${after}`}
      <ul className="pg-list">{warnings.map((w) => <li key={w}><Code>{w}</Code></li>)}</ul>
    </Notice>
  );
}

export function FitDays({ path }: { path: string }) {
  const f = useApi(`fit:${path}`, () => api.planFit(path));
  if (f.error) return <Section title={TITLE}><Failed title="The days could not be read" onRetry={f.reload}>{f.error}</Failed></Section>;
  if (!f.data?.available) return null;
  return <Body fit={f.data} />;
}

function Body({ fit }: { fit: PlanFit }) {
  const days = fit.days ?? [], later = fit.later ?? [];
  const nested = days.some((d) => d.expected);
  const dayCols = useMemo<Column<PlanFitDay>[]>(() => [
    { id: "day", header: "Day", pinned: true, width: 120, value: (d) => d.day },
    { id: "sheets", header: "Sheets (net)", kind: "number", value: (d) => d.sheets, cell: (d) => num(d.sheets, 1), about: { counts: "The day's net sheets, as the rule counted them against the sheets a day" } },
    { id: "ahead", header: "Cut ahead", kind: "number", width: 170, value: (d) => unitsTotal(d.ahead) || null, cell: (d) => units(d.ahead), about: { counts: "Units this day cuts earlier than Batch by model had them" } },
    { id: "over", header: "Over the day limit", kind: "number", width: 170, value: (d) => unitsTotal(d.over) || null, cell: (d) => units(d.over), about: { counts: "Units over the day's units of an assembly, on purpose (this method only)" } },
    { id: "exp", header: "Expected sheets", kind: "number", width: 130, value: (d) => d.expected?.sheets ?? null, about: { counts: "Whole sheets by the rough nesting" } },
    { id: "use", header: "Use %", kind: "number", width: 90, value: (d) => d.expected?.use_pct ?? null },
    { id: "programs", header: "Programs", kind: "number", width: 100, value: (d) => d.expected?.programs ?? null },
    { id: "change", header: "Change time (h)", kind: "number", width: 130, value: (d) => d.expected?.change_h ?? null, about: { rule: `Programs × ${fit.change_min} minutes` } },
    { id: "flags", header: "Check", width: 250, value: (d) => (d.flags.length ? d.flags.map((x) => FLAG[x]).join(", ") : d.expected ? "OK" : ""),
      cell: (d) => (d.flags.length ? <span className="hd-row">{d.flags.map((x) => <Status key={x} tone="warning">{FLAG[x]}</Status>)}</span> : d.expected ? <Status tone="success">OK</Status> : undefined) },
  ], [fit.change_min]);
  return (
    <Section title={TITLE} note={<>Plan method Fit the nesting: each day is held to {fit.sheets_per_day} net sheets, and a light day cuts whole later BoMs ahead.</>}>
      <div className="hd-stack">
        <BadDays warnings={fit.warnings ?? []} />
        {fit.picks && <Picks picks={fit.picks} />}
        {!nested && <Notice tone="info">The expected sheets, their use and the programs show once the plan&apos;s rough nesting is made.</Notice>}
        <Figures label="Fit the nesting">
          <Figure value={fit.sheets_per_day ?? "—"} label="Sheets a day" />
          <Figure value={fit.days_after ?? days.length} label="Plan days" note={fit.days_before !== fit.days_after ? `${fit.days_before} by Batch by model` : "as Batch by model"} />
          <Figure value={unitsTotal(fit.ahead_units)} label="Units cut ahead" note={unitsText(fit.ahead_units) || undefined} />
          <Figure value={fit.later_sets ?? 0} label="Sets moved later" tone={fit.later_sets ? "warning" : undefined} note="than Batch by model had them" />
        </Figures>
        <DataTable label={TITLE} noun={{ one: "day", other: "days" }} rows={days} columns={dayCols} rowKey={(d) => d.day} phone="cards" onExport={exportAs("fit_days", dayCols)} />
        {later.length > 0 && <Later rows={later} />}
      </div>
    </Section>
  );
}

const LINE = [
  { id: "model", header: "Model", pinned: true, width: 150, value: (r: { model: string }) => r.model },
  { id: "so", header: "SO", width: 120, value: (r: { so: string }) => r.so },
  { id: "mo", header: "MO", width: 150, value: (r: { mo: string }) => r.mo },
];
const LATER: Column<PlanFitLater & { at: number }>[] = [
  ...LINE,
  { id: "assy", header: "Assemblies", width: 120, value: (r) => r.assy },
  { id: "units", header: "Units", kind: "number", value: (r) => r.units },
  { id: "was", header: "Batch by model", width: 130, value: (r) => r.was },
  { id: "now", header: "This plan", width: 130, value: (r) => r.now },
];
function Later({ rows }: { rows: PlanFitLater[] }) {
  const all = useMemo(() => rows.map((r, at) => ({ ...r, at })), [rows]);
  return (
    <Section level={3} title="Moved later by the sheets a day">
      <DataTable label="Sets moved later by the sheets a day" noun={{ one: "set", other: "sets" }} rows={all} columns={LATER} rowKey={(r) => String(r.at)} phone="cards" pageSize={25} onExport={exportAs("fit_later", LATER)} />
    </Section>
  );
}

type First = PlanPicks["orders_first"][number] & { place: number };
type Oven = PlanPicks["oven_days"][number];
type LaterLine = PlanPicks["later"][number];
type Cut = Pick<First, "units" | "first_day" | "last_day" | "late">;
const CUT: Column<Cut>[] = [
  { id: "units", header: "Units", kind: "number", width: 170, value: (r) => unitsTotal(r.units), cell: (r) => <Code>{unitsText(r.units)}</Code> },
  { id: "first_day", header: "First cut", width: 120, value: (r) => r.first_day },
  { id: "last_day", header: "Last cut", width: 120, value: (r) => r.last_day },
  { id: "late", header: "Late units", kind: "number", width: 120, value: (r) => r.late || null, about: { counts: "Units of the line cut after their cutting due in this plan" },
    cell: (r) => <Status tone={r.late ? "warning" : "success"}>{r.late ? `${r.late} late` : "On time"}</Status> },
];
const FIRST: Column<First>[] = [{ id: "place", header: "#", kind: "number", width: 60, value: (r) => r.place }, ...LINE, ...CUT];
const OVEN: Column<Oven>[] = [
  ...LINE,
  { id: "sheet_due", header: "Cutting due on the sheet", width: 190, value: (r) => r.sheet_due.join(", ") },
  { id: "day", header: "Oven day typed", width: 140, value: (r) => r.day },
  { id: "cut_due", header: "Cutting due in this plan", width: 190, value: (r) => r.cut_due },
  ...CUT,
];
const LATE: Column<LaterLine>[] = [
  ...LINE,
  { id: "late", header: "Late units", kind: "number", value: (r) => r.late },
  { id: "late_without", header: "Without them", kind: "number", width: 130, value: (r) => r.late_without },
];

/** ADR 0069 the plan's own inputs as the plan cut them, and their price (the engine's figures: fit_nesting.picks_report). */
function Picks({ picks }: { picks: PlanPicks }) {
  const first = useMemo<First[]>(() => picks.orders_first.map((r, i) => ({ ...r, place: i + 1 })), [picks.orders_first]);
  const more = picks.late_units - picks.late_units_without, out = picks.left_out;
  return (
    <Section level={3} title="This plan's own inputs">
      <div className="hd-stack">
        <Notice tone={more > 0 ? "warning" : "info"}>
          Units cut after their cutting due: <b>{picks.late_units}</b> in this plan, <b>{picks.late_units_without}</b> in the same plan without these inputs
          {more > 0 ? <> (<b>{more}</b> more).</> : more < 0 ? <> (<b>{-more}</b> fewer).</> : <> (the same).</>}
          {picks.oven_days.length > 0 && " A line with a typed oven day is counted against that day."}
        </Notice>
        {out.length > 0 && (
          <Notice tone="warning">
            <b>{out.length === 1 ? "One picked line has nothing to cut in this plan" : `${out.length} picked lines have nothing to cut in this plan`}</b> (cut already, or left out by the build), so the plan was made without {out.length === 1 ? "it" : "them"}:{" "}
            <Code>{out.map((l) => [l.model, l.so, l.mo].filter(Boolean).join(" / ")).join("; ")}</Code>
          </Notice>
        )}
        {first.length > 0 && <Lines title="Orders first" file="fit_orders_first" rows={first} columns={FIRST} />}
        {picks.oven_days.length > 0 && <Lines title="Oven days typed for this plan" file="fit_oven_days" rows={picks.oven_days} columns={OVEN} />}
        {picks.later.length > 0 && <Lines title="Order lines with more late units than without these inputs" file="fit_picks_later" rows={picks.later} columns={LATE} />}
      </div>
    </Section>
  );
}

function Lines<T extends { model: string; so: string; mo: string }>({ title, file, rows, columns }: { title: string; file: string; rows: T[]; columns: Column<T>[] }) {
  return (
    <div className="pg-named">
      <b>{title}</b>
      <DataTable label={title} noun={{ one: "line", other: "lines" }} rows={rows} columns={columns} rowKey={lineKey} phone="cards" zoom={false} onExport={exportAs(file, columns)} />
    </div>
  );
}
