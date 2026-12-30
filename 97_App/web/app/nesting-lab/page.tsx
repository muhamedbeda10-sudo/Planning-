"use client";

import { useEffect, useRef, useState } from "react";
import { Bot, FlaskConical, Puzzle, Scale } from "lucide-react";
import { ErrorState, TableSkeleton } from "@/components/DataTable";
import { Alert, PageTitle, SectionCard, Tabs } from "@/components/primitives";
import { CompareCard } from "@/components/nestlab/CompareCard";
import { CopilotCard, ProposalsCard, type OpenTalk } from "@/components/nestlab/CopilotCard";
import { NameNote, PartsCard } from "@/components/nestlab/PartsCard";
import { errorText, known, NameField } from "@/components/nestlab/parts";
import { SheetsCard } from "@/components/nestlab/SheetsCard";
import { TrialForm } from "@/components/nestlab/TrialForm";
import { TrialList } from "@/components/nestlab/TrialList";
import { TrialView } from "@/components/nestlab/TrialView";
import { useToast } from "@/components/Toast";
import { nestLab, type Overview, type OverviewAnswer } from "@/lib/nestLab";
import type { Goal } from "@/lib/nestLabCalc";
import { useApi, usePoll, useStored } from "@/lib/useApi";
import { Old } from "@/components/frame/Old";

export default function Page() { return <Old><NestingLab /></Old>; }

function NestingLab() {
  const { data, error, loading, reload } = useApi<OverviewAnswer>("nestlab", nestLab.overview);
  if (data?.ready) return <Lab o={data} onOverview={reload} />;
  return (
    <div className="page space-y-3 sm:space-y-4">
      <PageTitle title="Nesting lab" />
      <SectionCard icon={FlaskConical} title="Nesting lab">
        {error ? <ErrorState detail={error} onRetry={reload} />
          : data ? <ErrorState title="The nesting lab is not ready" detail={data.why} onRetry={reload} />
          : loading ? <TableSkeleton rows={4} cols={5} /> : null}
      </SectionCard>
    </div>
  );
}

function Lab({ o, onOverview }: { o: Overview; onOverview: () => void }) {
  const [saved, setModel] = useStored("nestlab-model", "");
  const [name, setName] = useStored("nestlab-name", "");
  const [goals, setGoals] = useStored<Goal[]>("nestlab-goals", ["complete", "sheets", "programs"]);
  const [tab, setTab] = useState("trials");
  const [open, setOpen] = useState<string | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [comparing, setComparing] = useState(false);
  const [talk, setTalk] = useState<OpenTalk | null>(null);
  const [told, setTold] = useState(0);
  const model = o.models.includes(saved) ? saved : (o.models[0] ?? "");
  const parts = useApi(model ? `parts:${model}` : null, () => nestLab.parts(model));
  const list = useApi(model ? `trials:${model}` : null, () => nestLab.trials(model));
  usePoll(list.reload, 3000, !!list.data?.running);
  usePoll(list.reload, 5000, tab === "trials" && !!talk);      // the copilot starts trials as well
  const toast = useToast();
  const again = (id: string) => void nestLab.again(id).then((r) => { list.reload(); choose(picked.filter((x) => x !== id)); if (open === id) setOpen(r.ids[0]); }, (e) => toast(errorText(e), true));

  const pick = (m: string) => { setModel(m); setOpen(null); setPicked([]); setComparing(false); };
  const choose = (ids: string[]) => { setPicked(ids); if (ids.length < 2) setComparing(false); };
  const decided = () => { parts.reload(); onOverview(); };
  const shown = list.data?.experiments.find((t) => t.id === open);
  const below = useRef<HTMLDivElement>(null);
  useEffect(() => { if (open || comparing) below.current?.scrollIntoView({ block: "start", behavior: "smooth" }); }, [open, comparing]);
  const waiting = parts.data?.waiting_for_a_person.length ?? 0;
  const goalsOn = goals.filter((g) => o.goals.includes(g));

  return (
    <div className="page space-y-3 sm:space-y-4">
      <PageTitle title="Nesting lab" sub="Try sheet layouts for a model and compare them. No plan is changed and nothing goes to the machines"
        actions={comparing || picked.length < 2 ? undefined : <button type="button" className="btn btn-primary btn-sm" onClick={() => { setTab("trials"); setOpen(null); setComparing(true); }}><Scale size={14} aria-hidden />Compare {picked.length} trials</button>}>
        <label className="inline-flex items-center gap-2">
          <span className="filter-label">Model</span>
          <select className="ctl" value={model} onChange={(e) => pick(e.target.value)}>{o.models.map((m) => <option key={m} value={m}>{m}</option>)}</select>
        </label>
        <Tabs label="Nesting lab" value={tab} onChange={setTab} items={[
          { id: "trials", label: "Trials", icon: FlaskConical },
          { id: "parts", label: "Parts and sheets", icon: Puzzle, ...(waiting ? { count: waiting } : {}) },
          { id: "copilot", label: "Copilot", icon: Bot, ...(o.waiting ? { count: o.waiting } : {}) },
        ]} />
      </PageTitle>
      {!o.true_shapes && <Alert tone="warn">The true-shape engine is not installed on the server: parts are laid as rectangles, so more sheets are needed.</Alert>}

      {tab === "trials" && (
        <>
          {parts.error ? <SectionCard icon={FlaskConical} title="New trial"><ErrorState detail={parts.error} onRetry={parts.reload} /></SectionCard>
            : parts.data ? <TrialForm key={model} o={o} parts={parts.data} onParts={() => setTab("parts")} onStarted={list.reload} />
            : <SectionCard icon={FlaskConical} title="New trial"><TableSkeleton rows={3} cols={4} /></SectionCard>}
          {list.error && <Alert tone="bad">{list.error}</Alert>}
          {list.data && <TrialList list={list.data} picked={picked} onPicked={choose} open={open} onAgain={again} onOpen={(id) => { setComparing(false); setOpen(id); }} onChange={list.reload} />}
          <div ref={below} className="scroll-mt-24">
            {comparing && picked.length > 1 && <CompareCard ids={picked} goals={goalsOn} all={o.goals} onGoals={setGoals} onClose={() => setComparing(false)} />}
            {!comparing && open && shown && <TrialView id={open} mark={shown.status} onAgain={again} />}
          </div>
        </>
      )}

      {tab === "parts" && (
        <>
          <SectionCard icon={Puzzle} title="Who decides"><div className="space-y-3"><NameField name={name} onName={setName} />{!name.trim() && <NameNote />}</div></SectionCard>
          {parts.error && <Alert tone="bad">{parts.error}</Alert>}
          {parts.data && <PartsCard parts={parts.data} reasons={o.reasons} name={name} onChange={decided} />}
          <SheetsCard o={o} stocks={[...new Set((parts.data?.parts ?? []).flatMap((p) => (p.stock && known(p.stock) ? [p.stock] : [])))]} name={name} onChange={onOverview} />
        </>
      )}

      {tab === "copilot" && (
        <>
          <CopilotCard o={o} model={model} talk={talk} onTalk={setTalk} onChange={() => { setTold((n) => n + 1); list.reload(); onOverview(); }} />
          <SectionCard icon={Puzzle} title="Who decides"><NameField name={name} onName={setName} /></SectionCard>
          <ProposalsCard name={name} mark={String(told)} onChange={onOverview} />
        </>
      )}
    </div>
  );
}
