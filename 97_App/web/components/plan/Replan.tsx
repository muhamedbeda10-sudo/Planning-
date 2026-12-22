"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { CalendarSync, Check, TriangleAlert } from "lucide-react";
import { api, type PlanReplan, type ReplanDay, type ReplanLine, type ReplanOf } from "@/lib/api";
import type { Loaded } from "@/lib/useApi";
import { isoDay } from "@/lib/format";
import { planHref, unitsText, unitsTotal } from "@/lib/plan";
import { Badge } from "@/components/Badge";
import { DataGrid, type Col } from "@/components/DataTable";
import { Modal, ModalActions } from "@/components/Modal";
import { Alert, Button, FieldLabel, Kpi, KpiStrip, Ltr, SectionCard } from "@/components/primitives";
import { BuildRun, type RunWords } from "@/components/plan/PlanExtras";
import { useToast } from "@/components/Toast";

// ADR 0072 (#518) a re-plan of an accepted plan of the method Fit the nesting: the plan keeps the day being cut and
// the days before it, a new plan is built for what it has not cut. Two pieces of the plan page: the action on the
// accepted plan, and on the re-plan what it moved against that plan's days (shown before Accept). Everything is read
// from the server (core/runner.py plan_replan) once by the plan page, which hands it to these and to Accept; nothing
// is computed here.

const RUN: RunWords = {
  name: "Re-plan", ended: "This re-plan has ended; its result is on New plan.", made: "The re-plan is built",
  madeBadly: "The re-plan was built", stopped: "The re-plan stopped", open: "Open the re-plan",
};

/** "Re-plan" on an accepted Fit-the-nesting plan (nothing on any other plan). A plan that cannot be planned again now
 *  says why in the dialog; once started, the build's progress and the new plan's link stand in the button's place. */
export function ReplanAction({ path, rp }: { path: string; rp: Loaded<PlanReplan> }) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [run, setRun] = useState<string | null>(null);
  const d = rp.data;
  if (!d || !d.offer || d.replaced_by) return null;      // a plan re-planned already: ReplanCard links its re-plan
  if (run) return <BuildRun runId={run} words={RUN} />;
  const go = async () => {
    setBusy(true);
    try {
      const r = await api.replanPlan(path);
      setRun(r.run_id); setOpen(false);
      toast(`Re-plan started (${r.run_id}). Its progress shows here.`);
    } catch (e) { toast((e as Error).message, true); rp.reload(); }
    setBusy(false);
  };
  return (
    <>
      <button type="button" className="btn btn-secondary" onClick={() => setOpen(true)} title="Plan again, from the recorded production, the days this plan has not started">
        <CalendarSync size={15} aria-hidden />Re-plan
      </button>
      {open && (
        <Modal title="Re-plan from recorded production?" icon={CalendarSync} width="max-w-md" busy={busy} onClose={() => setOpen(false)}>
          <div className="space-y-2 text-sm">
            {d.ok && d.frozen_day && d.first_day ? (
              <>
                <p>This plan keeps its days up to <b className="tabnum">{isoDay(d.frozen_day)}</b> as they are: the day being cut, or its next day when today is not one of its days.</p>
                <p>
                  A new plan is built from <b className="tabnum">{isoDay(d.first_day)}</b> for the units this plan has not cut and does not keep
                  {unitsTotal(d.units) > 0 && <> (<Ltr className="tabnum">{unitsText(d.units ?? undefined)}</Ltr> by the cuts last read)</>}, with the same method, settings and
                  weekly sheet. The actual cuts are read again first.
                </p>
                <p className="text-muted">Nothing changes until the new plan is accepted. It shows what moved before that.</p>
              </>
            ) : <Alert tone="warn">{d.reason ?? "This plan cannot be planned again now."}</Alert>}
          </div>
          <ModalActions>
            <Button onClick={() => setOpen(false)} disabled={busy}>{d.ok ? "Cancel" : "Close"}</Button>
            {d.ok && <Button variant="primary" icon={<CalendarSync size={15} aria-hidden />} busy={busy} onClick={go}>Re-plan</Button>}
          </ModalActions>
        </Modal>
      )}
    </>
  );
}

const CHANGE: Record<ReplanLine["change"], { text: string; tone: "success" | "warning" | "info" | "neutral" }> = {
  sooner: { text: "Ends sooner", tone: "success" },
  later: { text: "Ends later", tone: "warning" },
  more: { text: "Not cut: planned again", tone: "info" },
  fewer: { text: "Cut ahead: left out", tone: "info" },
  days: { text: "Other days", tone: "neutral" },
};
/** a line's badges: what changed, and the day it ends when its units changed too (the counts above take both) */
const changes = (r: ReplanLine) => [r.change, ...(r.ends !== "same" && r.ends !== r.change ? [r.ends] : [])];
const cutsText = (c: ReplanLine["before"]) => c.map((x) => `${x.day} ${x.units}`).join(" · ");

/** On a re-plan: the plan it plans again, the day that plan keeps, and what moved against its later days. On a plan a
 *  re-plan took over: the day it keeps and the link to that re-plan (a re-plan planned again shows both). Nothing on
 *  any other plan. */
