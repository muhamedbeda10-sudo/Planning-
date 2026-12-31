"use client";

import { useState } from "react";
import { History, PackagePlus, Save } from "lucide-react";
import { Button, Dialog, Loading, Status, type Column } from "hadi-ui";
import { Part } from "@/components/pages/PartSign";
import { useToast } from "@/components/Toast";
import { ApiError, today } from "@/lib/api";
import { isoDay, num, stamp } from "@/lib/format";
import { plateAnswer, plateKey, plateName, plateOrder, sheets, sizeText, wholeTyped, type Plate, type PlateMove } from "@/lib/today";
import { useApi } from "@/lib/useApi";
import { Drawer, NumberField, RowMenu, Table, Unread, useTable } from "../bits";

/** A count typed and not saved, with the mark of the figure it was typed over. `again`: that figure was changed meanwhile and
 *  the save was refused; the new one is shown, and the next save writes over it. */
export type TypedCounts = Record<string, { text: string; seen: string | null; again?: boolean }>;
const FEW = 6, MOST = 100000;

/** The sheets of a day against what there is. A count is typed once; the sheets cut after it come off by themselves. */
export function Plates({ rows, day, others, typed, onTyped, onChanged }: {
  rows: Plate[]; day: string | null; /** The accepted plans that take their sheets first. */ others: string[]; typed: TypedCounts; onTyped: (t: TypedCounts) => void; onChanged: () => void;
}) {
  const toast = useToast(), table = useTable();
  const [all, setAll] = useState(false), [busy, setBusy] = useState(false), [history, setHistory] = useState(false);
  const [coming, setComing] = useState<string | null>(null);
  const incoming = rows.find((r) => plateKey(r) === coming);
  const ordered = plateOrder(rows), few = ordered.filter((r, i) => i < FEW || typed[plateKey(r)]), shown = all ? ordered : few;
  const text = (r: Plate) => typed[plateKey(r)]?.text ?? (r.have === null ? "" : String(r.have));
  const put = (r: Plate, v: string) => {
    const next = { ...typed }, k = plateKey(r);
    if (v.trim() === (r.have === null ? "" : String(r.have))) delete next[k]; else next[k] = { ...(typed[k] ?? { seen: r.seen }), text: v };
    onTyped(next);
  };
  const waiting = rows.filter((r) => typed[plateKey(r)]), bad = waiting.filter((r) => Number.isNaN(wholeTyped(typed[plateKey(r)].text, 0, MOST))).length;
  const save = async () => {
    setBusy(true);
    const left = { ...typed }, no: string[] = [];
    for (const r of waiting) {
      const k = plateKey(r);
      try { await today.count(r, wholeTyped(typed[k].text, 0, MOST), typed[k].again ? r.seen : typed[k].seen); delete left[k]; }
      catch (e) { no.push((e as Error).message); left[k] = { text: left[k].text, seen: r.seen, again: e instanceof ApiError && e.status === 409 }; }
    }
    onTyped(left); setBusy(false); onChanged();
    if (no.length) toast(no.join(" · "), true); else toast(`${sheets(waiting.length).replace(/sheet/, "count")} saved`, "settles");
  };
  const est = rows.some((r) => r.estimate && r.need), short = rows.filter((r) => plateAnswer(r).rank < 2).length, blank = rows.filter((r) => r.have === null && r.plan_need).length;
  const columns: Column<Plate>[] = [
    { id: "plate", header: "Sheet", pinned: true, width: 150, value: plateName, cell: (r) => <b className="pg-nowrap">{plateName(r)}</b> },
    { id: "size", header: "Size", width: 125, value: (r) => sizeText(r.sheet) },
    { id: "need", header: est ? "Needed (estimate)" : "Needed", kind: "number", width: 110, value: (r) => r.need, paleZero: true, about: { counts: "Sheets of this day still to cut" } },
    { id: "plan", header: "Whole plan", kind: "number", width: 110, value: (r) => r.plan_need, paleZero: true, about: { counts: "Sheets of all the plan's days still to cut; a day that is not nested by the plan's own estimate" } },
    ...(others.length ? [{ id: "kept", header: "Other plans", kind: "number" as const, width: 115, value: (r: Plate) => r.reserved, paleZero: true, about: { counts: "Sheets the other accepted plans take before this one" } }] : []),
    { id: "have", header: "In stock", kind: "number", width: 110, value: (r) => r.have, cell: (r) => (
      <input type="text" inputMode="numeric" dir="ltr" className="hd-input hd-input-num pg-cut" aria-label={`In stock: ${plateName(r)} ${sizeText(r.sheet)}`} aria-invalid={Number.isNaN(wholeTyped(text(r), 0, MOST)) && !!typed[plateKey(r)] || undefined}
        disabled={busy} value={text(r)} onChange={(e) => put(r, e.target.value)} />) },
    { id: "answer", header: "Answer", width: 250, value: (r) => plateAnswer(r).text, cell: (r) => { const a = plateAnswer(r); return typed[plateKey(r)]?.again ? <Status tone="warning">{r.have === null ? "Not counted" : num(r.have)} there now: save again to write over it</Status> : typed[plateKey(r)] ? <span className="hd-muted">Not saved yet</span> : a.tone === "unknown" ? <span className="hd-muted">{a.text}</span> : <Status tone={a.tone}>{a.text}</Status>; } },
    { id: "when", header: "Counted", width: 120, value: (r) => r.counted_at, cell: (r) => (r.counted_at ? <span className="hd-muted" title={r.counted_by ?? undefined}>{stamp(r.counted_at)}</span> : "—") },
    { id: "more", header: "More", width: 96, sortable: false, filterable: false, value: () => null, cell: (r) => (
      <RowMenu of={`${plateName(r)} ${sizeText(r.sheet)}`} items={[{ label: "Sheets came in", icon: <PackagePlus />, disabled: r.have === null, onSelect: () => setComing(plateKey(r)) }]} />) },
  ];
  return (
    <Part sign="sheet" title={day ? `Sheets for ${isoDay(day)}` : "Sheets"}
      note={<>{[short && `${short} short`, blank && `${blank} not typed yet`].filter(Boolean).join(" · ") || "All there"}{others.length > 0 && ` · the sheets of ${others.length === 1 ? "another accepted plan" : `${others.length} other accepted plans`} are kept first`}</>}
      end={<Button variant="quiet" icon={<History />} onClick={() => setHistory(true)}>Changes</Button>}>
      <div className="hd-stack">
        <Table name="today-plates" {...table} label="Sheets needed and in stock" noun={{ one: "sheet size", other: "sheet sizes" }} rows={shown} columns={columns} keep={["plate", "size", "need", "have", "answer", "more"]} rowKey={plateKey}
          rowTone={(r) => { const t = plateAnswer(r).tone; return t === "danger" || t === "warning" ? t : undefined; }} note="Press Done for what is cut already, then count: a count holds from the moment it is saved." none="This plan needs no sheets any more." phone="cards" />
        {few.length < rows.length && <div><Button variant="quiet" onClick={() => setAll(!all)}>{all ? `Show the first ${few.length}` : `Show all ${rows.length} sizes`}</Button></div>}
        {waiting.length > 0 && (
          <div className="hd-savebar" role="region" aria-label="Save the sheets in stock">
            <span className="hd-grow" role="status">{bad ? <Status tone="warning">{bad} {bad === 1 ? "box is" : "boxes are"} not a whole number</Status> : waiting.some((r) => !typed[plateKey(r)].text.trim()) ? "An empty box is not followed any more" : `${waiting.length} typed, not saved`}</span>
            <Button disabled={busy} onClick={() => onTyped({})}>Undo</Button>
            <Button variant="main" icon={<Save />} busy={busy} disabled={bad > 0} onClick={save}>Save the stock</Button>
          </div>
        )}
      </div>
      {incoming && <Incoming key={coming} row={incoming} onClose={() => setComing(null)} onRefused={onChanged} onDone={(n) => { setComing(null); toast(`${sheets(n)} added to ${plateName(incoming)}`, "settles"); onChanged(); }} />}
      <Drawer open={history} onClose={() => setHistory(false)} title="Changes of the stock">{history && <Moves />}</Drawer>
    </Part>
  );
}

