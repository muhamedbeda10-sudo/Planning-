"use client";

import { useEffect, useRef, useState } from "react";
import { Bot, FlaskConical, Puzzle, Scale } from "lucide-react";
import { Button, Combobox, Failed, Loading, Notice, PageBar, PageHead, Section, Tabs } from "hadi-ui";
import { Page as Room } from "hadi-ui/templates";
import { Stale, Unread } from "@/components/pages/bits";
import { Compare } from "@/components/pages/lab/Compare";
import { Copilot, Proposals, type OpenTalk } from "@/components/pages/lab/Copilot";
import { errorText, known, NameField } from "@/components/pages/lab/parts";
import { PartsDecide } from "@/components/pages/lab/PartsDecide";
import { SheetSizes } from "@/components/pages/lab/SheetSizes";
import { TrialForm } from "@/components/pages/lab/TrialForm";
import { TrialList } from "@/components/pages/lab/TrialList";
import { TrialView } from "@/components/pages/lab/TrialView";
import { useToast } from "@/components/Toast";
import { nestLab, type Overview, type OverviewAnswer } from "@/lib/nestLab";
import type { Goal } from "@/lib/nestLabCalc";
import { changed, useApi, usePoll, useStored } from "@/lib/useApi";

export default function NestingLab() {
  const { data, error, reload } = useApi<OverviewAnswer>("nestlab", nestLab.overview);
  return (
    <Room>
      <PageHead named title="Nesting lab" sub="Try sheet layouts for a model and compare them. No plan is changed and nothing goes to the machines." />
      {data?.ready ? <Lab o={data} onOverview={reload} />
        : error || data ? <Failed title={data ? "The nesting lab is not ready" : "The nesting lab could not be read"} onRetry={reload}>{data ? data.why : error}</Failed>
        : <Loading rows={8} label="Reading the nesting lab" />}
    </Room>
  );
}

function Lab({ o, onOverview }: { o: Overview; onOverview: () => void }) {
  const [saved, setModel] = useStored("nestlab-model", "");
  const [name, setName] = useStored("nestlab-name", "");
  const [goals, setGoals] = useStored<Goal[]>("nestlab-goals", ["complete", "sheets", "programs"]);
  const [tab, setTab] = useState<"trials" | "parts" | "copilot">("trials");
  const [open, setOpen] = useState<string | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [comparing, setComparing] = useState(false);
  const [talk, setTalk] = useState<OpenTalk | null>(null);
  const model = o.models.includes(saved) ? saved : (o.models[0] ?? "");
  const parts = useApi(model ? `parts:${model}` : null, () => nestLab.parts(model));
  const list = useApi(model ? `trials:${model}` : null, () => nestLab.trials(model));
  usePoll(list.reload, 3000, !!list.data?.running);
  usePoll(list.reload, 5000, tab === "trials" && !!talk);      // the copilot starts trials as well
  const toast = useToast();
  const again = (id: string) => void nestLab.again(id).then((r) => {
    if (!r.started && r.ids[0] === id) { list.reload(); toast(["queued", "running"].includes(list.data?.experiments.find((t) => t.id === id)?.status ?? "") ? "It runs already" : "Nothing it stands on has changed since: its result would be the same"); return; }
    list.reload(); choose(picked.filter((x) => x !== id)); if (open === id) setOpen(r.ids[0]); }, (e) => toast(errorText(e), true));

  const pick = (m: string) => { setModel(m); setOpen(null); setPicked([]); setComparing(false); };
  const choose = (ids: string[]) => { setPicked(ids); if (ids.length < 2) setComparing(false); };
  const decided = () => { parts.reload(); onOverview(); };
  const shown = list.data?.experiments.find((t) => t.id === open);
  const below = useRef<HTMLDivElement>(null);
  useEffect(() => { if (open || comparing) below.current?.scrollIntoView({ block: "start", behavior: "smooth" }); }, [open, comparing]);
  const waiting = parts.data?.waiting_for_a_person.length ?? 0;
  const goalsOn = goals.filter((g) => o.goals.includes(g));

  return (
    <>
      <PageBar label="Nesting lab: its views, the model" views={
        <Tabs look="filled" label="Nesting lab" value={tab} onChange={(id) => setTab(id as typeof tab)} tabs={[
          { value: "trials", label: "Trials", icon: <FlaskConical /> },
          { value: "parts", label: "Parts and sheets", icon: <Puzzle />, waits: waiting },
          // off on the server and nothing of it to decide: no view that only says so
          ...(o.copilot.available || o.waiting ? [{ value: "copilot", label: "Copilot", icon: <Bot />, waits: o.waiting }] : []),
        ]} />}
        actions={<>
          <Combobox label="Model" placeholder="Pick a model" value={model || null} onChange={(m) => m && pick(m)} options={o.models.map((m) => ({ value: m, label: m }))} />
          {!comparing && picked.length > 1 && <Button variant="main" icon={<Scale />} onClick={() => { setTab("trials"); setOpen(null); setComparing(true); }}>Compare {picked.length} trials</Button>}
        </>} />
      {!o.true_shapes && <Notice tone="warning">The true-shape engine is not installed on the server: parts are laid as rectangles, so more sheets are needed.</Notice>}

      {tab === "trials" && (
        <>
          {parts.data ? <TrialForm key={model} o={o} parts={parts.data} onParts={() => setTab("parts")} onStarted={list.reload} />
            : <Section title="New trial">{parts.error ? <Failed title="The parts of this model could not be read" onRetry={parts.reload}>{parts.error}</Failed> : <Loading rows={5} label="Reading the parts of this model" />}</Section>}
          {list.error && (list.data ? <Stale what="The trials" of={list} /> : <Unread what="The trials" of={list} />)}
          {list.data && <TrialList list={list.data} picked={picked} onPicked={choose} open={open} onAgain={again} onOpen={(id) => { setComparing(false); setOpen(id); }} onChange={list.reload}
            onDeleted={(id) => { if (open === id) setOpen(null); choose(picked.filter((x) => x !== id)); list.reload(); }} />}
          <div ref={below} className="pg-at">
            {comparing && picked.length > 1 && <Compare ids={picked} goals={goalsOn} all={o.goals} onGoals={setGoals} onClose={() => setComparing(false)} />}
            {!comparing && open && shown && <TrialView id={open} mark={shown.status} onAgain={again} />}
          </div>
        </>
      )}

      {tab === "parts" && (
        <>
          <NameField name={name} onName={setName} hint={name.trim() ? undefined : "Write it to decide: every decision keeps who made it and when"} />
          {parts.error && (parts.data ? <Stale what="The parts of this model" of={parts} /> : <Unread what="The parts of this model" of={parts} />)}
          {parts.data && <PartsDecide parts={parts.data} reasons={o.reasons} name={name} onChange={decided} />}
          <SheetSizes o={o} stocks={[...new Set((parts.data?.parts ?? []).flatMap((p) => (p.stock && known(p.stock) ? [p.stock] : [])))]} name={name} onChange={onOverview} />
        </>
      )}

      {tab === "copilot" && (
        <>
          <Copilot o={o} model={model} talk={talk} onTalk={setTalk} onChange={() => { changed("proposals"); list.reload(); onOverview(); }} />
          <NameField name={name} onName={setName} />
          <Proposals name={name} onChange={onOverview} />
        </>
      )}
    </>
  );
}
