"use client";

import { useState } from "react";
import { X } from "lucide-react";
import { DataTable, Facing, Failed, IconButton, Loading, Notice, Section, type Column } from "hadi-ui";
import { Code, exportAs, useTable } from "@/components/pages/bits";
import { Part } from "@/components/pages/PartSign";
import { api, type FreeJob, type FreeResult } from "@/lib/api";
import { num, stamp } from "@/lib/format";
import { bestOf, COMPARED, plateOf, stocksOf, stockKey, stockName } from "@/lib/freeNest";
import { useApi } from "@/lib/useApi";
import { AllDrawings, DrawingWindow, type Shot } from "./Drawings";
import { Operators } from "./Operators";

type Row = FreeJob & { name: string };

/** Trials side by side: two held against each other, more in a table with the best of each figure marked; then the drawings of
 *  each thickness beside each other. A person decides. */
export function Compare({ jobs, onClose }: { jobs: FreeJob[]; onClose: () => void }) {
  const results = useApi(`compare:${jobs.map((j) => j.id).join()}`, () => Promise.all(jobs.map((j) => api.freeResult(j.id))));
  const table = useTable();
  const rows: Row[] = jobs.map((j) => {
    const name = [stamp(j.created), [j.asked, j.settings].filter(Boolean).join("; ") || "usual settings"].join(" · "), same = jobs.filter((x) => stamp(x.created) === stamp(j.created) && x.settings === j.settings && x.asked === j.asked);
    return { ...j, name: same.length > 1 ? `${name} (${same.indexOf(j) + 1})` : name };
  });
  const [a, b, more] = rows;
  const differ = new Set(jobs.map((j) => j.same)).size > 1, short = rows.filter((r) => r.missing || (r.totals && r.totals.placed < r.totals.pieces));
  // on sheets of other sizes the number of sheets says little: the plate they take is said
  const areas = results.data && new Set(results.data.map((r) => plateOf(r).sizes)).size > 1 ? results.data.map((r) => plateOf(r).area) : null;
  const columns: Column<Row>[] = [
    { id: "trial", header: "Trial", pinned: true, width: 260, value: (r) => r.name, cell: (r) => <b className="pg-wrap">{r.name}</b> },
    { id: "what", header: "Parts", width: 200, value: (r) => r.what },
    ...COMPARED.map((c): Column<Row> => {
      const best = bestOf(rows.map((r) => r.totals?.[c.id]), c.better);
      const marked = !differ && !short.length && !(c.id === "sheets" && areas);
      return { id: c.id, header: c.name, kind: "number", width: 120, value: (r) => r.totals?.[c.id] ?? null, cell: (r) => { const v = r.totals?.[c.id]; return v == null ? "—" : marked && best[rows.indexOf(r)] ? <span className="pg-best">{num(v, c.digits)}</span> : num(v, c.digits); } };
    }),
  ];
  return (
    <Part sign="laser" title={`${rows.length} trials side by side`} end={<IconButton label="Close the comparison" icon={<X />} onClick={onClose} />}>
      <div className="hd-stack">
        {differ && <Notice tone="warning">These trials do not have the same parts in the same numbers, so their figures cannot be held against each other.</Notice>}
        {short.map((r) => <Notice key={r.id} tone="warning">{r.name}: not every piece was nested, so fewer sheets mean nothing.</Notice>)}
        {areas && !differ && <Notice tone="info">The sheets are not of the same size, so their number says little. Plate taken: {rows.map((r, i) => `${num(areas[i], 1)} m² (${r.settings || "usual settings"})`).join(", ")}.</Notice>}
        {!more ? (
          <Facing label="Two trials held against each other" verdict={differ ? "The parts are not the same" : "The better figure is ticked. You decide."} a={{ name: a.name }} b={{ name: b.name }}
            facts={COMPARED.map((c) => ({ name: c.name, a: a.totals?.[c.id] == null ? null : num(a.totals[c.id]!, c.digits), b: b.totals?.[c.id] == null ? null : num(b.totals[c.id]!, c.digits),
              n: [a.totals?.[c.id] ?? null, b.totals?.[c.id] ?? null], better: differ || short.length || (c.id === "sheets" && areas) ? undefined : c.better }))} />
        ) : <DataTable {...table} label="Trials side by side" noun={{ one: "trial", other: "trials" }} rows={rows} columns={columns} rowKey={(r) => r.id} zoom={false} phone="cards" onExport={exportAs("trials_compared", columns)} />}
        {results.error && <Failed title="The drawings of these trials could not be read" onRetry={results.reload}>{results.error}</Failed>}
        {!results.data && !results.error && <Loading rows={4} label="Reading the drawings" />}
        {results.data && <BySheet rows={rows} results={results.data} />}
        <Operators ids={jobs.map((j) => j.id)} />
      </div>
    </Part>
  );
}

/** For each thickness and material, the drawings of every trial beside each other. */
function BySheet({ rows, results }: { rows: Row[]; results: FreeResult[] }) {
  const [large, setLarge] = useState<string | null>(null);
  const stocks = stocksOf(results.flatMap((r) => r.blocks.map((x) => ({ thk: x.thk, mat: x.material }))));
  const of = (stock: string, i: number) => results[i].blocks.filter((x) => stockKey({ thk: x.thk, mat: x.material }) === stock);
  /** `named`: over the whole window, where the trial is not in sight */
  const shots = (stock: string, i: number, named?: boolean): Shot[] => of(stock, i).flatMap((x) => x.layouts.map((layout) => ({ block: `${i}:${x.block}`, words: named ? `${rows[i].name} · ${stockName(stock)} · ${x.size}` : x.size, layout, review: x.note || undefined })));
  return (
    <>
      {stocks.map((stock) => (
        <Section key={stock} level={3} title={stockName(stock)}>
            <div className="pg-side">
              {rows.map((r, i) => {
                const blocks = of(stock, i), sheets = blocks.reduce((n, x) => n + x.sheets, 0);
                return (
                  <div key={r.id} className="hd-stack">
                    <b className="pg-wrap">{r.name}</b>
                    <span className="hd-muted">{blocks.length ? <><Code>{blocks.map((x) => x.size).join(", ")}</Code> · {num(sheets)} sheet{sheets === 1 ? "" : "s"}</> : "Nothing of it in this trial"}</span>
                    {blocks.length > 0 && <AllDrawings shots={shots(stock, i)} onOpen={setLarge} />}
                  </div>
                );
              })}
            </div>
        </Section>
      ))}
      <DrawingWindow shots={stocks.flatMap((s) => rows.flatMap((_, i) => shots(s, i, true)))} at={large} onAt={setLarge} />
    </>
  );
}
