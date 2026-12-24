"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, BadgeCheck, Check, GitCompareArrows, Hourglass, Info, Loader2, Shapes } from "lucide-react";
import { api, type BacklogConflict, type BalanceTrimmed, type CutAlreadyRow, type NestValues, type PlanReplan } from "@/lib/api";
import { useApi, usePoll, type Loaded } from "@/lib/useApi";
import { durationText } from "@kit/lib/domain/format";
import { isoDay } from "@/lib/format";
import { planHref } from "@/lib/plan";
import { Badge, RunBadge } from "@/components/Badge";
import { TableFrame } from "@/components/DataTable";
import { Alert, Button, Ltr, SectionCard } from "@/components/primitives";
import { NestWarnings, useFitWarnings } from "@/components/plan/FitDaysCard";
import { useToast } from "@/components/Toast";
import { Modal, ModalActions } from "@/components/Modal";

// Two pieces of the Beda 03-12 two-step flow on the plan page: "Generate nesting" for a plan built without it, and
// the backlog conflicts the engine found (the workbook and the backlog give different units) for Beda to choose.

/** Shown only while the plan has no nesting. The server refuses (400 + message) a plan not built by the app,
 *  built before today, or already nested: that message is shown as it is. D082: nest all the plan's days or only the
 *  chosen ones; D184: each nested day is that day of the week plan (its pull-ahead too), so the nesting walks the week up to
 *  the last day chosen (lighter only for the first days). The nesting is Repeat + fill, the one way (ADR 0073). */
export function GenerateNesting({ path, nestVals, label = "Generate nesting", className = "btn btn-secondary", run, onRun }: {
  path: string; nestVals?: NestValues | null; label?: string; className?: string;
  /** The run this started, kept by the page when this is drawn in one of its tabs (it is forgotten with the tab otherwise). */
  run?: string | null; onRun?: (runId: string) => void;
}) {
  const nest = useApi(`nest:${path}`, () => api.nesting(path));
  const pv = useApi(`nprev:${path}`, () => api.planNestPreview(path));
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [ownRun, setOwnRun] = useState<string | null>(null);
  const started = run ?? ownRun;
  const [picked, setPicked] = useState<string[]>([]);          // [] = every day of the plan
  if (!nest.data || nest.data.available) return null;
  if (started) return <BuildRun runId={started} />;
  const days = pv.data?.days ?? [];
  const toggle = (d: string) => setPicked((x) => (x.includes(d) ? x.filter((y) => y !== d) : [...x, d].sort()));
  const go = async () => {
    setBusy(true);
    try {
      const sub = picked.length && picked.length < days.length ? picked : null;
      const r = await api.nestPlan(path, nestVals ?? null, sub);
      (onRun ?? setOwnRun)(r.run_id);
      toast(`Nesting started (${r.run_id})${sub ? ` for ${sub.length} day${sub.length > 1 ? "s" : ""}` : ""}. Its progress shows here.`);
    } catch (e) { toast((e as Error).message, true); }
    setBusy(false);
  };
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      {days.length > 1 && (
        <span className="inline-flex flex-wrap items-center gap-1" role="group" aria-label="Days to nest">
          <button type="button" className={`btn btn-sm ${picked.length === 0 ? "btn-primary" : "btn-ghost"}`} aria-pressed={picked.length === 0} onClick={() => setPicked([])}
            title="Nest every day of the plan">All days</button>
          {days.map((d) => (
            <button key={d.date} type="button" className={`btn btn-sm tabnum ${picked.includes(d.date) ? "btn-primary" : "btn-ghost"}`} aria-pressed={picked.includes(d.date)}
              onClick={() => toggle(d.date)} title={`Nest ${d.day} (${d.date}); pick several for a range`}>{d.day}</button>
          ))}
        </span>
      )}
      <button type="button" className={className} onClick={go} disabled={busy} title="Build this plan again from the same inputs and the same backlog, with nesting (sheet drawings)">
        {busy ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <Shapes size={15} aria-hidden />}{label}{picked.length && picked.length < days.length ? ` (${picked.length} day${picked.length > 1 ? "s" : ""})` : ""}
      </button>
    </span>
  );
}

