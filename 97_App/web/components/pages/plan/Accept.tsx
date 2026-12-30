"use client";

import { useState } from "react";
import { BadgeCheck } from "lucide-react";
import { Button, Dialog, Notice, Status } from "hadi-ui";
import { api, type Actuals, type PlanReplan } from "@/lib/api";
import { isoDay } from "@/lib/format";
import { changed, useApi, type Loaded } from "@/lib/useApi";
import { useToast } from "@/components/Toast";
import { Code } from "../bits";
import { BadDays } from "./FitDays";

/** Shown on a plan that passed release, nested or not (#429, ADR 0046: the plan first, its nesting after, day by day). Accepting
 *  records the plan's open units as backlog for the next plan (server: 400 + message when it can't be accepted, 409 when it is
 *  already). Once accepted: the state, and whether its actual cuts are in. */
export function Accept({ path, act, releaseOk, rp, onAccepted }: {
  path: string; act: Loaded<Actuals>; releaseOk: boolean;
  /** ADR 0072: the plan's re-plan side as the plan page read it: a re-plan's Accept says what it takes over. */
  rp: Loaded<PlanReplan>;
  onAccepted: () => void;
}) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const fit = useApi(open ? `fit:${path}` : null, () => api.planFit(path));     // ADR 0067: a Fit-the-nesting plan's days that would nest badly, read when asked
  const replan = rp.data?.of ?? null;
  if (act.data?.accepted) return <span role="status"><Status tone={act.data.entered ? "success" : "warning"}>{act.data.entered ? "Accepted, actual cuts in" : "Accepted, actual cuts due"}</Status></span>;
  if (!releaseOk) return null;
  const go = async () => {
    setBusy(true);
    try {
      const r = await api.acceptPlan(path); changed("backlog");
      setOpen(false); changed(`act:${path}`); rp.reload();      // accepted: the plan can be planned again (Re-plan shows)
      toast(`Plan accepted: ${r.recorded} rows recorded, ${r.carried} carried from backlog${r.conflicts ? `, ${r.conflicts} conflicts to decide` : ""}. After the week, enter the actual cuts.`);
      onAccepted();
    } catch (e) { toast((e as Error).message, true); setOpen(false); }
    setBusy(false);
  };
  return (
    <>
      <Button variant="main" icon={<BadgeCheck />} title="What it does not cut becomes backlog for the next plan" onClick={() => setOpen(true)}>Accept plan</Button>
      <Dialog open={open} onClose={() => { if (!busy) setOpen(false); }} title="Accept this plan?" actions={<>
        <Button onClick={() => setOpen(false)} disabled={busy}>Cancel</Button>
        <Button variant="main" icon={<BadgeCheck />} busy={busy} disabled={fit.loading || rp.loading} onClick={go}>Accept</Button>
      </>}>
        <div className="pg-words">
          <BadDays warnings={fit.data?.warnings ?? []} after="The plan can still be accepted." />
          {fit.error && <Notice tone="warning">The check of the days for nesting could not be read (<Code>{fit.error}</Code>). The plan can still be accepted.</Notice>}
          {replan ? (
            <Notice tone="info">
              This is a re-plan. Plan <Code>{replan.plan}</Code> keeps <b>{isoDay(replan.frozen_day)}</b> and the days before it as they are; this plan takes
              the rest of its units and is the one being cut from <b>{isoDay(replan.first_day)}</b>.
            </Notice>
          ) : <p>This plan becomes the one being cut. Its units are recorded as open.</p>}
          <p>Nesting comes after, day by day (Generate nesting). It changes no day and no quantity; the pieces it cuts ahead are recorded on this plan.</p>
          <p>After the week, enter the <b>actual cuts</b> (tab Actual cuts): what was not cut becomes <b>backlog</b>, and the next plan cuts it first. The next plan waits for these figures.</p>
          <p className="hd-muted">Recorded in the change history. A plan is accepted once.</p>
        </div>
      </Dialog>
    </>
  );
}
