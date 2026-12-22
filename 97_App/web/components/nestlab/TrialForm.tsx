"use client";

import { useMemo, useState } from "react";
import { FlaskConical, Play, Plus, X } from "lucide-react";
import { Alert, Ltr, SectionCard } from "@/components/primitives";
import { nestLab, type Overview, type Parts } from "@/lib/nestLab";
import { byStock, sharedSizes, STRATEGIES, strategyTitle, trials, whole } from "@/lib/nestLabCalc";
import { Chips, errorText, Labeled, toggled } from "@/components/nestlab/parts";

const MOST = 6;    // core/nest_lab.py MAX_TRIALS

/** The settings of a trial. Several ways of nesting at once make one trial each, to be compared. */
export function TrialForm({ o, parts, onParts, onStarted }: { o: Overview; parts: Parts; onParts: () => void; onStarted: (ids: string[]) => void }) {
  const [units, setUnits] = useState("30");
  const [ways, setWays] = useState<string[]>(["operator", "hybrid"].filter((w) => o.strategies.some((s) => s.name === w)));
  const [stocks, setStocks] = useState<string[] | null>(null);
  const [assemblies, setAssemblies] = useState<string[] | null>(null);
  const [more, setMore] = useState(false);
  const [sheet, setSheet] = useState("");
  const [kit, setKit] = useState("");
  const [seconds, setSeconds] = useState("10");
  const [later, setLater] = useState<{ model: string; units: string }[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const made = useMemo(() => parts.parts.filter((p) => p.decided !== "left out" && p.size), [parts]);
  const allAssy = useMemo(() => [...new Set(made.flatMap((p) => (p.assembly ? p.assembly.split(", ") : [])))].sort(), [made]);
  const onAssy = assemblies ?? allAssy;
  // the thicknesses the chosen assemblies have: the server refuses one that none of their parts has
  const allStocks = [...new Set(made.filter((p) => onAssy.length === allAssy.length || p.assembly?.split(", ").some((a) => onAssy.includes(a))).flatMap((p) => (p.stock ? [p.stock] : [])))].sort(byStock);
  const bare = allStocks.filter((s) => !o.sheets[s]?.length);
  const onStocks = stocks ? stocks.filter((s) => allStocks.includes(s)) : allStocks.filter((s) => !bare.includes(s));
  const sizes = sharedSizes(onStocks, o.sheets);

  const n = whole(units, 1, o.most_units);
  const kits = ways.some((w) => o.strategies.find((s) => s.name === w)?.kit);
  const k = kits && kit.trim() ? whole(kit, 1, o.most_units) : null;
  const secs = whole(seconds, 1, o.most_seconds);
  const pulls = ways.some((w) => o.strategies.find((s) => s.name === w)?.pull);
  const rows = pulls ? later : [];
  const waiting = parts.waiting_for_a_person;

  const wrong = n === null ? `Units: a whole number from 1 to ${o.most_units}`
    : !ways.length ? "Pick at least one way of nesting"
    : ways.length > MOST ? `At most ${MOST} trials at once`
    : !onStocks.length ? "Pick at least one thickness"
    : !onAssy.length ? "Pick at least one assembly"
    : kits && kit.trim() && k === null ? "Units in a kit: a whole number, or empty to have it searched"
    : secs === null ? `Search time: 1 to ${o.most_seconds} seconds`
    : rows.some((l) => !l.model || whole(l.units, 1, o.most_units) === null) ? "Later units: pick the model and write how many units"
    : null;

  const go = async () => {
    if (wrong || n === null || busy) return;
    setBusy(true); setError(null);
    try {
      const { ids } = await nestLab.start(trials({
        model: parts.model, units: n, strategies: ways, stocks: onStocks.length === allStocks.length ? [] : onStocks, assemblies: onAssy.length === allAssy.length ? [] : onAssy,
        sheet: sizes.includes(sheet) ? sheet : "", kit: k, seconds: secs, later: rows.map((l) => ({ model: l.model, units: Number(l.units) })), kinds: o.strategies,
      }));
      onStarted(ids);
    } catch (e) { setError(errorText(e)); }
    setBusy(false);
  };

  return (
    <SectionCard icon={FlaskConical} title="New trial" description="One trial for each way of nesting">
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); void go(); }}>
        {waiting.length > 0 && (
          <Alert tone="warn">
            <div className="flex flex-wrap items-center gap-2">
              <span>{waiting.length} part{waiting.length > 1 ? "s" : ""} of this model {waiting.length > 1 ? "are" : "is"} not sure in the library. A trial starts after somebody decides.</span>
              <button type="button" className="btn btn-secondary btn-sm" onClick={onParts}>Decide now</button>
            </div>
          </Alert>
        )}
        <div className="flex flex-wrap items-end gap-x-4 gap-y-3">
          <Labeled label="Units">
            <input type="number" className="ctl w-24" min={1} max={o.most_units} value={units} aria-invalid={n === null} onChange={(e) => setUnits(e.target.value)} />
          </Labeled>
          <Chips label="Way of nesting" items={o.strategies.map((s) => ({ id: s.name, text: strategyTitle(s.name), title: STRATEGIES[s.name]?.hint }))} on={ways} onToggle={(w) => setWays(toggled(ways, w))} />
        </div>
        <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
          <Chips label="Thickness and material" on={onStocks} onToggle={(s) => setStocks(toggled(onStocks, s))}
            items={allStocks.map((s) => ({ id: s, text: <Ltr>{s}{bare.includes(s) ? " (no sheet size)" : ""}</Ltr>, title: bare.includes(s) ? "Add a sheet size for it under Parts and sheets" : o.sheets[s].join(", ") }))} />
          {allAssy.length > 1 && <Chips label="Assemblies" on={onAssy} onToggle={(a) => setAssemblies(toggled(onAssy, a))} items={allAssy.map((a) => ({ id: a, text: <Ltr>{a}</Ltr> }))} />}
        </div>

        <button type="button" className="btn btn-ghost btn-sm" aria-expanded={more} onClick={() => setMore(!more)}>{more ? "Fewer settings" : "More settings"}</button>
        {more && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-end gap-x-4 gap-y-3">
              <Labeled label="Sheet size">
                <select className="ctl" value={sizes.includes(sheet) ? sheet : ""} onChange={(e) => setSheet(e.target.value)}>
                  <option value="">The usual one of each thickness</option>
                  {sizes.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
              </Labeled>
              {kits && (
                <Labeled label="Units in a kit" hint="Empty: the best kit is searched. Not for Full hybrid, which has no kit">
                  <input type="number" className="ctl w-28" min={1} placeholder="Searched" value={kit} onChange={(e) => setKit(e.target.value)} />
                </Labeled>
              )}
              <Labeled label="Search time (seconds a layout)">
                <input type="number" className="ctl w-28" min={1} max={o.most_seconds} value={seconds} onChange={(e) => setSeconds(e.target.value)} />
              </Labeled>
            </div>
            {pulls && (
              <div>
                <div className="filter-label mb-1">Later units that may fill free room, the next ones first</div>
                <div className="space-y-1.5">
                  {later.map((l, i) => (
                    <div key={i} className="flex flex-wrap items-center gap-2">
                      <select className="ctl" aria-label={`Later model ${i + 1}`} value={l.model} onChange={(e) => setLater(later.map((x, j) => (j === i ? { ...x, model: e.target.value } : x)))}>
                        <option value="">Pick a model</option>
                        {o.models.map((m) => <option key={m} value={m}>{m}</option>)}
                      </select>
                      <input type="number" className="ctl w-24" aria-label={`Units of later model ${i + 1}`} min={1} max={o.most_units} value={l.units} onChange={(e) => setLater(later.map((x, j) => (j === i ? { ...x, units: e.target.value } : x)))} />
                      <span className="text-sm text-muted">units</span>
                      <button type="button" className="icon-btn" aria-label={`Remove later model ${i + 1}`} onClick={() => setLater(later.filter((_, j) => j !== i))}><X size={14} aria-hidden /></button>
                    </div>
                  ))}
                  {later.length < 3 && <button type="button" className="btn btn-secondary btn-sm" onClick={() => setLater([...later, { model: parts.model, units: units }])}><Plus size={13} aria-hidden />Add later units</button>}
                </div>
              </div>
            )}
          </div>
        )}

        {error && <Alert tone="bad"><Ltr>{error}</Ltr></Alert>}
        <div className="flex flex-wrap items-center gap-3">
          <button type="submit" className="btn btn-primary" disabled={!!wrong || busy || waiting.length > 0}>
            <Play size={15} aria-hidden />{busy ? "Starting…" : ways.length > 1 ? `Start ${ways.length} trials` : "Start the trial"}
          </button>
          <span className={`text-sm ${wrong ? "text-warn-fg" : "text-muted"}`} role={wrong ? "status" : undefined}>{wrong ?? "They run one after the other. The plan, the library and the machines are not touched."}</span>
        </div>
      </form>
    </SectionCard>
  );
}