/** The words of a build a plan page started: a nesting (#377) or a re-plan (ADR 0072). */
export interface RunWords { name: string; ended: string; made: string; madeBadly: string; stopped: string; open: string }
const NEST_RUN: RunWords = {
  name: "Nesting", ended: "This nesting has ended; its result is on New plan.", made: "Nesting made a new plan",
  madeBadly: "The nested plan was made", stopped: "Nesting stopped", open: "Open the nested plan",
};

/** #377 the build this page started: how long it has run and where it is (the build log's last step or nesting line), then
 *  the new plan (a new plan folder) or why it stopped. Polls the run status while it runs. */
export function BuildRun({ runId, words = NEST_RUN }: { runId: string; words?: RunWords }) {
  const st = useApi(`nest-run:${runId}`, api.runStatus);
  const s = st.data;
  const row = s?.runs.find((r) => r.run_id === runId);
  const live = !!s?.running && s.run_id === runId;
  const going = !s || live || row?.status === "running";
  usePoll(st.reload, 3000, going);
  const secs = Number(row?.seconds);
  const took = secs > 0 ? ` in ${durationText(secs * 1000)}` : "";
  const why = row?.error ? `: ${row.error}` : "";
  const text = going ? (live ? [s?.elapsed_s != null && durationText(s.elapsed_s * 1000), s?.progress].filter(Boolean).join(" · ") : st.error ? `Can't read the build status: ${st.error}` : "")
    : !row ? words.ended
    : row.status === "done" ? `${words.made}${took}.`
    : row.excel ? `${words.madeBadly}${took}, but not cleanly${why}.`
    : `${words.stopped}${took}${why}. The build log is on New plan.`;
  return (
    <span role="status" className="inline-flex flex-wrap items-center gap-2 min-w-0">
      {going || !row ? <Badge tone="info" icon={going ? <Loader2 size={12} className="animate-spin" /> : undefined}>{words.name} <Ltr>{runId}</Ltr></Badge> : <RunBadge status={row.status} />}
      {text && <span className="text-xs text-muted tabnum min-w-0 break-words">{text}</span>}
      {!going && row?.excel && <Link href={planHref(row.excel)} className="btn btn-secondary btn-sm">{words.open}<ArrowRight size={13} aria-hidden /></Link>}
    </span>
  );
}

/** Shown on a plan that passed release, nested or not (#429, ADR 0046: the plan first, its nesting after, day by day).
 *  Accepting records the plan's open units as backlog for the next plan (server: 400 + message when it can't be
 *  accepted, 409 when already accepted). */
