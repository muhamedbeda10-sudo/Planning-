"use client";

import { useMemo, useState } from "react";
import { CalendarSync } from "lucide-react";
import { Button, Dialog, Figure, Figures, Link, Notice, Section, Status, type Column, type Tone } from "hadi-ui";
import { Part } from "@/components/pages/PartSign";
import { api, type PlanReplan, type ReplanDay, type ReplanLine, type ReplanOf } from "@/lib/api";
import type { RunWords } from "@/lib/buildRun";
import { askedText } from "@/lib/change";
import { isoDay, planHref } from "@/lib/format";
import { unitsText, unitsTotal } from "@/lib/plan";
import type { Loaded } from "@/lib/useApi";
import { useToast } from "@/components/Toast";
import { ASSEMBLY, Code, exportAs, LINE, useTable, Table } from "../bits";
import { useCutAsk } from "../CutAsk";
import { RunJob } from "../RunJob";

// ADR 0072 (#518) a re-plan of an accepted plan of the method Fit the nesting: the plan keeps the day being cut and the days
// before it, a new plan is built for what it has not cut. Three pieces of the plan page: the action on the accepted plan, the
// build it starts, and on the re-plan what it moved against that plan's days (shown before Accept). Everything is read from the
// server (core/runner.py plan_replan) once by the plan page, which hands it to these and to Accept; nothing is computed here.

const RUN: RunWords = {
  name: "Re-plan", ended: "This re-plan has ended; its row stands under Earlier builds on New plan.", made: "The re-plan is built",
  madeBadly: "The re-plan was built", stopped: "The re-plan stopped", open: "Open the re-plan",
};

/** The build of a re-plan, under the page's first line while it runs and after it: its new plan, or why it stopped. */
export const ReplanBuild = ({ runId, onAgain }: { runId: string; onAgain: () => void }) => <RunJob runId={runId} words={RUN} onAgain={onAgain} />;

/** "Re-plan" on an accepted Fit-the-nesting plan (nothing on any other plan). A plan that cannot be planned again now says why in
 *  the window. */
export function ReplanAction({ path, rp, onStarted }: { path: string; rp: Loaded<PlanReplan>; onStarted: (runId: string) => void }) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [cutAsk, question] = useCutAsk("Plan days again that are being cut?", "Plan again anyway");
  const d = rp.data;
  if (!d || !d.offer || d.replaced_by) return null;      // a plan re-planned already: ReplanMoves links its re-plan
  const go = async () => {
    setBusy(true);
    try {
      const r = await cutAsk((ok) => api.replanPlan(path, ok));
      if (!r) { setBusy(false); return; }
      setOpen(false); onStarted(r.run_id);
      toast(`Re-plan started (${r.run_id}). Its progress shows here.`);
    } catch (e) { toast((e as Error).message, true); rp.reload(); }
    setBusy(false);
  };
  return (
    <>
      <Button icon={<CalendarSync />} title="Plan again, from the recorded production, the days this plan has not started" onClick={() => setOpen(true)}>Re-plan</Button>
      <Dialog open={open} onClose={() => { if (!busy) setOpen(false); }} title="Re-plan from recorded production?" actions={<>
        <Button onClick={() => setOpen(false)} disabled={busy}>{d.ok ? "Cancel" : "Close"}</Button>
        {d.ok && <Button variant="main" icon={<CalendarSync />} busy={busy} onClick={go}>Re-plan</Button>}
      </>}>
        <div className="pg-words">
          {d.ok && d.frozen_day && d.first_day ? (
            <>
              <p>This plan keeps its days up to <b>{isoDay(d.frozen_day)}</b> as they are: the day being cut, or its next day when today is not one of its days.</p>
              <p>
                A new plan is built from <b>{isoDay(d.first_day)}</b> for the units this plan has not cut and does not keep
                {unitsTotal(d.units) > 0 && <> (<Code>{unitsText(d.units ?? undefined)}</Code> by the cuts last read)</>}, with the same method, settings and
                weekly sheet. The actual cuts are read again first.
              </p>
              <p className="hd-muted">Nothing changes until the new plan is accepted. It shows what moved before that.</p>
            </>
          ) : <Notice tone="warning">{d.reason ?? "This plan cannot be planned again now."}</Notice>}
        </div>
      </Dialog>
      {question}
    </>
  );
}

const CHANGE: Record<ReplanLine["change"], { text: string; tone: Tone }> = {
  sooner: { text: "Ends sooner", tone: "success" },
  later: { text: "Ends later", tone: "warning" },
  more: { text: "Not cut: planned again", tone: "info" },
  fewer: { text: "Cut ahead: left out", tone: "info" },
  days: { text: "Other days", tone: "neutral" },
};
/** a line's states: what changed, and the day it ends when its units changed too (the counts above take both) */
const changes = (r: ReplanLine) => [r.change, ...(r.ends !== "same" && r.ends !== r.change ? [r.ends] : [])];
const cutsText = (c: ReplanLine["before"]) => c.map((x) => `${x.day} ${x.units}`).join(" · ");

/** On a re-plan: the plan it plans again, the day that plan keeps, and what moved against its later days. On a plan a re-plan
 *  took over: the day it keeps and the link to that re-plan (a re-plan planned again shows both). Nothing on any other plan. */
