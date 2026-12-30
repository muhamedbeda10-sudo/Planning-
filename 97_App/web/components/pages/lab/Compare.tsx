"use client";

import { Download, X } from "lucide-react";
import { Button, DataTable, Facing, Failed, Fold, IconButton, Loading, Notice, Section, type Column } from "hadi-ui";
import { nestLab, type Comparison } from "@/lib/nestLab";
import { better, distance, figure, GOALS, notLaid, trialName, type Goal } from "@/lib/nestLabCalc";
import { useApi } from "@/lib/useApi";
import { Code, exportAs, useTable } from "../bits";
import { Picks } from "./parts";

type Row = Comparison["experiments"][number];
/** Trials of the same pieces, and the one the chosen order of goals puts first: two of them held against each other, more in a
 *  table. A person decides. */
export function Compare({ ids, goals, all, onGoals, onClose }: { ids: string[]; goals: Goal[]; all: Goal[]; onGoals: (g: Goal[]) => void; onClose: () => void }) {
  const { data: c, error, reload } = useApi(goals.length ? `compare:${ids.join()}:${goals.join()}` : null, () => nestLab.compare(ids, goals));
  const table = useTable();
  const r = c?.recommendation, first = c?.experiments[0];
  /** what tells it apart; two of the same settings (the library changed between them) are numbered */
  const title = (e: Row) => {
    const n = trialName(e.config), same = c?.experiments.filter((x) => trialName(x.config) === n) ?? [];
    return same.length > 1 ? `${n} (${same.indexOf(e) + 1})` : n;
  };
  const name = (id: string) => { const e = c?.experiments.find((x) => x.id === id); return e ? title(e) : id; };
  /** how far a trial is from the first one */
  const away = (e: Row, g: Goal) => {
    const d = c?.against_the_first.find((x) => x.id === e.id)?.[g], b = d === undefined ? 0 : better(g, d);
    return d === undefined ? null : <small data-tone={b > 0 ? "success" : b < 0 ? "danger" : undefined}>{distance(g, d)}</small>;
  };
  const columns: Column<Row>[] = [
    { id: "trial", header: "Trial", pinned: true, width: 220, value: title, cell: (e) => <b>{title(e)}{e.ok ? "" : " (not valid)"}</b> },
    ...all.map((g): Column<Row> => ({ id: g, header: GOALS[g].short, kind: "number", width: 105, value: (e) => e[g], about: { counts: GOALS[g].title }, cell: (e) => {
      const best = c?.best_of_each[g], one = best && best.length < (c?.experiments.length ?? 0) && best.includes(e.id);
      return <span className="pg-away">{one ? <b>{figure(g, e[g])}</b> : <span>{figure(g, e[g])}</span>}{away(e, g)}</span>;
    } })),
  ];
  const missed = first && notLaid(first.not_laid), op = c?.operator?.programs ?? [];
  const save = exportAs("nesting_comparison", columns);
  const said = !c || !r ? null : r.recommended
    ? `${name(r.recommended)} comes first by ${r.goals.map((g) => GOALS[g].title.toLowerCase()).join(", then ")}${r.equal.length ? `, equal with ${r.equal.map(name).join(", ")}` : ""}. It is a recommendation: you decide.`
    : "None of them can be recommended.";
  const [a, b, more] = c?.experiments ?? [];
  const facing = !!a && !!b && !more;
  return (
    <Section title="Comparison" note={first && !facing ? `The small figures are the distance from ${title(first)}` : undefined}
      end={<span className="hd-row">{facing && <Button icon={<Download />} onClick={() => save(c!.experiments)}>Export</Button>}<IconButton label="Close the comparison" icon={<X />} onClick={onClose} /></span>}>
      <div className="hd-stack">
        <Picks order label="What matters, the first one first" on={goals} onChange={(g) => onGoals(g as Goal[])} items={all.map((g) => ({ id: g, text: GOALS[g].title }))} />
        {!goals.length && <Notice tone="info">Pick what matters to you to see which trial comes first.</Notice>}
        {error && <Failed title="These trials cannot be compared" onRetry={reload}>{error}</Failed>}
        {!c && !error && goals.length > 0 && <Loading rows={4} label="Comparing the trials" />}
        {c && r && (
          <>
            {!facing && <Notice tone={r.recommended ? "success" : "danger"}>{said}</Notice>}
            {r.left_out.map((x) => <Notice key={x.id} tone="warning">{name(x.id)} is left out: {x.why}.</Notice>)}
            {missed && <Notice tone="warning">Not in these figures: {missed}.</Notice>}
            {facing ? (
              <Facing label="Two trials held against each other" verdict={said} a={{ name: title(a), state: a.ok ? undefined : "Not valid" }} b={{ name: title(b), state: b.ok ? undefined : "Not valid" }}
                facts={all.map((g) => ({ name: GOALS[g].title, a: figure(g, a[g]), b: <span className="pg-away">{figure(g, b[g])}{away(b, g)}</span>, n: [a[g], b[g]], better: GOALS[g].more ? "more" : "less" }))} />
            ) : <DataTable {...table} label="Comparison" noun={{ one: "trial", other: "trials" }} rows={c.experiments} columns={columns} rowKey={(e) => e.id} zoom={false} phone="cards" onExport={save} />}
            {op.length > 0 && (
              <Fold title="The operator's own programs of this model" count={op.length}>
                <ul className="pg-list">{op.map((p, i) => <li key={i}><Code>{p.thickness}mm {p.material} · {p.sheet} · ×{p.runs} · {p.pieces} pieces · {figure("utilisation", p.utilisation)}</Code></li>)}</ul>
                <p className="hd-muted">For how many units each was made is not known, so only the sheet use can be compared.</p>
              </Fold>
            )}
          </>
        )}
      </div>
    </Section>
  );
}
