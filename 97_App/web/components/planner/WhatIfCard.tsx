"use client";

import { useState } from "react";
import { Check, FlaskConical, Loader2, Play, Undo2, Wand2 } from "lucide-react";
import { api, type Scenario, type SimStartBody, type SimStatus } from "@/lib/api";
import { usePoll } from "@/lib/useApi";
import type { Assy } from "@/lib/api";
import { ErrorState } from "@/components/DataTable";
import { Alert, EmptyState, SectionCard } from "@/components/primitives";
import { useToast } from "@/components/Toast";
import { emptyScenario, ScenarioEditor, scenarioProblems, toScenario, type ScenarioDraft } from "@/components/planner/ScenarioEditor";
import { SimResults } from "@/components/planner/SimResults";

// What-if inside the one New-plan workflow (Beda 03-12: no duplicate screens). Same inputs as the plan above; the
// change is tried first (base vs scenario, scheduler only, the same backlog as a build), then — if Beda wants it — used
// in the plan: the preview is rebuilt with it and Generate nesting keeps it.

export function WhatIfCard({ base, blocked, models, start, dayUnits, applied, onApply }: {
  base: Omit<SimStartBody, "scenario"> | null; blocked: string | null; models: string[]; start: string; dayUnits: Record<Assy, number>;
  applied: Scenario | null; onApply: (s: Scenario | null) => void;
}) {
  const toast = useToast();
  const [draft, setDraft] = useState<ScenarioDraft>(emptyScenario);
  const [sim, setSim] = useState<SimStatus | null>(null);
  const [simErr, setSimErr] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [triedFor, setTriedFor] = useState("");
  const running = !!sim?.running;
  const load = () => {
    if (!sim?.sim_id) return;
    api.simStatus(sim.sim_id).then((s) => { setSim(s); setSimErr(null); }, (e: Error) => setSimErr(e.message));
  };
  usePoll(load, 3000, running);

  const probs = scenarioProblems(draft);
  const has = draft.urgent.length + draft.capacity.length + draft.shortage.length > 0;
  const draftKey = JSON.stringify(toScenario(draft));
  const problems = [blocked, !has && "Add at least one change", ...probs, running && "A what-if is running"].filter(Boolean) as string[];

  const run = async () => {
    if (!base || problems.length) return;
    setStarting(true);
    try {
      const r = await api.simStart({ ...base, scenario: toScenario(draft) });
      setSim({ sim_id: r.sim_id, running: true }); setTriedFor(draftKey);
    } catch (e) { toast((e as Error).message, true); }
    setStarting(false);
  };
  const tried = !!sim?.result && !running && triedFor === draftKey;
  const isApplied = applied !== null && JSON.stringify(applied) === draftKey;

  return (
    <SectionCard icon={FlaskConical} tone={3} title="5. What-if (optional)" description="Try an urgent order, a day with less cutting, or a material shortage on this plan before you build with it">
      <div className="space-y-4">
        {applied && (
          <Alert tone="info">
            The plan preview is built <b>with changes</b> ({applied.urgent?.length ?? 0} urgent · {applied.capacity?.length ?? 0} capacity · {applied.shortage?.length ?? 0} shortage).
            <button type="button" className="btn btn-ghost btn-sm ms-2" onClick={() => onApply(null)}><Undo2 size={13} aria-hidden />Build without them</button>
          </Alert>
        )}
        <ScenarioEditor value={draft} onChange={setDraft} models={models} start={start} dayUnits={dayUnits} />
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="btn btn-secondary" onClick={run} disabled={problems.length > 0 || starting || !base}>
            {starting || running ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <Play size={15} aria-hidden />}Try it
          </button>
          <button type="button" className="btn btn-primary" disabled={!tried || isApplied} onClick={() => { onApply(toScenario(draft)); toast("The preview is rebuilt with these changes"); }}
            title={tried ? "Rebuild the plan preview with these changes" : "Try the changes first"}>
            {isApplied ? <Check size={15} aria-hidden /> : <Wand2 size={15} aria-hidden />}{isApplied ? "Used in the plan" : "Use in the plan"}
          </button>
          <span className="text-sm text-muted min-w-0 flex-1">{problems.length ? <span className="text-warn-fg font-semibold">{problems.slice(0, 3).join(" · ")}</span> : "About a minute. Nothing is saved until you use it in the plan."}</span>
        </div>
        {simErr ? <ErrorState detail={simErr} onRetry={load} />
          : !sim ? null
          : sim.running ? <EmptyState compact icon={<Loader2 size={18} className="animate-spin" aria-hidden />} title="Trying the change…" hint="Base plan vs. the plan with the change" />
          : sim.result?.scenario ? <SimResults result={sim.result} simId={sim.sim_id ?? ""} />
          : sim.error ? <ErrorState title="The what-if failed" detail={<pre className="log max-h-60 text-start mt-2">{sim.error}</pre>} /> : null}
      </div>
    </SectionCard>
  );
}
