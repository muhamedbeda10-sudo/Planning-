"use client";

import { useState } from "react";
import { GitCompareArrows } from "lucide-react";
import { Button, Notice } from "hadi-ui";
import { api, type CompareKpis, type CompareStartBody, type CompareStatus, type NestTotals, type PlanMethod } from "@/lib/api";
import { num } from "@/lib/format";
import { COMPARE_METHODS } from "@/lib/planInputs";
import { bestOf } from "@/lib/tables";
import { usePoll } from "@/lib/useApi";
import { useToast } from "@/components/Toast";
import { Best, Drawer } from "../bits";

const MEASURES: { label: string; get: (k: CompareKpis | undefined, n: NestTotals | null | undefined) => number | null | undefined; better: "more" | "less"; digits?: number }[] = [
  { label: "Days", get: (k) => k?.days, better: "less" },
  { label: "Complete sets a day", get: (k) => k?.complete_sets_per_day, better: "more", digits: 1 },
  { label: "Late units", get: (k) => k?.late_units, better: "less" },
  { label: "Sheets, rough nesting", get: (_, n) => n?.sheets, better: "less" },
  { label: "Scrap %", get: (_, n) => n?.scrap_pct, better: "less", digits: 1 },
  { label: "Programs", get: (_, n) => n?.programs, better: "less" },
];

/** Compare the methods (Beda 03-12, D080-D081; ADR 0073): the same demand planned once per plan method (in parallel, scheduler
 *  only; ADR 0067, with the sheets a day typed under More), each with the fast rough nesting of its plan (the one way to nest).
 *  Sheets are the rectangle preview before the true-shape nesting. Its window and its result stay while it is closed: it is
 *  called where the page is never taken away. */
export function useCompare({ bodyOf, blocked, value, onPick }: {
  /** What would be compared now, with or without the orders picked for By sheets a day. */ bodyOf: ((picks: boolean) => CompareStartBody) | null;
  blocked: string | null; value: PlanMethod; onPick: (m: PlanMethod) => void;
}) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [st, setSt] = useState<CompareStatus | null>(null);
  const [of, setOf] = useState({ key: "", picks: false });        // the inputs they were compared for; the picks count once they were sent
  const [starting, setStarting] = useState(false);
  const running = !!st?.running;
  usePoll(() => { if (st?.compare_id) api.compareStatus(st.compare_id).then(setSt, () => undefined); }, 3000, running);
  const start = async () => {
    if (!bodyOf) return;
    setStarting(true);
    const picks = value === "fit_nesting", body = bodyOf(picks);
    try { const r = await api.compareStart(body); setOf({ key: JSON.stringify(body), picks }); setSt(await api.compareStatus(r.compare_id)); }
    catch (e) { toast((e as Error).message, true); }
    setStarting(false);
  };
  // using one of the methods changes no input: a comparison made with the picks stays true under the other method
  const changed = of.key !== (bodyOf ? JSON.stringify(bodyOf(of.picks || value === "fit_nesting")) : "");
  const rows = COMPARE_METHODS.flatMap((m) => { const r = st?.rows.find((x) => (x.plan_method ?? x.objective) === m.id); return r ? [{ ...m, r }] : []; });
  const button = (
    <Button icon={<GitCompareArrows />} onClick={() => setOpen(true)} title="Plans the same demand once per plan method, in parallel, each with the rough nesting of its plan">
      {starting || running ? "Comparing, see how far" : rows.length ? "See the comparison" : "Compare the methods"}
    </Button>
  );
  const drawer = (
    <Drawer open={open} onClose={() => setOpen(false)} title="The methods compared">
      <div className="hd-row">
        <Button variant={rows.length && !changed ? undefined : "main"} busy={starting || running} disabled={!bodyOf || !!blocked} onClick={start}>{running ? "Comparing" : rows.length ? "Compare again" : "Compare the methods"}</Button>
        <span className="hd-muted">{blocked ?? "1 to 3 minutes. It builds no plan and changes no input."}</span>
      </div>
      {rows.length > 0 && (
        <>
          {!running && changed && <Notice tone="warning">The inputs have changed since: compare again.</Notice>}
          <table className="pg-cmp" /* hadi-ok: measures down and plans across, six rows at most: no records to sort */>
            <caption className="hd-sr">Plan methods compared</caption>
            <thead><tr><td />{rows.map((m) => <th key={m.id} scope="col">{m.title}</th>)}</tr></thead>
            <tbody>
              {MEASURES.map((c) => {
                const vals = rows.map((m) => ({ m, v: c.get(m.r.kpis, m.r.nest) })), best = bestOf(vals, (x) => x.v, c.better);
                return (
                  <tr key={c.label}>
                    <th scope="row">{c.label}</th>
                    {vals.map((x) => <td key={x.m.id}>{typeof x.v !== "number" ? (x.m.r.running ? "…" : "—") : best.has(x) ? <Best>{num(x.v, c.digits ?? 0)}</Best> : num(x.v, c.digits ?? 0)}</td>)}
                  </tr>
                );
              })}
            </tbody>
            <tfoot><tr><td />{rows.map(({ id, title, r }) => <td key={id}>{r.error ? <span data-tone="danger">Failed</span> : <Button aria-pressed={value === id} disabled={value === id} onClick={() => onPick(id)} aria-label={`Use ${title}`}>{value === id ? "In use" : "Use"}</Button>}</td>)}</tr></tfoot>
          </table>
          {rows.filter(({ r }) => r.error).map(({ id, title, r }) => <Notice key={id} tone="danger"><b>{title} failed.</b> <span className="pg-log" dir="ltr">{r.error}</span></Notice>)}
          {!running && <p className="hd-note">A tick marks the better figure. The sheets are rough rectangles; the true-shape nest is typically about 5% fewer.</p>}
        </>
      )}
    </Drawer>
  );
  return { button, drawer };
}