export function AcceptPlan({ path, releaseOk, rp, onAccepted }: {
  path: string; releaseOk: boolean;
  /** ADR 0072: the plan's re-plan side as the plan page read it: a re-plan's Accept says what it takes over. */
  rp: Loaded<PlanReplan>;
  onAccepted?: () => void;
}) {
  const act = useApi(`act:${path}`, () => api.planActuals(path));
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const fit = useFitWarnings(path, open);        // ADR 0067: a Fit-the-nesting plan's days that would nest badly, read when asked
  const replan = rp.data?.of ?? null;
  if (act.data?.accepted) {
    const state = act.data.entered ? { tone: "success" as const, Icon: BadgeCheck, short: "cuts in", cuts: "actual cuts entered" }
      : { tone: "warning" as const, Icon: Hourglass, short: "cuts due", cuts: "actual cuts to enter" };
    return <span role="status"><Badge tone={state.tone} icon={<state.Icon size={12} />} title={`Accepted · ${state.cuts}`}>Accepted · {state.short}</Badge></span>;
  }
  if (!releaseOk) return null;
  const go = async () => {
    setBusy(true);
    try {
      const r = await api.acceptPlan(path);
      setOpen(false); act.reload(); rp.reload();      // accepted: the plan can be planned again (Re-plan shows)
      toast(`Plan accepted: ${r.recorded} rows recorded, ${r.carried} carried from backlog${r.conflicts ? `, ${r.conflicts} conflicts to decide` : ""}. After the week, enter the actual cuts.`);
      onAccepted?.();
    } catch (e) { toast((e as Error).message, true); setOpen(false); }
    setBusy(false);
  };
  return (
    <>
      <button type="button" className="btn btn-secondary" onClick={() => setOpen(true)} title="Accept this plan: what it does not cut becomes backlog for the next plan">
        <BadgeCheck size={15} className="text-ok-fg" aria-hidden />Accept plan
      </button>
      {open && (
        <Modal title="Accept this plan?" icon={BadgeCheck} width="max-w-md" busy={busy} onClose={() => setOpen(false)}>
          <div className="space-y-2 text-sm">
            <NestWarnings warnings={fit.warnings} after="The plan can still be accepted." />
            {fit.error && <Alert tone="warn">The check of the days for nesting could not be read (<Ltr>{fit.error}</Ltr>). The plan can still be accepted.</Alert>}
            {replan ? (
              <Alert tone="info">
                This is a re-plan. Plan <Ltr>{replan.plan}</Ltr> keeps <b className="tabnum">{isoDay(replan.frozen_day)}</b> and the days before it as they are; this plan takes
                the rest of its units and is the one being cut from <b className="tabnum">{isoDay(replan.first_day)}</b>.
              </Alert>
            ) : <p>This plan becomes the one being cut. Its units are recorded as open.</p>}
            <p>Nesting comes after, day by day (Generate nesting). It changes no day and no quantity; the pieces it cuts ahead are recorded on this plan.</p>
            <p>After the week, enter the <b>actual cuts</b> (tab Actual cuts): what was not cut becomes <b>backlog</b>, and the next plan cuts it first. The next plan waits for these figures.</p>
            <p className="text-muted">Recorded in the change history. A plan is accepted once.</p>
          </div>
          <ModalActions>
            <Button onClick={() => setOpen(false)} disabled={busy}>Cancel</Button>
            <Button variant="primary" icon={<BadgeCheck size={15} aria-hidden />} busy={busy} disabled={fit.loading || rp.loading} onClick={go}>Accept</Button>
          </ModalActions>
        </Modal>
      )}
    </>
  );
}

/** D186: balances of the next week's file larger than the app's open units (cut after the file was issued): the build
 *  planned the smaller. Information only, nothing to choose. */
