"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, Loader2, Shapes } from "lucide-react";
import { api, type NestValues } from "@/lib/api";
import { useBuildRun, type RunWords } from "@/lib/buildRun";
import { useApi } from "@/lib/useApi";
import { planHref } from "@/lib/plan";
import { Badge, RunBadge } from "@/components/Badge";
import { Ltr } from "@/components/primitives";
import { useToast } from "@/components/Toast";

// The Beda 03-12 two-step flow: "Generate nesting" for a plan built without it, and the build it starts.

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

const NEST_RUN: RunWords = {
  name: "Nesting", ended: "This nesting has ended; its result is on New plan.", made: "Nesting made a new plan",
  madeBadly: "The nested plan was made", stopped: "Nesting stopped", open: "Open the nested plan",
};

/** The build this page started, in one line (lib/buildRun). */
export function BuildRun({ runId, words = NEST_RUN }: { runId: string; words?: RunWords }) {
  const { going, row, text } = useBuildRun(runId, words);
  return (
    <span role="status" className="inline-flex flex-wrap items-center gap-2 min-w-0">
      {going || !row ? <Badge tone="info" icon={going ? <Loader2 size={12} className="animate-spin" /> : undefined}>{words.name} <Ltr>{runId}</Ltr></Badge> : <RunBadge status={row.status} />}
      {text && <span className="text-xs text-muted tabnum min-w-0 break-words">{text}</span>}
      {!going && row?.excel && <Link href={planHref(row.excel)} className="btn btn-secondary btn-sm">{words.open}<ArrowRight size={13} aria-hidden /></Link>}
    </span>
  );
}
