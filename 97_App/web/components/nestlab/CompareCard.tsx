"use client";

import { Scale, X } from "lucide-react";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { Alert, Ltr, SectionCard } from "@/components/primitives";
import { nestLab, type Comparison } from "@/lib/nestLab";
import { better, distance, figure, GOALS, notLaid, strategyTitle, type Goal } from "@/lib/nestLabCalc";
import { useApi } from "@/lib/useApi";
import { Chips, toggled } from "@/components/nestlab/parts";

type Row = Comparison["experiments"][number];

/** Trials of the same pieces side by side, and the one the chosen order of goals puts first. A person decides. */
export function CompareCard({ ids, goals, all, onGoals, onClose }: { ids: string[]; goals: Goal[]; all: Goal[]; onGoals: (g: Goal[]) => void; onClose: () => void }) {
  const { data: c, error, reload } = useApi(goals.length ? `compare:${ids.join()}:${goals.join()}` : null, () => nestLab.compare(ids, goals));
  const r = c?.recommendation;
  const name = (id: string) => { const e = c?.experiments.find((x) => x.id === id); return e ? strategyTitle(e.strategy) : id; };
  const away = (row: Row, g: Goal) => c?.against_the_first.find((x) => x.id === row.id)?.[g];
  const columns: Col<Row>[] = [
    { key: "strategy", label: "Way of nesting", start: true, value: (e) => strategyTitle(e.strategy), render: (e) => <span className="font-semibold">{strategyTitle(e.strategy)}{e.ok ? "" : " (not valid)"}</span> },
    ...all.map((g): Col<Row> => ({
      key: g, label: GOALS[g].short, title: GOALS[g].title, num: true, value: (e) => e[g],
      render: (e) => {
        const d = away(e, g), best = c?.best_of_each[g];
        const b = d === undefined ? 0 : better(g, d);
        return (
          <span className="inline-flex flex-col items-start sm:items-end leading-tight">
            <span className={best && best.length < (c?.experiments.length ?? 0) && best.includes(e.id) ? "font-bold" : ""}>{figure(g, e[g])}</span>
            {d !== undefined && <span className={`text-xs ${b > 0 ? "text-ok-fg" : b < 0 ? "text-bad-fg" : "text-muted"}`}>{distance(g, d)}</span>}
          </span>
        );
      },
    })),
  ];
  const missed = c && notLaid(c.experiments[0].not_laid);
  const op = c?.operator?.programs ?? [];
  return (
    <SectionCard icon={Scale} title="Comparison" description={c ? `The small figures are the distance from ${strategyTitle(c.experiments[0].strategy)}` : undefined}
      end={<button type="button" className="btn btn-ghost btn-sm" onClick={onClose}><X size={13} aria-hidden />Close</button>}>
      <div className="space-y-3">
        <Chips order label="What matters, the first one first" on={goals} onToggle={(g) => onGoals(toggled(goals, g) as Goal[])} items={all.map((g) => ({ id: g, text: GOALS[g].title }))} />
        {!goals.length && <Alert tone="info">Pick what matters to you to see which trial comes first.</Alert>}
        {error && <ErrorState title="These trials cannot be compared" detail={error} onRetry={reload} />}
        {!c && !error && goals.length > 0 && <TableSkeleton rows={2} cols={6} />}
        {c && r && (
          <>
            {r.recommended ? (
              <Alert tone="ok">
                <b>{name(r.recommended)}</b> comes first by {r.goals.map((g) => GOALS[g].title.toLowerCase()).join(", then ")}{r.equal.length ? <>, equal with {r.equal.map(name).join(", ")}</> : ""}. It is a recommendation: you decide.
              </Alert>
            ) : <Alert tone="bad">None of them can be recommended.</Alert>}
            {r.left_out.map((x) => <Alert key={x.id} tone="warn">{name(x.id)} is left out: {x.why}.</Alert>)}
            {missed && <Alert tone="warn">Not in these figures: {missed}.</Alert>}
            <DataGrid rows={c.experiments} columns={columns} rowKey={(e) => e.id} filters={false} search={false} cards label="Comparison" exportName="nesting_comparison" />
            {op.length > 0 && (
              <details className="text-sm">
                <summary className="cursor-pointer text-muted font-semibold">The operator&apos;s own programs of this model ({op.length})</summary>
                <ul className="mt-1.5 space-y-1 list-disc ps-5">
                  {op.map((p, i) => <li key={i}><Ltr>{p.thickness}mm {p.material} · {p.sheet} · ×{p.runs} · {p.pieces} pieces · {figure("utilisation", p.utilisation)}</Ltr></li>)}
                </ul>
                <p className="mt-1.5 text-muted">For how many units each was made is not known, so only the sheet use can be compared.</p>
              </details>
            )}
          </>
        )}
      </div>
    </SectionCard>
  );
}
