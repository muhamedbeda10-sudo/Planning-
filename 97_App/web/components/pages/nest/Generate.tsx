"use client";

import { useState, type ReactNode } from "react";
import { Shapes } from "lucide-react";
import { Button, useConfirm } from "hadi-ui";
import { api, cutAlready, type NestValues } from "@/lib/api";
import type { RunWords } from "@/lib/buildRun";
import { useToast } from "@/components/Toast";
import { RunJob } from "../RunJob";

const NEST_RUN: RunWords = {
  name: "Nesting", ended: "This nesting has ended; its row stands under Earlier builds on New plan.", made: "Nesting made a new plan",
  madeBadly: "The nested plan was made", stopped: "Nesting stopped", open: "Open the nested plan",
};

/** The Beda 03-12 two-step flow: a plan without nesting, and the way to it. The server refuses (400 + message) a plan not built
 *  by the app, built before today, or already nested: that message is shown as it is. D082: all the plan's days or only the
 *  chosen ones; D184: each nested day is that day of the week plan (its pull-ahead too), so the nesting walks the week up to
 *  the last day chosen (lighter only for the first days). */
export function Generate({ path, children, days, values = null, bad, run, onRun }: {
  path: string; /** What it does, and what can be set before it. */ children: ReactNode; days: { day: string; date: string }[];
  /** The nesting settings typed beside it; none = the ones that are kept. */ values?: NestValues | null; /** They cannot be sent. */ bad?: boolean;
  /** The run this started, kept by the page: it is forgotten with the view otherwise. */
  run: string | null; onRun: (runId: string | null) => void;
}) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [confirm, question] = useConfirm();
  const [picked, setPicked] = useState<string[]>([]);          // [] = every day of the plan
  if (run) return <RunJob runId={run} words={NEST_RUN} onAgain={() => onRun(null)} />;
  const some = picked.length > 0 && picked.length < days.length;
  const go = async () => {
    setBusy(true);
    try {
      const start = (cutOk = false) => api.nestPlan(path, values, some ? picked : null, cutOk);
      const r = await start().catch(async (e: unknown) => {      // sheets of these days are cut: said, and asked
        if (!cutAlready(e)) throw e;
        return await confirm({ title: "Nest days that are being cut?", body: (e as Error).message, confirm: "Nest again anyway", cancel: "Leave them", danger: true }) ? start(true) : null;
      });
      if (!r) { setBusy(false); return; }
      onRun(r.run_id);
      toast(`Nesting started (${r.run_id})${some ? ` for ${picked.length} day${picked.length > 1 ? "s" : ""}` : ""}. Its progress shows here.`);
    } catch (e) { toast((e as Error).message, true); }
    setBusy(false);
  };
  const toggle = (d: string) => setPicked((x) => (x.includes(d) ? x.filter((y) => y !== d) : [...x, d].sort()));
  return (
    <div className="pg-words">
      {children}
      {days.length > 1 && (
        <div className="pg-days" role="group" aria-label="Days to nest" dir="ltr">
          <button type="button" aria-pressed={picked.length === 0} onClick={() => setPicked([])} title="Nest every day of the plan"><b>All days</b></button>
          {days.map((d) => <button key={d.date} type="button" aria-pressed={picked.includes(d.date)} onClick={() => toggle(d.date)} title={`Nest ${d.day} (${d.date}); pick several for a range`}><b>{d.day}</b></button>)}
        </div>
      )}
      <div><Button variant="main" icon={<Shapes />} busy={busy} disabled={bad} onClick={go} title="Build this plan again from the same inputs and the same backlog, with nesting (sheet drawings)">
        Generate nesting{some ? ` (${picked.length} day${picked.length > 1 ? "s" : ""})` : ""}
      </Button></div>
      {question}
    </div>
  );
}
