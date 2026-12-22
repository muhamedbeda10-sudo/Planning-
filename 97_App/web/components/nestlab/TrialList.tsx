"use client";

import { ListChecks, RotateCcw, Square } from "lucide-react";
import { DataGrid, type Col } from "@/components/DataTable";
import { Ltr, SectionCard } from "@/components/primitives";
import { useToast } from "@/components/Toast";
import { nestLab, type Trial, type Trials } from "@/lib/nestLab";
import { figure, GOALS, notLaid, strategyTitle, type Goal } from "@/lib/nestLabCalc";
import { stamp } from "@/lib/format";
import { errorText, toggled, TrialBadge } from "@/components/nestlab/parts";

const SHOWN: Goal[] = ["complete", "sheets", "programs", "utilisation", "cut_length", "pierces"];

export function TrialList({ list, picked, onPicked, open, onOpen, onAgain, onChange }: {
  list: Trials; picked: string[]; onPicked: (ids: string[]) => void; open: string | null; onOpen: (id: string) => void; onAgain: (id: string) => void; onChange: () => void;
}) {
  const toast = useToast();
  const act = (f: () => Promise<unknown>) => void f().then(onChange, (e) => { toast(errorText(e), true); onChange(); });
  const columns: Col<Trial>[] = [
    {
      key: "strategy", label: "Way of nesting", start: true, value: (t) => strategyTitle(t.strategy),
      render: (t) => (
        <span className="inline-flex items-center gap-2">
          <input type="checkbox" checked={picked.includes(t.id)} disabled={t.status !== "done"} className="disabled:opacity-40 disabled:cursor-not-allowed" aria-label={`Compare ${strategyTitle(t.strategy)}, ${t.units} units`}
            title={t.status === "done" ? "Compare" : "Only a finished trial can be compared"} onClick={(e) => e.stopPropagation()} onChange={() => onPicked(toggled(picked, t.id))} />
          <button type="button" className="font-semibold text-start hover:underline" aria-pressed={open === t.id} onClick={(e) => { e.stopPropagation(); onOpen(t.id); }}>{strategyTitle(t.strategy)}</button>
        </span>
      ),
    },
    { key: "units", label: "Units asked", num: true },
    { key: "status", label: "State", render: (t) => <TrialBadge t={t} /> },
    ...SHOWN.map((g): Col<Trial> => ({ key: g, label: GOALS[g].short, title: GOALS[g].title, num: true, value: (t) => t.totals?.[g] ?? null, render: (t) => figure(g, t.totals?.[g]) })),
    { key: "not_laid", label: "Not laid", start: true, value: (t) => notLaid(t.not_laid), render: (t) => <span className="block sm:max-w-64 sm:truncate" title={notLaid(t.not_laid) ?? undefined}>{notLaid(t.not_laid) ?? "–"}</span> },
    { key: "created", label: "Made", render: (t) => <Ltr>{stamp(t.created)}</Ltr> },
    {
      key: "act", label: "Action", noFilter: true, value: () => null,
      render: (t) => {
        const name = `${strategyTitle(t.strategy)}, ${t.units} units`;
        if (t.status === "running" || t.status === "queued") return <button type="button" className="btn btn-ghost btn-sm" aria-label={`Stop ${name}`} onClick={(e) => { e.stopPropagation(); act(() => nestLab.stop(t.id)); }}><Square size={12} aria-hidden />Stop</button>;
        if (t.status === "failed" || t.status === "configured") return <button type="button" className="btn btn-ghost btn-sm" aria-label={`Start ${name} again`} onClick={(e) => { e.stopPropagation(); onAgain(t.id); }}><RotateCcw size={12} aria-hidden />{t.status === "failed" ? "Again" : "Start"}</button>;
        return null;
      },
    },
  ];
  return (
    <SectionCard icon={ListChecks} title="Trials" description="Open one to see its sheets; tick two or more to compare them">
      <DataGrid rows={list.experiments} columns={columns} rowKey={(t) => t.id} filters={false} search={false} maxHeight="420px" cards label="Trials" onRowClick={(t) => onOpen(t.id)}
        rowClass={(t) => (t.id === open ? "bg-surface-2" : "")} emptyTitle="No trials of this model yet" emptyHint="Set one up above and start it" />
      {list.older > 0 && <p className="text-xs text-muted mt-2">{list.older} older trials are not shown.</p>}
    </SectionCard>
  );
}