function Incoming({ row, onClose, onRefused, onDone }: { row: Plate; onClose: () => void; onRefused: () => void; onDone: (n: number) => void }) {
  const toast = useToast();
  const [n, setN] = useState(NaN), [busy, setBusy] = useState(false);
  const good = Number.isInteger(n) && n > 0 && n <= MOST;
  const save = async () => {
    setBusy(true);
    // after a lost answer the old mark stays, so a second press is refused and not added twice
    try { await today.received(row, n, row.seen); onDone(n); } catch (e) { toast((e as Error).message, true); setBusy(false); if (e instanceof ApiError && e.status === 409) onRefused(); }
  };
  return (
    <Dialog open onClose={() => { if (!busy) onClose(); }} title={`Sheets came in: ${plateName(row)} ${sizeText(row.sheet)}`} actions={<>
      <Button onClick={onClose} disabled={busy}>Cancel</Button><Button variant="main" busy={busy} disabled={!good} onClick={save}>Add them</Button></>}>
      <NumberField label="How many came in" value={n} onChange={setN} hint={good ? `${num(row.have)} there now, ${num((row.have ?? 0) + n)} after` : `${num(row.have)} there now`} />
    </Dialog>
  );
}

const WORD = { count: "Counted", received: "Came in", cut: "Cut", "taken back": "Taken back" };
const MOVES: Column<PlateMove & { at_: number }>[] = [
  { id: "at", header: "When", pinned: true, width: 120, value: (r) => r.at, cell: (r) => stamp(r.at) },
  { id: "plate", header: "Sheet", width: 130, value: plateName }, { id: "size", header: "Size", width: 120, value: (r) => sizeText(r.sheet) },
  { id: "what", header: "What", width: 110, value: (r) => WORD[r.what] },
  { id: "qty", header: "Sheets", kind: "number", width: 90, value: (r) => r.qty, cell: (r) => (r.qty === null ? "not followed" : <bdi dir="ltr">{r.what === "count" ? num(r.qty) : r.qty > 0 ? `+${num(r.qty)}` : `−${num(-r.qty)}`}</bdi>) },
  { id: "program", header: "Program", width: 130, value: (r) => r.program || null }, { id: "by", header: "By", width: 130, value: (r) => r.actor },
];
function Moves() {
  const m = useApi("today-moves", today.moves), table = useTable();
  if (m.error) return <Unread what="The changes" of={m} />;
  if (!m.data) return <Loading rows={6} label="Reading the changes" />;
  return <Table name="today-moves" {...table} label="Changes of the stock" rows={m.data.moves.map((r, at_) => ({ ...r, at_ }))} columns={MOVES} keep={["what", "qty"]} rowKey={(r) => String(r.at_)} none="Nothing was counted or cut yet." phone="cards" />;
}