export function ReplanCard({ rp: d }: { rp: PlanReplan | null }) {
  if (!d) return null;
  return (
    <>
      {d.replaced_by && d.kept_until && (
        <Alert tone="info">
          This plan was planned again. It keeps its days up to <b className="tabnum">{isoDay(d.kept_until)}</b>; the later days are plan{" "}
          <PlanLink id={d.replaced_by} path={d.replaced_by_path} />.
        </Alert>
      )}
      {d.of && <Moved rp={d.of} />}
    </>
  );
}

function PlanLink({ id, path }: { id: string; path?: string | null }) {
  return path ? <Link className="underline font-semibold" href={planHref(path)}><Ltr>{id}</Ltr></Link> : <Ltr>{id}</Ltr>;
}

function Moved({ rp }: { rp: ReplanOf }) {
  const mv = rp.moved;
  const dayCols = useMemo<Col<ReplanDay>[]>(() => [
    { key: "day", label: "Day", className: "tabnum whitespace-nowrap", pin: true },
    { key: "before", label: "Accepted plan", title: "Units of the accepted plan's day, after the day it keeps", value: (r) => unitsTotal(r.before) || null,
      render: (r) => (unitsTotal(r.before) ? <Ltr className="tabnum">{unitsText(r.before)}</Ltr> : <span className="cell-dim">—</span>) },
    { key: "after", label: "This plan", value: (r) => unitsTotal(r.after) || null,
      render: (r) => (unitsTotal(r.after) ? <Ltr className="tabnum">{unitsText(r.after)}</Ltr> : <span className="cell-dim">—</span>) },
    { key: "diff", label: "Units ±", num: true, value: (r) => unitsTotal(r.after) - unitsTotal(r.before) },
  ], []);
  const lineCols = useMemo<Col<ReplanLine>[]>(() => [
    { key: "model", label: "Model", className: "code whitespace-nowrap", pin: true },
    { key: "so", label: "SO", className: "code whitespace-nowrap" },
    { key: "mo", label: "MO", className: "code whitespace-nowrap" },
    { key: "assy", label: "Assy", className: "font-bold" },
    { key: "before", label: "Accepted plan", className: "tabnum", value: (r) => cutsText(r.before), render: (r) => (r.before.length ? <Ltr>{cutsText(r.before)}</Ltr> : <span className="cell-dim">—</span>) },
    { key: "after", label: "This plan", className: "tabnum", value: (r) => cutsText(r.after), render: (r) => (r.after.length ? <Ltr>{cutsText(r.after)}</Ltr> : <span className="cell-dim">—</span>) },
    { key: "units", label: "Units ±", num: true, value: (r) => r.units_after - r.units_before },
    { key: "change", label: "Change", value: (r) => changes(r).map((c) => CHANGE[c].text).join(" · "),
      render: (r) => (
        <span className="inline-flex flex-wrap gap-1 sm:justify-center">
          {changes(r).map((c) => (
            <Badge key={c} tone={CHANGE[c].tone} icon={c === "later" ? <TriangleAlert size={12} /> : c === "sooner" ? <Check size={12} /> : undefined}>{CHANGE[c].text}</Badge>
          ))}
        </span>
      ) },
  ], []);
  return (
    <SectionCard icon={CalendarSync} title="Re-plan from recorded production">
      <div className="space-y-3">
        {/* on the card, not in its description: the kit keeps a card's description for the tooltip */}
        <Alert tone="info">
          This plan plans again what plan <PlanLink id={rp.plan} path={rp.path} /> has not cut. That plan keeps <b className="tabnum">{isoDay(rp.frozen_day)}</b> and
          the days before it; this plan starts on <b className="tabnum">{isoDay(rp.first_day)}</b>.
        </Alert>
        {!mv ? <Alert tone="warn">The plan it plans again is gone, so what moved cannot be shown.</Alert> : (<>
          <KpiStrip label="What moved" tight>
            <Kpi label="Changed" value={mv.totals.lines} hint="Order lines whose days or units differ from the accepted plan's days after its frozen day" />
            <Kpi label="End sooner" value={mv.totals.sooner} hint="Order lines whose last day is earlier than in the accepted plan, whatever their units" />
            <Kpi label="End later" value={mv.totals.later} tone={mv.totals.later ? "text-warn-fg" : ""} hint="Order lines whose last day is later than in the accepted plan, whatever their units" />
            <Kpi label="Not cut" value={mv.totals.more_units} hint="Units of the days before the frozen day that were not cut: planned again" />
            <Kpi label="Cut ahead" value={mv.totals.fewer_units} hint="Units cut ahead of their day in the accepted plan: left out of this one" />
          </KpiStrip>
          {mv.totals.lines === 0 && <Alert tone="info">Every line is on the same days with the same units as in the accepted plan.</Alert>}
          <div className="space-y-1">
            <FieldLabel>Units a day, against the accepted plan</FieldLabel>
            <DataGrid dense cards rows={mv.days} columns={dayCols} rowKey={(r) => r.date || "past"} exportName="replan_days" maxHeight="320px" filters={false} search={false}
              label="Units a day against the accepted plan" emptyTitle="No days" />
          </div>
          {mv.lines.length > 0 && (
            <div className="space-y-1">
              <FieldLabel>Order lines that changed</FieldLabel>
              <DataGrid dense cards rows={mv.lines} columns={lineCols} rowKey={(r) => `${r.model}|${r.so}|${r.mo}|${r.assy}`} exportName="replan_lines" maxHeight="420px"
                label="Order lines the re-plan changed" />
            </div>
          )}
        </>)}
      </div>
    </SectionCard>
  );
}
