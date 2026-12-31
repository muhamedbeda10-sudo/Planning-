"use client";

import { useMemo, useState } from "react";
import { PackagePlus, Plus } from "lucide-react";
import { Button, Combobox, Field, Fold, Notice, NumberInput } from "hadi-ui";
import { Code } from "@/components/pages/bits";
import { api, type FreeLine } from "@/lib/api";
import { num } from "@/lib/format";
import { assembliesOf, countValue, lineKey, MAX_QTY, MAX_UNITS, partLine, pickedParts, stockName, stocksOf, unitLines } from "@/lib/freeNest";
import { useApi } from "@/lib/useApi";
import { Picks } from "./Picks";

/** Whole units of a model (every Bodor part of one unit x N), or one part of it with its pieces. */
export function AddParts({ onAdd }: { onAdd: (lines: FreeLine[]) => void }) {
  const models = useApi("free-models", api.freeModels);
  const [model, setModel] = useState<string | null>(null);
  const parts = useApi(model ? `free-parts:${model}` : null, () => api.freeParts(model!));
  const [units, setUnits] = useState<number | null>(1);
  const [pick, setPick] = useState<string | null>(null);
  const [pcs, setPcs] = useState<number | null>(1);
  // what is left out of whole units: everything is on until somebody switches it off, for every model anew
  const [off, setOff] = useState<{ stocks: string[]; assy: string[] }>({ stocks: [], assy: [] });
  const list = useMemo(() => parts.data?.parts ?? [], [parts.data]);
  const options = useMemo(() => list.map((p) => ({ value: lineKey(p), label: `${p.assy} · ${p.part} · ${p.mat} ${p.thk} mm · ${p.size} · ${p.per_unit}/unit` })), [list]);
  const part = list.find((p) => lineKey(p) === pick) ?? list[0];
  const n = countValue(String(units ?? ""), MAX_UNITS), q = countValue(String(pcs ?? ""));
  const taken = pickedParts(list, off.stocks, off.assy), stocks = stocksOf(list), assy = assembliesOf(list);
  return (
    <div className="hd-stack">
      {models.error && <Notice tone="warning" action={<Button onClick={models.reload}>Try again</Button>}>The models could not be read: {models.error}</Notice>}
      {parts.error && <Notice tone="warning" action={<Button onClick={parts.reload}>Try again</Button>}>The parts of {model} could not be read: {parts.error}</Notice>}
      {parts.data && !list.length && <Notice tone="warning">{model} has no laser parts in the library, so there is nothing of it to nest.</Notice>}
      <div className="pg-form">
        <div className="pg-model"><Field label="Model">
          <Combobox label="Model" placeholder={models.data ? "Such as 14002E13M13" : "Reading the models"} value={model} onChange={(m) => { setModel(m); setPick(null); setOff({ stocks: [], assy: [] }); }} options={(models.data ?? []).map((m) => ({ value: m, label: m }))} />
        </Field></div>
        <Field label="Units" error={n === null ? `1 to ${num(MAX_UNITS)}` : undefined}><NumberInput value={units} onChange={setUnits} /></Field>
        <Button icon={<PackagePlus />} disabled={!taken.length || n === null} busy={!!model && parts.loading} onClick={() => onAdd(unitLines(taken, n!))}>Add {n ?? "?"} unit{n === 1 ? "" : "s"}</Button>
        {list.length > 0 && <span className="hd-muted">{taken.length === list.length ? `${list.length} Bodor parts per unit` : `${taken.length} of ${list.length} Bodor parts per unit`}</span>}
      </div>
      {list.length > 0 && (
        <Fold title="More settings: what the units bring">
          <div className="hd-stack">
            <Picks label="Thickness and material" off={off.stocks} onChange={(x) => setOff({ ...off, stocks: x })} items={stocks.map((s) => ({ id: s, text: <Code>{stockName(s)}</Code> }))} />
            {assy.length > 1 && <Picks label="Assemblies" off={off.assy} onChange={(x) => setOff({ ...off, assy: x })} items={assy.map((a) => ({ id: a, text: a }))} />}
            {!taken.length && <span data-tone="warning">Nothing is left to add: switch a thickness or an assembly on.</span>}
          </div>
        </Fold>
      )}
      <div className="pg-form">
        <div className="pg-wide"><Field label="Or one part of it">
          <Combobox label="Part" placeholder="Pick a model first" disabled={!list.length} value={part ? lineKey(part) : null} onChange={setPick} options={options} />
        </Field></div>
        <Field label="Pieces" error={q === null ? `1 to ${num(MAX_QTY)}` : undefined}><NumberInput value={pcs} onChange={setPcs} /></Field>
        <Button icon={<Plus />} disabled={!part || q === null} onClick={() => onAdd([partLine(part!, q!)])}>Add part</Button>
      </div>
    </div>
  );
}