export function BalanceTrimmedTable({ path }: { path: string }) {
  const t = useApi(`blt:${path}`, () => api.balanceTrimmed(path));
  if (t.error || !t.data || t.data.length === 0) return null;
  return (
    <SectionCard icon={Info} title={`Balances cut down · ${t.data.length}`} description="The weekly workbook's balance was larger than the units still open (cut after the workbook was issued). The build planned the smaller.">
        <div className="dt" dir="ltr" data-dense style={{ maxHeight: "300px" }}>
          <table aria-label="Balances cut down">
            <thead>
              <tr>
                <th className="start">Bom</th><th>SO</th><th>MO</th><th>Assy</th><th>From plan</th>
                <th>Workbook balance</th><th>Planned (still open)</th><th>Not planned</th>
              </tr>
            </thead>
            <tbody>
              {t.data.map((r: BalanceTrimmed, i) => (
                <tr key={i}>
                  <td className="start code font-semibold">{r.model}</td>
                  <td className="code">{r.so}</td>
                  <td className="code">{r.mo}</td>
                  <td className="font-bold">{r.assy}</td>
                  <td className="code"><Ltr>{r.plan_id || "—"}</Ltr></td>
                  <td className="tabnum">{r.file_balance}</td>
                  <td className="tabnum font-bold">{r.used}</td>
                  <td className="tabnum">{Number(r.file_balance) - Number(r.used)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
    </SectionCard>
  );
}

/** ADR 0071 (#463): the pieces this plan does not cut because they are cut already: recorded on the cutting papers
 *  beyond the order's complete units, or cut ahead by an older plan's nesting. Information only. */
export function CutAlreadyTable({ rows }: { rows?: CutAlreadyRow[] }) {
  if (!rows || rows.length === 0) return null;
  const pcs = rows.reduce((a, r) => a + Number(r.qty), 0);
  return (
    <SectionCard icon={Info} title={`Cut already · ${pcs} pcs`} description="Pieces of these orders cut before this plan: recorded on the cutting papers beyond the complete units, or cut ahead by an older plan's nesting. The plan leaves them out, so a row's quantity is what is left to cut.">
        <TableFrame dense maxHeight="300px" label="Pieces cut already">
          <table>
            <thead>
              <tr>
                <th className="start">Day</th><th>Bom</th><th>MO</th><th>Assy</th><th className="start">Part</th>
                <th>Cut on</th><th>Pieces</th><th>From plan</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i}>
                  <td className="start whitespace-nowrap"><Ltr>{r.day}</Ltr></td>
                  <td className="code font-semibold">{r.model}</td>
                  <td className="code whitespace-nowrap">{r.mo}</td>
                  <td className="font-bold">{r.assy}</td>
                  <td className="start">{r.part_id}</td>
                  <td>{r.kind === "profile" ? "Hegstar / saw" : "Laser"}</td>
                  <td className="tabnum font-bold">{r.qty}</td>
                  <td className="code"><Ltr>{r.source_plan || "—"}</Ltr></td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableFrame>
    </SectionCard>
  );
}

/** The engine's conflict rows, both values side by side, with Beda's choice per row (nothing is settled silently). */
export function BacklogConflicts({ path }: { path: string }) {
  const c = useApi(`blc:${path}`, () => api.backlogConflicts(path));
  const toast = useToast();
  const [chosen, setChosen] = useState<Record<string, "workbook" | "backlog">>({});
  const [busy, setBusy] = useState<string | null>(null);
  if (c.error || !c.data || c.data.length === 0) return null;
  const rows = c.data;
  const open = rows.filter((_, i) => !chosen[`${i}`]).length;

  const choose = async (r: BacklogConflict, i: number, keep: "workbook" | "backlog") => {
    const id = `${i}`;
    setBusy(id);
    try {
      await api.resolveBacklog({ plan_id: r.plan_id, model: r.model, so: r.so, mo: r.mo, assy: r.assy, keep });
      setChosen((x) => ({ ...x, [id]: keep }));
      toast(keep === "workbook" ? "Recorded: the workbook value is right" : "Recorded: the backlog units stay open");
    } catch (e) { toast((e as Error).message, true); }
    setBusy(null);
  };

  return (
    <SectionCard icon={GitCompareArrows} title={`Backlog conflicts · ${open} to decide`} description="The weekly workbook and the backlog give different units. The build used the workbook value; choose which one is right." className="border-2! border-[color-mix(in_srgb,var(--warn-fg)_45%,transparent)]!">
        <div className="dt" dir="ltr" data-dense style={{ maxHeight: "360px" }}>
          <table aria-label="Backlog conflicts">
            <thead>
              <tr>
                <th className="start">Bom</th><th>SO</th><th>MO</th><th>Assy</th><th>From plan</th>
                <th>Workbook units</th><th>Backlog units</th><th className="start">Note</th>
                <th>Keep</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => {
                const done = chosen[`${i}`];
                return (
                  <tr key={i}>
                    <td className="start code font-semibold">{r.model}</td>
                    <td className="code">{r.so}</td>
                    <td className="code">{r.mo}</td>
                    <td className="font-bold">{r.assy}</td>
                    <td className="code"><Ltr>{r.plan_id || "—"}</Ltr></td>
                    <td className="tabnum font-bold">{r.workbook_units}</td>
                    <td className="tabnum font-bold">{r.backlog_units}</td>
                    <td className="start text-xs text-muted">{r.note}</td>
                    <td>
                      {done ? <Badge tone="success" icon={<Check size={12} />}>{done === "workbook" ? "Workbook" : "Backlog"}</Badge> : (
                        <span className="inline-flex gap-1">
                          <button type="button" className="btn btn-secondary btn-sm" disabled={busy !== null} onClick={() => choose(r, i, "workbook")}
                            title="The workbook value is right: close the backlog row">Workbook</button>
                          <button type="button" className="btn btn-secondary btn-sm" disabled={busy !== null} onClick={() => choose(r, i, "backlog")}
                            title="Keep the backlog units open: the next plan takes them again">Backlog</button>
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
    </SectionCard>
  );
}
