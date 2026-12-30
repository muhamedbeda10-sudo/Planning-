"use client";

import { useState } from "react";
import { GitCompareArrows } from "lucide-react";
import { Button, Fold, Notice, RadioGroup, Section, Select, Field } from "hadi-ui";
import { api, type BuildDays, type CompareKpis, type CompareStartBody, type CompareStatus, type FitSettings, type NestTotals, type PlanMethod } from "@/lib/api";
import { num } from "@/lib/format";
import { buildDaysValid, COMPARE_METHODS, FIT_CHANGE, FIT_SHEETS, fitChangeValid, fitSheetsValid, PICK_METHODS } from "@/lib/planInputs";
import { usePoll } from "@/lib/useApi";
import { useToast } from "@/components/Toast";
import { NumberField } from "../bits";

const DAYS = [
  { value: "week", label: "The whole week (default)" },
  { value: "first", label: "The first days only" },
  { value: "all", label: "The whole quantity, past the week too" },
];

/** The plan method with its settings, the days to build (D082), and the methods compared. Hard rules for every method: 30 of each
 *  assembly a day, TN + TC of one MO on the same day, one week; the automatic methods also keep due dates and backlog first, the
 *  manual method (D190) only warns about late units and backlog cut after newer units. */
export function Method({ value, onChange, fit, onFit, days, onDays, compare, blocked }: {
  value: PlanMethod; onChange: (m: PlanMethod) => void; fit: FitSettings; onFit: (f: FitSettings) => void; days: BuildDays; onDays: (d: BuildDays) => void;
  /** What would be compared now, with or without the orders picked for Fit the nesting. */ compare: ((picks: boolean) => CompareStartBody) | null; blocked: string | null;
}) {
  // the days to build: the schedule is always made for the whole demand, so a shorter build has the same days and units; what it leaves out stays open demand
  const mode = days.mode === "dates" ? "week" : days.mode;
  return (
    <Section title="Plan method">
      <div className="hd-stack">
        <RadioGroup label="Plan method" value={value} onChange={(m) => onChange(m as PlanMethod)} options={PICK_METHODS.map((m) => ({ value: m.id, label: m.title, hint: m.hint }))} />
        <Fold title="What every method keeps">
          <p>30 of each assembly a day, nothing after its due day, TN and TC of one MO on the same day, one week, backlog first. Fit the nesting is the one exception: it cuts later units ahead over the 30, and its sheets a day can move a set later. The plan lists both.</p>
        </Fold>
        {value === "fit_nesting" && (
          <div className="pg-two-fields">
            <NumberField label="Sheets a day" value={fit.sheets_per_day} onChange={(v) => onFit({ ...fit, sheets_per_day: v })} hint="Net. About 90 are really cut on the two lasers."
              error={!fitSheetsValid(fit) && `A whole number, ${FIT_SHEETS[0]} to ${FIT_SHEETS[1]}`} />
            <NumberField label="Program change" unit="min" value={fit.change_min} onChange={(v) => onFit({ ...fit, change_min: v })} hint="Shown as time per day. It limits nothing."
              error={!fitChangeValid(fit) && `${FIT_CHANGE[0]} to ${FIT_CHANGE[1]} minutes`} />
          </div>
        )}
        <Compare bodyOf={compare} blocked={blocked} value={value} onPick={onChange} />
        <div className="pg-two-fields">
          <Field label="Days to build"><Select value={mode} onChange={(e) => onDays(e.target.value === "first" ? { mode: "first", n: 1 } : { mode: e.target.value as "week" | "all" })} options={DAYS} /></Field>
          {days.mode === "first" && <NumberField label="How many days" value={days.n} onChange={(n) => onDays({ mode: "first", n })} hint="The rest stays open demand" error={!buildDaysValid(days) && "A whole number, 1 to 31"} />}
        </div>
      </div>
    </Section>
  );
}

const MEASURES: { label: string; get: (k: CompareKpis | undefined, n: NestTotals | null | undefined) => number | null | undefined; better: "low" | "high"; digits?: number }[] = [
  { label: "Days", get: (k) => k?.days, better: "low" },
  { label: "Complete sets a day", get: (k) => k?.complete_sets_per_day, better: "high", digits: 1 },
  { label: "Late units", get: (k) => k?.late_units, better: "low" },
  { label: "Sheets, rough nesting", get: (_, n) => n?.sheets, better: "low" },
  { label: "Scrap %", get: (_, n) => n?.scrap_pct, better: "low", digits: 1 },
  { label: "Programs", get: (_, n) => n?.programs, better: "low" },
];

/** Compare the methods (Beda 03-12, D080-D081; ADR 0073): the same demand planned once per plan method (in parallel, scheduler only;
 *  Batch by model and Fit the nesting, ADR 0067, with the sheets a day typed on this page), each with the fast rough nesting
 *  of its plan (the one way to nest). Sheets are the rectangle preview before the true-shape nesting. */
function Compare({ bodyOf, blocked, value, onPick }: { bodyOf: ((picks: boolean) => CompareStartBody) | null; blocked: string | null; value: PlanMethod; onPick: (m: PlanMethod) => void }) {
  const toast = useToast();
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
  return (
    <>
      <div className="hd-row">
        <Button icon={<GitCompareArrows />} busy={starting || running} disabled={!bodyOf || !!blocked} onClick={start} title="Plans the same demand once per plan method, in parallel, each with the rough nesting of its plan">{running ? "Comparing" : "Compare the methods"}</Button>
        <span className="hd-muted">{blocked ?? (rows.length ? "" : "1 to 3 minutes")}</span>
      </div>
      {rows.length > 0 && (
        <>
          {!running && changed && <Notice tone="warning">The inputs have changed since: compare again.</Notice>}
          <table className="pg-cmp">
            <caption className="hd-sr">Plan methods compared</caption>
            <thead><tr><td />{rows.map((m) => <th key={m.id} scope="col">{m.title}</th>)}</tr></thead>
            <tbody>
              {MEASURES.map((c) => {
                const vals = rows.map(({ r }) => c.get(r.kpis, r.nest)), known = vals.filter((v): v is number => typeof v === "number");
                const best = known.length < 2 ? null : c.better === "low" ? Math.min(...known) : Math.max(...known);
                return (
                  <tr key={c.label}>
                    <th scope="row">{c.label}</th>
                    {vals.map((v, i) => <td key={rows[i].id}>{typeof v !== "number" ? (rows[i].r.running ? "…" : "—") : best !== null && Math.abs(v - best) < 1e-9 ? <b data-tone="success">{num(v, c.digits ?? 0)}</b> : num(v, c.digits ?? 0)}</td>)}
                  </tr>
                );
              })}
            </tbody>
            <tfoot><tr><td />{rows.map(({ id, title, r }) => <td key={id}>{r.error ? <span data-tone="danger">Failed</span> : <Button aria-pressed={value === id} disabled={value === id} onClick={() => onPick(id)} aria-label={`Use ${title}`}>{value === id ? "In use" : "Use"}</Button>}</td>)}</tr></tfoot>
          </table>
          {rows.filter(({ r }) => r.error).map(({ id, title, r }) => <Notice key={id} tone="danger"><b>{title} failed.</b> <span className="pg-log" dir="ltr">{r.error}</span></Notice>)}
          {!running && <p className="hd-note">The better figure is green. The sheets are rough rectangles; the true-shape nest is typically about 5% fewer.</p>}
        </>
      )}
    </>
  );
}
