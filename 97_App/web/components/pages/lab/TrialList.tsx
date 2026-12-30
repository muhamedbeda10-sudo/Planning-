"use client";

import { RotateCcw, Square } from "lucide-react";
import { Button, DataTable, Empty, Section, type Column } from "hadi-ui";
import { DeletePlan } from "@/components/pages/DeletePlan";
import { useToast } from "@/components/Toast";
import { stamp } from "@/lib/format";
import { nestLab, type Trial, type Trials } from "@/lib/nestLab";
import { figure, GOALS, notLaid, notLaidShort, strategyTitle, type Goal } from "@/lib/nestLabCalc";
import { useTable } from "../bits";
import { errorText, toggled, TrialState } from "./parts";

const SHOWN: Goal[] = ["complete", "sheets", "programs", "utilisation", "cut_length", "pierces"];

export function TrialList({ list, picked, onPicked, open, onOpen, onAgain, onDeleted, onChange }: {
  list: Trials; picked: string[]; onPicked: (ids: string[]) => void; open: string | null; onOpen: (id: string) => void; onAgain: (id: string) => void; onDeleted: (id: string) => void; onChange: () => void;
}) {
  const toast = useToast(), table = useTable();
  const act = (f: () => Promise<unknown>) => void f().then(onChange, (e) => { toast(errorText(e), true); onChange(); });
  const columns: Column<Trial>[] = [
    { id: "strategy", header: "Way of nesting", pinned: true, width: 140, value: (t) => strategyTitle(t.strategy) },
    { id: "pick", header: "Compare", width: 108, sortable: false, filterable: false, value: (t) => (picked.includes(t.id) ? "Yes" : "No"),
      cell: (t) => <input type="checkbox" checked={picked.includes(t.id)} disabled={t.status !== "done"} onChange={() => onPicked(toggled(picked, t.id))}
        aria-label={`Compare ${strategyTitle(t.strategy)}, ${t.units} units`} title={t.status === "done" ? "Compare" : "Only a finished trial can be compared"} /> },
    { id: "units", header: "Units asked", kind: "number", width: 92, value: (t) => t.units },
    { id: "status", header: "State", width: 145, value: (t) => t.status, cell: (t) => <TrialState t={t} /> },
    { id: "act", header: "Again, stop or delete", width: 190, sortable: false, filterable: false, value: () => null, cell: (t) => {
      const name = `${strategyTitle(t.strategy)}, ${t.units} units`;
      if (t.status === "running" || t.status === "queued") return <Button icon={<Square />} aria-label={`Stop ${name}`} onClick={() => act(() => nestLab.stop(t.id))}>Stop</Button>;
      return (
        <span className="hd-row">
          <Button icon={<RotateCcw />} aria-label={`Lay ${name} again`} title="The same settings, with the library, the decisions and the engine of now" onClick={() => onAgain(t.id)}>{t.status === "configured" ? "Start" : "Again"}</Button>
          <DeletePlan thing="trial" what={`${name} · ${stamp(t.created)}`} detail="Its figures and its drawings. What was decided about the parts and the sheets stays." onDelete={() => nestLab.delete(t.id)} onDone={() => onDeleted(t.id)} />
        </span>
      );
    } },
    ...SHOWN.map((g): Column<Trial> => ({ id: g, header: GOALS[g].short, kind: "number", width: 84, value: (t) => t.totals?.[g] ?? null, cell: (t) => figure(g, t.totals?.[g]), about: { counts: GOALS[g].title } })),
    { id: "not_laid", header: "Not laid", width: 230, value: (t) => notLaid(t.not_laid), cell: (t) => <span title={notLaid(t.not_laid) ?? undefined}>{notLaidShort(t.not_laid) ?? "–"}</span> },
    { id: "created", header: "Made", width: 115, value: (t) => t.created, cell: (t) => stamp(t.created) },
  ];
  return (
    <Section title="Trials" note="Open one to see its sheets; tick two or more to compare them">
      <DataTable {...table} name="lab-trials" label="Trials" noun={{ one: "trial", other: "trials" }} rows={list.experiments} columns={columns} rowKey={(t) => t.id} pageSize={15} phone="cards"
        openKey={open} onOpen={(t) => onOpen(t.id)} note={list.older > 0 ? `${list.older} older trials are not shown.` : undefined}
        empty={<Empty title="No trials of this model yet">Set one up above and start it.</Empty>} />
    </Section>
  );
}
