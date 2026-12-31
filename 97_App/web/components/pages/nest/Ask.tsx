"use client";

import { useMemo, useState } from "react";
import { Plus, X } from "lucide-react";
import { Button, Checkbox, Combobox, Field, Fold, IconButton, MultiSelect, NumberInput, Segmented } from "hadi-ui";
import type { FreeLine, FreeWish } from "@/lib/api";
import { countValue, FIRST_NAME, MIXES, putFirst, stockKey, stockName, stockOf, stocksOf, wishText, type Asked, type Edges } from "@/lib/freeNest";

/** Whether orders share a sheet, what matters first, and the sheet's edge: the usual one unless another is asked for this nest. */
export function Ask({ asked, edges, several, onChange }: { asked: Asked; edges: Edges; /** more than one order, or an order and loose parts */ several: boolean; onChange: (a: Asked) => void }) {
  return (
    <div className="pg-form">
      {several && (
        <div className="pg-asked" role="group" aria-label="Orders on one sheet">
          <span className="hd-label" aria-hidden>Orders on one sheet</span>
          <Segmented label="Orders on one sheet" value={asked.mix} options={MIXES} onChange={(v) => onChange({ ...asked, mix: v as Asked["mix"] })} />
        </div>
      )}
      <div className="pg-asked pg-picks" role="group" aria-label="What matters first">
        <span className="hd-label" aria-hidden>What matters first (press one to put it first)</span>
        <div>{asked.first.map((f, i) => <button key={f} type="button" aria-pressed={i === 0} aria-label={`${FIRST_NAME[f]}, number ${i + 1}`} onClick={() => onChange({ ...asked, first: putFirst(asked.first, f) })}><b>{i + 1}</b> {FIRST_NAME[f]}</button>)}</div>
      </div>
      <div className="pg-asked" role="group" aria-label="Free at the sheet's edge">
        <span className="hd-label" aria-hidden>Free at the sheet&apos;s edge</span>
        <Segmented label="Free at the sheet's edge" value={asked.edge ?? "usual"} options={[{ value: "usual", label: `${edges.usual} mm (usual)` }, { value: "least", label: `${edges.least} mm` }, { value: "both", label: "Try both" }]}
          onChange={(v) => onChange({ ...asked, edge: v === "usual" ? undefined : v as Asked["edge"] })} />
      </div>
      {several && <Checkbox label="Try the other two ways of mixing too, each a trial of its own" checked={!!asked.ways} onChange={(e) => onChange({ ...asked, ways: e.target.checked })} />}
    </div>
  );
}

type Kind = FreeWish["want"];
const KINDS: { value: Kind; label: string }[] = [{ value: "alone", label: "A part alone" }, { value: "together", label: "Parts together" }, { value: "per_sheet", label: "Units a sheet" }, { value: "clean_end", label: "Leave a clean end" }];

/** Wishes on parts; the result says what each one costs in sheets. */
export function Wishes({ lines, wishes, onChange }: { lines: FreeLine[]; wishes: FreeWish[]; onChange: (w: FreeWish[]) => void }) {
  const [kind, setKind] = useState<Kind>("alone"), [picked, setPicked] = useState<string[]>([]), [stock, setStock] = useState<string | null>(null), [model, setModel] = useState<string | null>(null);
  const [n, setN] = useState<number | null>(1), [mm, setMm] = useState<number | null>(1000);
  const parts = useMemo(() => new Map(lines.map((l) => [[l.model, l.assy, l.part, stockKey(l)].join("|"), l])), [lines]);
  const options = [...parts].map(([value, l]) => ({ value, label: `${l.model} · ${l.assy} · ${l.part} · ${stockName(stockKey(l))}` }));
  const models = [...new Set(lines.filter((l) => l.units).map((l) => l.model))], ofModel = kind === "per_sheet" ? lines.filter((l) => l.model === (model ?? models[0])) : lines;
  const stocks = stocksOf(ofModel), at = stock && stocks.includes(stock) ? stock : stocks[0], chosen = picked.filter((k) => parts.has(k));
  const units = countValue(String(n ?? ""), 100), left = mm !== null && mm >= 100 && mm <= 6000 && Number.isInteger(mm) ? mm : null;
  const wish = ((): FreeWish | null => {
    if (kind === "alone" || kind === "together") return chosen.length > (kind === "together" ? 1 : 0) ? { want: kind, parts: chosen.map((k) => { const l = parts.get(k)!; return { model: l.model, assy: l.assy, part: l.part, thk: l.thk, mat: l.mat }; }) } : null;
    if (!at) return null;
    if (kind === "per_sheet") return units && models.length ? { want: kind, model: model ?? models[0], ...stockOf(at), n: units } : null;
    return left ? { want: kind, ...stockOf(at), n: left } : null;
  })();
  return (
    <Fold title={`Wishes on parts${wishes.length ? ` (${wishes.length})` : ""}`} open={wishes.length > 0}>
      <div className="hd-stack">
        {wishes.length > 0 && <ul className="pg-picked">{wishes.map((w, i) => <li key={`${i}:${wishText(w)}`}><span className="hd-grow">{wishText(w)}</span><IconButton icon={<X />} label={`Remove: ${wishText(w)}`} onClick={() => onChange(wishes.filter((x) => x !== w))} /></li>)}</ul>}
        <div className="pg-form">
          <Segmented label="Wish" value={kind} options={KINDS} onChange={(v) => { setKind(v as Kind); setPicked([]); }} />
        </div>
        <div className="pg-form">
          {kind === "alone" && <div className="pg-wide"><Field label="Part"><Combobox label="Part" placeholder="Pick a part" value={chosen[0] ?? null} onChange={(v) => setPicked(v ? [v] : [])} options={options} /></Field></div>}
          {kind === "together" && <div className="pg-wide"><Field label="Parts"><MultiSelect look="field" label="Parts" value={chosen} onChange={setPicked} options={options} /></Field></div>}
          {kind === "per_sheet" && <div className="pg-model"><Field label="Model"><Combobox label="Model" placeholder="Pick a model" value={model ?? models[0] ?? null} onChange={setModel} options={models.map((m) => ({ value: m, label: m }))} /></Field></div>}
          {(kind === "per_sheet" || kind === "clean_end") && <div className="pg-model"><Field label="Thickness"><Combobox label="Thickness" placeholder="Pick one" value={at ?? null} onChange={setStock} options={stocks.map((s) => ({ value: s, label: stockName(s) }))} /></Field></div>}
          {kind === "per_sheet" && <Field label="Units" error={units ? undefined : "1 to 100"}><NumberInput value={n} onChange={setN} /></Field>}
          {kind === "clean_end" && <Field label="Length (mm)" error={left ? undefined : "100 to 6000"}><NumberInput value={mm} onChange={setMm} /></Field>}
          <Button icon={<Plus />} disabled={!wish} onClick={() => { if (wish) { onChange([...wishes, wish]); setPicked([]); } }}>Add the wish</Button>
        </div>
      </div>
    </Fold>
  );
}
