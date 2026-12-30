"use client";

import { useMemo, useState } from "react";
import { Play } from "lucide-react";
import { Button, Combobox, Field, Fold, Notice, RepeatSection, Section, Select } from "hadi-ui";
import { nestLab, type Overview, type Parts } from "@/lib/nestLab";
import { byStock, sharedSizes, STRATEGIES, strategyTitle, trials, whole } from "@/lib/nestLabCalc";
import { Code, NumberField } from "../bits";
import { errorText, Picks } from "./parts";

const MOST = 6;    // core/nest_lab.py MAX_TRIALS
const int = (n: number, most: number) => whole(String(n), 1, most);

/** The settings of a trial. Several ways of nesting at once make one trial each, to be compared. */
export function TrialForm({ o, parts, onParts, onStarted }: { o: Overview; parts: Parts; onParts: () => void; onStarted: () => void }) {
  const [units, setUnits] = useState(30);
  const [ways, setWays] = useState<string[]>(["operator", "hybrid"].filter((w) => o.strategies.some((s) => s.name === w)));
  const [stocks, setStocks] = useState<string[] | null>(null);
  const [assemblies, setAssemblies] = useState<string[] | null>(null);
  const [sheet, setSheet] = useState("");
  const [kit, setKit] = useState(NaN);                       // empty = searched
  const [seconds, setSeconds] = useState(10);
  const [later, setLater] = useState<{ model: string; units: number }[]>([]);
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

  const n = int(units, o.most_units), secs = int(seconds, o.most_seconds);
  const chosen = o.strategies.filter((s) => ways.includes(s.name));
  const kits = chosen.some((s) => s.kit), k = kits && !Number.isNaN(kit) ? int(kit, o.most_units) : null;
  const pulls = chosen.some((s) => s.pull), rows = pulls ? later : [];
  const waiting = parts.waiting_for_a_person;

  const wrong = n === null ? `Units: a whole number from 1 to ${o.most_units}`
    : !ways.length ? "Pick at least one way of nesting"
    : ways.length > MOST ? `At most ${MOST} trials at once`
    : !onStocks.length ? "Pick at least one thickness"
    : !onAssy.length ? "Pick at least one assembly"
    : kits && !Number.isNaN(kit) && k === null ? "Units in a kit: a whole number, or empty to have it searched"
    : secs === null ? `Search time: 1 to ${o.most_seconds} seconds`
    : rows.some((l) => !l.model || int(l.units, o.most_units) === null) ? "Later units: pick the model and write how many units"
    : null;

  const go = async () => {
    if (wrong || n === null || busy) return;
    setBusy(true); setError(null);
    try {
      await nestLab.start(trials({
        model: parts.model, units: n, strategies: ways, stocks: onStocks.length === allStocks.length ? [] : onStocks, assemblies: onAssy.length === allAssy.length ? [] : onAssy,
        sheet: sizes.includes(sheet) ? sheet : "", kit: k, seconds: secs, later: rows, kinds: o.strategies,
      }));
      onStarted();
    } catch (e) { setError(errorText(e)); }
    setBusy(false);
  };

  return (
    <Section title="New trial" note="One trial for each way of nesting">
      <form className="hd-stack" onSubmit={(e) => { e.preventDefault(); void go(); }}>
        {waiting.length > 0 && (
          <Notice tone="warning" action={<Button onClick={onParts}>Decide now</Button>}>
            {waiting.length} part{waiting.length > 1 ? "s" : ""} of this model {waiting.length > 1 ? "are" : "is"} not sure in the library. A trial starts after somebody decides.
          </Notice>
        )}
        <div className="pg-form">
          <NumberField label="Units" value={units} onChange={setUnits} />
          <Picks label="Way of nesting" on={ways} onChange={setWays} items={o.strategies.map((s) => ({ id: s.name, text: strategyTitle(s.name), title: STRATEGIES[s.name]?.hint }))} />
        </div>
        {chosen.length > 0 && <ul className="pg-list">{chosen.map((s) => <li key={s.name}><b>{strategyTitle(s.name)}:</b> {STRATEGIES[s.name]?.hint}</li>)}</ul>}
        <div className="pg-form">
          <Picks label="Thickness and material" on={onStocks} onChange={setStocks}
            items={allStocks.map((s) => ({ id: s, text: <Code>{s}{bare.includes(s) ? " (no sheet size)" : ""}</Code>, title: bare.includes(s) ? "Add a sheet size for it under Parts and sheets" : o.sheets[s].join(", ") }))} />
          {allAssy.length > 1 && <Picks label="Assemblies" on={onAssy} onChange={setAssemblies} items={allAssy.map((a) => ({ id: a, text: a }))} />}
        </div>
        <Fold title="More settings">
          <div className="hd-stack">
            <div className="pg-form" data-fields>
              <Field label="Sheet size"><Select value={sizes.includes(sheet) ? sheet : ""} onChange={(e) => setSheet(e.target.value)} options={[{ value: "", label: "The usual one of each thickness" }, ...sizes.map((s) => ({ value: s, label: s }))]} /></Field>
              {kits && <NumberField label="Units in a kit" value={kit} onChange={setKit} hint="Empty: the best kit is searched. Full hybrid has no kit" />}
              <NumberField label="Search time of a layout" unit="s" value={seconds} onChange={setSeconds} />
            </div>
            {pulls && (
              <RepeatSection title="Later units that may fill free room, the next ones first" addLabel="Add later units" max={3} items={later} onChange={setLater} make={() => ({ model: parts.model, units })}>
                {(l, put, i) => (
                  <>
                    <Field label={`Later model ${i + 1}`}><Combobox label={`Later model ${i + 1}`} placeholder="Pick a model" value={l.model || null} onChange={(m) => put({ ...l, model: m ?? "" })} options={o.models.map((m) => ({ value: m, label: m }))} /></Field>
                    <NumberField label="Units" value={l.units} onChange={(u) => put({ ...l, units: u })} />
                  </>
                )}
              </RepeatSection>
            )}
          </div>
        </Fold>
        {error && <Notice tone="danger"><Code>{error}</Code></Notice>}
        <div className="hd-row">
          <Button type="submit" variant="main" icon={<Play />} busy={busy} disabled={!!wrong || waiting.length > 0}>{ways.length > 1 ? `Start ${ways.length} trials` : "Start the trial"}</Button>
          {wrong ? <span role="status" data-tone="warning">{wrong}</span> : <span className="hd-muted">They run one after the other. The plan, the library and the machines are not touched.</span>}
        </div>
      </form>
    </Section>
  );
}
