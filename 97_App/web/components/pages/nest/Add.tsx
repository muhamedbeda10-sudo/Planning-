"use client";

import { useMemo, useState, type ReactNode } from "react";
import { PackagePlus, Plus } from "lucide-react";
import { Button, Checkbox, Combobox, Field, Fold, Notice, NumberInput } from "hadi-ui";
import { Code } from "@/components/pages/bits";
import { api, projects, type FreeLine, type FreeOrder } from "@/lib/api";
import { num } from "@/lib/format";
import { assembliesOf, countValue, lineKey, MAX_QTY, MAX_UNITS, partLine, pickedParts, stockName, stocksOf, unitLines, withDraft } from "@/lib/freeNest";
import { useApi } from "@/lib/useApi";
import { DraftNotice } from "./Draft";
import { Picks } from "./Picks";

/** Whole units of a model, which go in as an order, or one part of it with its pieces. Units of which a thickness was left out, or of
 *  a drawing that nobody confirmed, are no order: their parts go in as lines. `end` stands beside the press. */
export function AddParts({ onAdd, onOrder, again, end }: { onAdd: (lines: FreeLine[]) => void; onOrder: (o: FreeOrder) => void; /** another number: the parts are read again */ again: number; end?: ReactNode }) {
  const models = useApi("free-models", api.freeModels);
  const [model, setModel] = useState<string | null>(null);
  // a drawing that waits for its yes can be laid as it stands (R23): asked for a model that has other data, the only way for one that has none
  const drawn = useApi("projects", projects.list), waits = drawn.data?.projects.find((p) => p.model === model && !p.latest.confirmed);
  const [asDrawn, setAsDrawn] = useState(false);
  const known = !!model && !!models.data?.includes(model), draft = !!waits && (asDrawn || !known);
  const parts = useApi(model && models.data && (drawn.data || drawn.error) ? `free-parts:${model}:${draft}${draft ? `:${again}` : ""}` : null, () => api.freeParts(model!, draft));
  const give = (more: FreeLine[]) => onAdd(parts.data?.draft ? withDraft(more, { [model!]: parts.data.draft.sign }) : more);
  const names = useMemo(() => [...new Set([...(models.data ?? []), ...(drawn.data?.projects ?? []).filter((p) => !p.latest.confirmed).map((p) => p.model)])].sort(), [models.data, drawn.data]);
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
  const addUnits = () => {
    if (parts.data?.draft || off.stocks.length) return give(unitLines(taken, n!));
    onOrder({ model: model!, units: off.assy.length ? Object.fromEntries(assy.filter((a) => !off.assy.includes(a)).map((a) => [a, n!])) : n!, role: "whole" });
  };
  return (
    <div className="hd-stack">
      {models.error && <Notice tone="warning" action={<Button onClick={models.reload}>Try again</Button>}>The models could not be read: {models.error}</Notice>}
      {parts.error && <Notice tone="warning" action={<Button onClick={parts.reload}>Try again</Button>}>The parts of {model} could not be read: {parts.error}</Notice>}
      {parts.data && !list.length && <Notice tone="warning">{model} has no laser parts in the library, so there is nothing of it to nest.</Notice>}
      <div className="pg-form">
        <div className="pg-model"><Field label="Model">
          <Combobox label="Model" placeholder={models.data ? "Such as 14002E13M13" : "Reading the models"} value={model} onChange={(m) => { setModel(m); setPick(null); setAsDrawn(false); setOff({ stocks: [], assy: [] }); }} options={names.map((m) => ({ value: m, label: m }))} />
        </Field></div>
        <Field label="Units" error={n === null ? `1 to ${num(MAX_UNITS)}` : undefined}><NumberInput value={units} onChange={setUnits} /></Field>
        <Button icon={<PackagePlus />} disabled={!taken.length || n === null} busy={!!model && parts.loading} onClick={addUnits}>Add {n ?? "?"} unit{n === 1 ? "" : "s"}</Button>
        {end}
        {list.length > 0 && <span className="hd-muted">{taken.length === list.length ? `${list.length} Bodor part${list.length === 1 ? "" : "s"} per unit` : `${taken.length} of ${list.length} Bodor parts per unit`}</span>}
      </div>
      {waits && known && <Checkbox label={`From its new drawing, version ${waits.latest.version}, not confirmed`} checked={asDrawn} onChange={(e) => { setAsDrawn(e.target.checked); setPick(null); }} />}
      {parts.data?.draft && <DraftNotice model={model!} d={parts.data.draft} />}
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
        <Button icon={<Plus />} disabled={!part || q === null} onClick={() => give([partLine(part!, q!)])}>Add part</Button>
      </div>
    </div>
  );
}
