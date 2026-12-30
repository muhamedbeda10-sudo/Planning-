"use client";

import { useState } from "react";
import { FlaskConical, Undo2 } from "lucide-react";
import { Button, Checkbox, Failed, Job, Notice, Section, Status } from "hadi-ui";
import { api, type Assy, type Scenario, type SimStartBody, type SimStatus } from "@/lib/api";
import { usePoll } from "@/lib/useApi";
import { useToast } from "@/components/Toast";
import { Drawer } from "../bits";
import { emptyScenario, ScenarioEditor, scenarioProblems, scenarioSize, toScenario, type ScenarioDraft } from "./Scenario";
import { SimResults } from "./SimResults";

const counted = (s: Scenario) => ([["urgent order", s.urgent], ["day's capacity", s.capacity], ["shortage", s.shortage], ["laser down", s.laser_down]] as const)
  .filter(([, all]) => all?.length).map(([word, all]) => `${all!.length} × ${word}`).join(", ");

/** What-if inside the one New plan workflow (Beda 03-12: no duplicate screens). Same inputs as the plan; the change is tried first
 *  (base against scenario, scheduler only, the same backlog as a build), then, if Beda wants it, used in the plan: the
 *  next Build has it and Generate nesting keeps it. The draft and its result stay while its window is closed: it is called
 *  where the page is never taken away, and gives its part of More and its window. */
export function useWhatIf({ base, blocked, models, start, dayUnits, applied, onApply }: {
  base: Omit<SimStartBody, "scenario"> | null; blocked: string | null; models: string[]; start: string; dayUnits: Record<Assy, number>;
  applied: Scenario | null; onApply: (s: Scenario | null) => void;
}) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<ScenarioDraft>(emptyScenario);
  const [sim, setSim] = useState<SimStatus | null>(null);
  const [simErr, setSimErr] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [triedFor, setTriedFor] = useState({ change: "", inputs: "" });
  const [nest, setNest] = useState(false);       // ADR 0056: nest the result too (Repeat + fill, slower)
  const running = !!sim?.running;
  const load = () => {
    if (!sim?.sim_id) return;
    api.simStatus(sim.sim_id).then((s) => { setSim(s); setSimErr(null); }, (e: Error) => setSimErr(e.message));
  };
  usePoll(load, 3000, running);

  const size = scenarioSize(draft), change = JSON.stringify(toScenario(draft)), inputs = JSON.stringify(base);
  const problems = [blocked, !size && "Add at least one change", ...scenarioProblems(draft), running && "A what-if is running"].filter(Boolean) as string[];
  const run = async () => {
    if (!base || problems.length) return;
    setStarting(true);
    try {
      const r = await api.simStart({ ...base, scenario: toScenario(draft), nest });
      setSim({ sim_id: r.sim_id, running: true }); setSimErr(null); setTriedFor({ change, inputs });
    } catch (e) { toast((e as Error).message, true); }
    setStarting(false);
  };
  const result = !running && sim?.result?.scenario ? sim.result : null;
  const tried = !!result && triedFor.change === change;
  const isApplied = applied !== null && JSON.stringify(applied) === change;
  const section = (
    <Section title="What-if" note="Optional">
      <div className="hd-stack">
        {applied && <Notice tone="info">The next build is <b>with changes</b>: {counted(applied)}. <span className="pg-line"><Button icon={<Undo2 />} onClick={() => onApply(null)}>Take them out</Button></span></Notice>}
        <p className="hd-muted">Try an urgent order, a day with less cutting, a material shortage or a laser down before you build with it.</p>
        <div className="hd-row">
          <Button icon={<FlaskConical />} onClick={() => setOpen(true)}>{size ? `Open the what-if (${size})` : "Try a change"}</Button>
          {running ? <Status tone="info">Trying it</Status> : result && !isApplied ? <Status tone="success">Its result is ready</Status> : sim?.error ? <Status tone="danger">It failed</Status> : null}
        </div>
      </div>
    </Section>
  );
  const drawer = (
    <Drawer open={open} onClose={() => setOpen(false)} title="What if…" actions={<>
      <span className="hd-grow">{problems.length ? <span data-tone="warning">{problems.slice(0, 3).join(" · ")}</span> : <span className="hd-muted">About a minute{nest ? ", a few more with nesting" : ""}. Nothing is saved until you use it in the plan.</span>}</span>
      <Button variant={tried ? undefined : "main"} busy={starting || running} disabled={problems.length > 0 || !base} onClick={run}>Try it</Button>
      <Button variant={tried ? "main" : undefined} disabled={!tried || isApplied} title={tried ? "The next build has these changes" : "Try the changes first"}
        onClick={() => { onApply(toScenario(draft)); setOpen(false); toast("The changes are in the plan's inputs: press Build"); }}>{isApplied ? "Used in the plan" : "Use in the plan"}</Button>
    </>}>
      <ScenarioEditor value={draft} onChange={setDraft} models={models} start={start} dayUnits={dayUnits} />
      <Checkbox label="Nest the result" hint="Base and what-if nested with Repeat + fill (rectangles): the sheets of each day and laser. Slower; it holds for the next Try." checked={nest} onChange={(e) => setNest(e.target.checked)} />
      {simErr && <Notice tone="warning" action={<Button onClick={load}>Try again</Button>}>The what-if could not be read: {simErr}</Notice>}
      {running && <Job title="Trying the change" state="running" words="The plan as it is, against the plan with the change" />}
      {result && (triedFor.change !== change || triedFor.inputs !== inputs) && <Notice tone="warning">{triedFor.change !== change ? "The changes above are" : "The plan's inputs are"} not those of this result any more: try again.</Notice>}
      {result && <SimResults result={result} simId={sim?.sim_id ?? ""} />}
      {!running && sim?.error && !result && <Failed title="The what-if failed"><span className="pg-log" dir="ltr">{sim.error}</span></Failed>}
    </Drawer>
  );
  return { section, drawer };
}
