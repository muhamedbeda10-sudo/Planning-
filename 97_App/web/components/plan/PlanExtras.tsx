"use client";

import { useState } from "react";
import { BadgeCheck, Check, GitCompareArrows, Hourglass, Info, Loader2, Shapes } from "lucide-react";
import { api, type BacklogConflict, type BalanceTrimmed, type NestMethod, type NestValues } from "@/lib/api";
import { NEST_METHODS } from "@/components/planner/Methods";
import { useApi } from "@/lib/useApi";
import { Badge } from "@/components/Badge";
import { Ltr } from "@/components/primitives";
import { useToast } from "@/components/Toast";
import { Modal } from "@/components/Modal";

// Two pieces of the Beda 03-12 two-step flow on the plan page: "Generate nesting" for a plan built without it, and
// the backlog conflicts the engine found (the workbook and the backlog give different units) for Beda to choose.

/** Shown only while the plan has no nesting. The server refuses (400 + message) a plan not built by the app,
 *  built before today, or already nested: that message is shown as it is. D082: nest all the plan's days or only the
 *  chosen ones; D118: each nested day is that day of the week plan (its pull-ahead too), so the nesting walks the week up to
 *  the last day chosen (lighter only for the first days). D080: the nesting method (picked here when
 *  the page does not give one). */
export function GenerateNesting({ path, nestVals, nestMethod, label = "Generate nesting", className = "btn btn-secondary", run, onRun }: {
  path: string; nestVals?: NestValues | null; nestMethod?: NestMethod; label?: string; className?: string;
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
  const [own, setOwn] = useState<NestMethod>(pv.data?.method ?? "repeat_fill");
  if (!nest.data || nest.data.available) return null;
  if (started) return <span className="pill pill-info" role="status"><Loader2 size={12} className="animate-spin" aria-hidden />Nesting {started}</span>;
  const days = pv.data?.days ?? [];
  const method = nestMethod ?? own;
  const toggle = (d: string) => setPicked((x) => (x.includes(d) ? x.filter((y) => y !== d) : [...x, d].sort()));
  const go = async () => {
    setBusy(true);
    try {
      const sub = picked.length && picked.length < days.length ? picked : null;
      const r = await api.nestPlan(path, nestVals ?? null, method, sub);
      (onRun ?? setOwnRun)(r.run_id);
      toast(`Nesting started (${r.run_id})${sub ? ` for ${sub.length} day${sub.length > 1 ? "s" : ""}` : ""}. Follow it in the build log on New plan.`);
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
      {!nestMethod && (
        <select className="ctl" aria-label="Nesting method" value={own} onChange={(e) => setOwn(e.target.value as NestMethod)}>
          {NEST_METHODS.map((m) => <option key={m.id} value={m.id} title={m.hint}>{m.title}</option>)}
        </select>
      )}
      <button type="button" className={className} onClick={go} disabled={busy} title="Build this plan again from the same inputs and the same backlog, with nesting (sheet drawings)">
        {busy ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <Shapes size={15} aria-hidden />}{label}{picked.length && picked.length < days.length ? ` (${picked.length} day${picked.length > 1 ? "s" : ""})` : ""}
      </button>
    </span>
  );
}

/** Shown on a plan that has nesting and passed release. Accepting records the plan's open units as backlog for the
 *  next plan (server: 400 + message when it can't be accepted, 409 when already accepted). */
export function AcceptPlan({ path, releaseOk, cutsHere = true, onAccepted }: {
  path: string; releaseOk: boolean;
  /** The actual cuts are typed in this app (its Actual cuts tab); false when Production Control records them (D086). */
  cutsHere?: boolean;
  onAccepted?: () => void;
}) {
  const nest = useApi(`nest:${path}`, () => api.nesting(path));
  const act = useApi(`act:${path}`, () => api.planActuals(path));
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  if (act.data?.accepted) {
    const pill = act.data.entered ? { tone: "pill-ok", Icon: BadgeCheck, short: "cuts in", cuts: "actual cuts entered" }
      : { tone: "pill-warn", Icon: Hourglass, short: "cuts due", cuts: cutsHere ? "actual cuts to enter" : "actual cuts not recorded yet" };
    return <span className={`pill ${pill.tone}`} role="status" title={`Accepted · ${pill.cuts}`}><pill.Icon size={12} aria-hidden />Accepted · {pill.short}</span>;
  }
  if (!releaseOk || !nest.data?.available) return null;
  const go = async () => {
    setBusy(true);
    try {
      const r = await api.acceptPlan(path);
      setOpen(false); act.reload();
      toast(`Plan accepted: ${r.recorded} rows recorded, ${r.carried} carried from backlog${r.conflicts ? `, ${r.conflicts} conflicts to decide` : ""}.${cutsHere ? " After the week, enter the actual cuts." : ""}`);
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
        <Modal title="Accept this plan?" icon={BadgeCheck} width="max-w-md" onClose={() => !busy && setOpen(false)}
          footer={<>
            <button type="button" className="btn btn-secondary" onClick={() => setOpen(false)} disabled={busy}>Cancel</button>
            <button type="button" className="btn btn-primary" onClick={go} disabled={busy}>
              {busy ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <BadgeCheck size={15} aria-hidden />}Accept
            </button>
          </>}>
          <div className="space-y-2 text-sm">
            <p>This plan becomes the one being cut. Its units are recorded as open.</p>
            {cutsHere
              ? <p>After the week, enter the <b>actual cuts</b> (tab Actual cuts): what was not cut becomes <b>backlog</b>, and the next plan cuts it first. The next plan waits for these figures.</p>
              : <p>The <b>actual cuts</b> are recorded on the machines in Production Control and arrive here by themselves: what was not cut becomes <b>backlog</b>, and the next plan cuts it first.</p>}
            <p className="text-muted">Recorded in the change history. A plan is accepted once.</p>
          </div>
        </Modal>
      )}
    </>
  );
}

/** D120: balances of the next week's file larger than the app's open units (cut after the file was issued): the build
 *  planned the smaller. Information only, nothing to choose. */
export function BalanceTrimmedTable({ path }: { path: string }) {
  const t = useApi(`blt:${path}`, () => api.balanceTrimmed(path));
  if (t.error || !t.data || t.data.length === 0) return null;
  return (
    <section className="section-card" aria-labelledby="blt-h">
      <header className="sc-head">
        <h2 id="blt-h" className="sc-title"><Info size={13} className="inline -mt-0.5 me-1" aria-hidden />Balances cut down · {t.data.length}</h2>
        <p className="sc-desc">The weekly workbook&apos;s balance was larger than the units still open (cut after the workbook was issued). The build planned the smaller.</p>
      </header>
      <div className="sc-body">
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
      </div>
    </section>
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
    <section className="section-card border-2! border-[color-mix(in_srgb,var(--warn-fg)_45%,transparent)]!" aria-labelledby="blc-h">
      <header className="sc-head">
        <h2 id="blc-h" className="sc-title text-warn-fg!"><GitCompareArrows size={13} className="inline -mt-0.5 me-1" aria-hidden />Backlog conflicts · {open} to decide</h2>
        <p className="sc-desc">The weekly workbook and the backlog give different units. The build used the workbook value; choose which one is right.</p>
      </header>
      <div className="sc-body">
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
      </div>
    </section>
  );
}