export function ReplanMoves({ rp: d }: { rp: PlanReplan | null }) {
  if (!d) return null;
  return (
    <>
      {d.replaced_by && d.kept_until && (
        <Notice tone="info">
          This plan was planned again. It keeps its days up to <b>{isoDay(d.kept_until)}</b>; the later days are plan <PlanLink id={d.replaced_by} path={d.replaced_by_path} />.
        </Notice>
      )}
      {d.change && <Notice tone="info">Plan <PlanLink id={d.change.plan} path={d.change.path} /> with a change: {askedText(d.change.change)}.{d.change.accept_by && <> Accept it by <b>{isoDay(d.change.accept_by)}</b>. Were sheets cut since it was worked out? Record them on Today and work it out again: after the accept they can no longer be recorded.</>}</Notice>}
      {d.of && <Moved rp={d.of} />}
    </>
  );
}

const PlanLink = ({ id, path }: { id: string; path?: string | null }) => (path ? <Link href={planHref(path)}><Code>{id}</Code></Link> : <Code>{id}</Code>);

const DAYS: Column<ReplanDay>[] = [
  { id: "day", header: "Day", pinned: true, width: 120, value: (r) => r.day },
  { id: "before", header: "Accepted plan", kind: "number", width: 180, value: (r) => unitsTotal(r.before) || null, cell: (r) => (unitsTotal(r.before) ? <Code>{unitsText(r.before)}</Code> : undefined), about: { counts: "Units of the accepted plan's day, after the day it keeps" } },
  { id: "after", header: "This plan", kind: "number", width: 180, value: (r) => unitsTotal(r.after) || null, cell: (r) => (unitsTotal(r.after) ? <Code>{unitsText(r.after)}</Code> : undefined) },
  { id: "diff", header: "Units ±", kind: "number", value: (r) => unitsTotal(r.after) - unitsTotal(r.before) },
];
const LINES: Column<ReplanLine>[] = [
  ...LINE, ASSEMBLY,
  { id: "before", header: "Accepted plan", width: 190, value: (r) => cutsText(r.before) },
  { id: "after", header: "This plan", width: 190, value: (r) => cutsText(r.after) },
  { id: "units", header: "Units ±", kind: "number", width: 90, value: (r) => r.units_after - r.units_before },
  { id: "change", header: "Change", width: 300, value: (r) => changes(r).map((c) => CHANGE[c].text).join(" · "),
    cell: (r) => <span className="hd-row pg-wrap">{changes(r).map((c) => <Status key={c} tone={CHANGE[c].tone}>{CHANGE[c].text}</Status>)}</span> },
];

function Moved({ rp }: { rp: ReplanOf }) {
  const mv = rp.moved, table = useTable();
  const lines = useMemo(() => mv?.lines ?? [], [mv]);
  return (
    <Part sign="laser" hue={3} title="What this plan moves" note={<>
      This plan plans again what plan <PlanLink id={rp.plan} path={rp.path} /> has not cut. That plan keeps <b>{isoDay(rp.frozen_day)}</b> and the days before it; this plan starts on <b>{isoDay(rp.first_day)}</b>.
    </>}>
      {!mv ? <Notice tone="warning">The plan it plans again is gone, so what moved cannot be shown.</Notice> : (
        <div className="hd-stack">
          <Figures label="What moved">
            <Figure value={mv.totals.lines} label="Order lines changed" how={{ counts: "Order lines whose days or units differ from the accepted plan's days after its frozen day" }} />
            <Figure value={mv.totals.sooner} label="End sooner" how={{ counts: "Order lines whose last day is earlier than in the accepted plan, whatever their units" }} />
            <Figure value={mv.totals.later} label="End later" tone={mv.totals.later ? "warning" : undefined} how={{ counts: "Order lines whose last day is later than in the accepted plan, whatever their units" }} />
            <Figure value={mv.totals.more_units} label="Units not cut" how={{ counts: "Units of the days before the frozen day that were not cut: planned again" }} />
            <Figure value={mv.totals.fewer_units} label="Units cut ahead" how={{ counts: "Units cut ahead of their day in the accepted plan: left out of this one" }} />
          </Figures>
          {mv.totals.lines === 0 && <Notice tone="info">Every line is on the same days with the same units as in the accepted plan.</Notice>}
          <Section level={3} title="Units a day, against the accepted plan">
            <Table label="Units a day against the accepted plan" noun={{ one: "day", other: "days" }} rows={mv.days} columns={DAYS} keep={["before", "after"]} rowKey={(r) => r.date || "past"} phone="cards" zoom={false} onExport={exportAs("replan_days", DAYS)} />
          </Section>
          {lines.length > 0 && <Section level={3} title="Order lines that changed">
            <Table name="replan-lines" {...table} label="Order lines the re-plan changed" noun={{ one: "line", other: "lines" }} rows={lines} columns={LINES} rowKey={(r) => `${r.model}|${r.so}|${r.mo}|${r.assy}`} phone="cards" pageSize={25} onExport={exportAs("replan_lines", LINES)} />
          </Section>}
        </div>
      )}
    </Part>
  );
}
