"use client";

import { useState } from "react";
import { RefreshCw } from "lucide-react";
import { Button, Fold, Notice, Select, useMedia, type Column } from "hadi-ui";
import { Part } from "@/components/pages/PartSign";
import { api, type BatchModel } from "@/lib/api";
import type { RunWords } from "@/lib/buildRun";
import { num, pct } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useToast } from "@/components/Toast";
import { Code, Table } from "../bits";
import { RunJob } from "../RunJob";

// D211 batch per model (Beda 09-12): the units of a model are cut in batches of K whole units on every thickness, so a
// batch closes K complete units. The engine tries every K, marks the best (least sheet area = best use, then fewest
// programs) and the plan is built with it; Beda may pick another K per model, and the plan is built again with his picks (a
// new plan, same inputs). Nothing is picked on a nested plan: pick first, then Generate nesting.

const BATCH_RUN: RunWords = {
  name: "Batches", ended: "This build has ended; its row stands under Earlier builds on New plan.", made: "The plan with your batches is built",
  madeBadly: "The plan with your batches was built", stopped: "The build stopped", open: "Open the new plan",
};
const choice = (m: BatchModel) => m.picked ?? m.best_k ?? 0;

/** `run` is the build this started, kept by the page. */
export function Batch({ path, run, onRun }: { path: string; run: string | null; onRun: (runId: string | null) => void }) {
  const b = useApi(`batch:${path}`, () => api.planBatch(path));
  const toast = useToast();
  const [picks, setPicks] = useState<Record<string, number>>({});
  const [busy, setBusy] = useState(false);
  const desk = useMedia("(min-width: 1024px)");
  if (b.error) return <Notice tone="warning" action={<Button onClick={b.reload}>Try again</Button>}>The batch per model could not be read: {b.error}</Notice>;
  if (!b.data?.available || b.data.models.length === 0) return null;
  const { models, split, nested } = b.data;
  const cur = (m: BatchModel) => picks[m.model] ?? choice(m);
  const of = (m: BatchModel) => m.options.find((x) => x.k === cur(m));
  const changed = models.filter((m) => cur(m) !== choice(m));
  const go = async () => {
    setBusy(true);
    try {
      const r = await api.rebatch(path, Object.fromEntries(models.map((m) => [m.model, cur(m) === m.best_k ? 0 : cur(m)])));
      onRun(r.run_id);
      toast(`Plan building again with your batch sizes (${r.run_id}). Its progress shows here.`);
    } catch (e) { toast((e as Error).message, true); }
    setBusy(false);
  };
  const long = desk && models.length > 8;      // a long list scrolls in a frame of its own, a short one takes the room it needs
  const columns: Column<BatchModel>[] = [
    { id: "model", header: "Model (BOM)", pinned: true, width: 150, value: (m) => m.model, cell: (m) => <b>{m.model}</b> },
    { id: "units", header: "Units", kind: "number", width: 85, value: (m) => m.units },
    // the order goes by what the plan was built with, so a row does not move from under the hand that picks
    { id: "batch", header: "Batch (units)", kind: nested ? "number" : "text", width: nested ? 130 : 250, filterable: false, value: (m) => (nested ? m.used_k : choice(m)),
      cell: nested ? undefined : (m) => (
        <span className="hd-row">
          <Select className="pg-batch" aria-label={`Batch size of ${m.model}`} value={String(cur(m))} disabled={busy || !!run} onChange={(e) => setPicks((p) => ({ ...p, [m.model]: Number(e.target.value) }))}
            options={m.options.map((x) => ({ value: String(x.k), label: `${x.k}${x.k === m.best_k ? " ★" : ""} · ${x.sheets} sheets · ${pct(x.util_pct)}` }))} />
          {m.used_k !== null && m.used_k !== cur(m) && <span className="hd-muted">built {m.used_k}</span>}
        </span>
      ) },
    { id: "sheets", header: "Sheets", kind: "number", width: 90, value: (m) => of(m)?.sheets },
    { id: "util", header: "Used %", kind: "number", width: 95, value: (m) => of(m)?.util_pct, cell: (m) => pct(of(m)?.util_pct) },
    { id: "scrap", header: "Scrap %", kind: "number", width: 95, value: (m) => of(m)?.scrap_pct, cell: (m) => pct(of(m)?.scrap_pct) },
    { id: "programs", header: "Programs", kind: "number", width: 105, value: (m) => of(m)?.programs },
    { id: "alone", header: "Each thickness alone", width: 260, value: (m) => `${num(m.today.sheets)} sheets · ${pct(m.today.util_pct)} · ${m.today.programs} programs`, cell: (m) => <span className="hd-muted"><Code>{num(m.today.sheets)} sheets · {pct(m.today.util_pct)} · {m.today.programs} programs</Code></span> },
  ];
  const table = <div className={long ? "pg-box" : undefined} data-low><Table label="Batch size per model" noun={{ one: "model", other: "models" }} rows={models} columns={columns} keep={nested ? [] : ["batch", "sheets", "util", "scrap", "programs"]} rowKey={(m) => m.model} phone="cards" fill={long}
    note="Sheets here are the rough nest (rectangles and the operator's programs); the final nest is usually a little lower." /></div>;
  return (
    <>
      {split.length > 0 && <Notice tone="warning">Not on one day (no room in the day limit before the due date): {split.map((s) => `${s.model} ${s.assy} ${s.units} units`).join(", ")}</Notice>}
      {run && <RunJob runId={run} words={BATCH_RUN} onAgain={() => onRun(null)} />}
      {nested ? <Fold title="Batch per model" count={models.length}>{table}</Fold> : (
        <Part sign="transformer" hue={1} title="Batch per model" note="Units of one model cut together on every thickness. ★ is the best: least sheet area, then fewest programs."
          end={!run && <Button variant={changed.length ? "main" : undefined} icon={<RefreshCw />} busy={busy} disabled={!changed.length} onClick={go} title="Build this plan again from the same inputs with these batch sizes">Build with these batches{changed.length ? ` (${changed.length})` : ""}</Button>}>
          {table}
        </Part>
      )}
    </>
  );
}
