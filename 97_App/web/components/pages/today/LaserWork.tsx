"use client";

import { useRef, useState } from "react";
import { Check, Download, FileText, Printer, Undo2 } from "lucide-react";
import { Button, Notice, Section, Segmented, Status, type Column } from "hadi-ui";
import { Part } from "@/components/pages/PartSign";
import { useToast } from "@/components/Toast";
import { ApiError, today, urls } from "@/lib/api";
import { num, shortMo, stamp } from "@/lib/format";
import { pickedText, plateName, sheets, sizeText, wholeTyped, type Cut, type CutOrder, type Laser, type Program, type ProgramPart } from "@/lib/today";
import { Code, Drawer, LinkButton, RowMenu, Table, useTable } from "../bits";
import { HOW, Lacking, Lent, OLD_FILES, ToProjects } from "../nest/Drawings";

const made = (p: Program) => p.closes.reduce((s, c) => s + c.units, 0);
const closesText = (p: Program) => p.closes.map((c) => `${c.units} ${c.assy} ${c.model}${c.mo ? `, ${shortMo(c.mo)}` : ""}`).join("\n") || undefined;
type View = "next" | "left" | "cut";
const minutesTyped = (t: string) => { const n = Number(t.trim()); return !t.trim() ? null : n > 0 && n <= 100000 ? n : NaN; };

/** What a laser cuts next. The programs that fill its shift are ticked; a tick is put or taken by hand. Done takes the sheets
 *  off the stock, and can be taken back. */
export function LaserWork({ plan, order, laser, onChanged }: { plan: string; order: CutOrder; laser: Laser; onChanged: () => void }) {
  const toast = useToast(), table = useTable();
  const [view, setView] = useState<View>("next");
  const [hand, setHand] = useState<Record<string, boolean>>({});                     // ticks put or taken by hand
  const [typed, setTyped] = useState<Record<string, { n?: string; min?: string }>>({});
  const [busy, setBusy] = useState<string | null>(null), once = useRef(false);
  const [open, setOpen] = useState<string | null>(null);
  const ticked = (p: Program) => p.left > 0 && (hand[p.id] ?? p.next);
  const all = laser.programs, picked = all.filter(ticked), left = all.filter((p) => p.left > 0), cut = all.filter((p) => p.cut > 0);
  const rows = view === "next" ? all.filter((p) => p.left > 0 && (p.next || hand[p.id] !== undefined)) : view === "left" ? left : cut;
  const put = (p: Program, x: { n?: string; min?: string }) => setTyped((t) => ({ ...t, [p.id]: { ...t[p.id], ...x } }));
  const count = (p: Program) => wholeTyped(typed[p.id]?.n ?? "", 1, p.left), took = (p: Program) => minutesTyped(typed[p.id]?.min ?? "");

  const one = async (id: string, act: () => Promise<string>) => {
    if (once.current) return;
    once.current = true; setBusy(id);
    // after a lost answer (none, or one of the gateway) nothing is read again: the page still says how many were cut before, so a second press is refused and not recorded twice
    try { toast(await act(), "settles"); onChanged(); } catch (e) { toast((e as Error).message, true); if (e instanceof ApiError && e.status >= 400 && e.status < 500) onChanged(); }
    once.current = false; setBusy(null);
  };
  const done = (p: Program) => one(p.id, async () => {
    const r = await today.done(plan, p.id, count(p), took(p), p.cut);
    setTyped((t) => { const x = { ...t }; delete x[p.id]; return x; });
    return `${sheets(r.sheets)} of ${p.name} cut${r.left ? `, ${num(r.left)} left` : ""}${r.have === null ? "" : `. ${num(r.have)} in stock now`}`;
  });
  const back = (p: Program, c: Cut) => one(p.id, async () => { const r = await today.undo(c.id); return `${sheets(r.sheets)} of ${p.name} taken back`; });

  const columns: Column<Program>[] = [
    ...(view === "cut" ? [] : [{ id: "tick", header: "Print", width: 86, sortable: false, filterable: false, value: (p: Program) => (ticked(p) ? "yes" : "no"),
      cell: (p: Program) => <input type="checkbox" className="pg-check" aria-label={`Take ${p.name}`} checked={ticked(p)} onChange={(e) => setHand((h) => ({ ...h, [p.id]: e.target.checked }))} /> }]),
    { id: "turn", header: "Turn", kind: "number", width: 60, value: (p) => p.turn, about: { counts: "When it is cut on this laser: 1 is the first. It stays the same while the day is cut" } },
    { id: "name", header: "Program", width: 130, value: (p) => p.name, cell: (p) => <button type="button" className="pg-state" onClick={() => setOpen(p.id)} title="Its parts, its file and what was cut"><b className="pg-wrap"><Code>{p.name}</Code></b></button> },
    { id: "plate", header: "Sheet", width: 170, value: (p) => `${plateName(p)}, ${sizeText(p.sheet)}` },
    { id: "sheets", header: "Sheets", kind: "number", width: 74, value: (p) => p.runs, cell: (p) => (view !== "cut" && p.cut && p.left ? <span title={`${p.cut} of ${p.runs} cut`}>{num(p.left)} <span className="hd-muted">of {num(p.runs)}</span></span> : num(p.runs)) },
    { id: "pieces", header: "Pieces", kind: "number", width: 72, about: { counts: "On one sheet" }, value: (p) => p.pieces },
    { id: "orders", header: "Orders", kind: "number", width: 66, value: (p) => p.orders.length, cell: (p) => <span title={p.orders.map((o) => `${o.letter}: ${o.model} ${shortMo(o.mo)}`).join("\n")}>{p.orders.length}</span> },
    { id: "closes", header: "Makes whole", kind: "number", width: 104, value: (p) => made(p), paleZero: true, about: { counts: "Assemblies that have all their laser parts once it is cut, when the programs are cut in their turn" }, cell: (p) => <span title={closesText(p)}>{num(made(p))}</span> },
    { id: "min", header: "Min (est.)", kind: "number", width: 92, value: (p) => (p.minutes === null ? null : p.minutes * (view === "cut" ? p.cut : p.left)), cell: (p) => (p.minutes === null ? "—" : num(Math.round(p.minutes * (view === "cut" ? p.cut : p.left)))),
      about: { counts: "Of all its sheets that are left, by the cutting speeds of the settings: not measured" } },
    ...(view === "cut" ? [
      { id: "cut", header: "Cut", kind: "number" as const, width: 80, value: (p: Program) => p.cut },
      { id: "took", header: "Took, min", kind: "number" as const, width: 92, value: (p: Program) => (p.cuts.some((c) => c.minutes !== null) ? p.cuts.reduce((s, c) => s + (c.minutes ?? 0), 0) : null) },
      { id: "state", header: "State", width: 130, value: (p: Program) => (p.left ? `${p.left} left` : "Cut"), cell: (p: Program) => (p.left ? <Status tone="warning">{num(p.left)} left</Status> : <Status tone="success">Cut</Status>) },
    ] : [
      { id: "n", header: "Cut", kind: "number" as const, width: 94, sortable: false, filterable: false, value: () => null, cell: (p: Program) => <input type="text" inputMode="numeric" dir="ltr" className="hd-input hd-input-num pg-cut" aria-label={`Sheets cut of ${p.name}`} placeholder={String(p.left)}
        aria-invalid={Number.isNaN(count(p)) || undefined} disabled={busy === p.id} value={typed[p.id]?.n ?? ""} onChange={(e) => put(p, { n: e.target.value })} /> },
      { id: "took", header: "Took, min", kind: "number" as const, width: 94, sortable: false, filterable: false, value: () => null, about: { counts: "Minutes of all the sheets typed beside it together. It can be left empty and said later" }, cell: (p: Program) => <input type="text" inputMode="decimal" dir="ltr" className="hd-input hd-input-num pg-cut" aria-label={`Minutes ${p.name} took`}
        aria-invalid={Number.isNaN(took(p)) || undefined} disabled={busy === p.id} value={typed[p.id]?.min ?? ""} onChange={(e) => put(p, { min: e.target.value })} /> },
      { id: "done", header: "Done", width: 108, sortable: false, filterable: false, value: () => null, cell: (p: Program) => <Button icon={<Check />} busy={busy === p.id} disabled={Number.isNaN(count(p)) || Number.isNaN(took(p))} onClick={() => void done(p)} aria-label={`${p.name} is cut`}>Done</Button> },
    ]),
    { id: "more", header: "More", width: 82, sortable: false, filterable: false, value: () => null, cell: (p) => <RowMenu of={p.name} items={[
      { label: "Its paper", icon: <FileText />, onSelect: () => window.open(today.papers(plan, [p.id], order), "_blank", "noopener") },
      ...(p.dxf && !p.check ? [{ label: "Its cutting file (DXF)", icon: <Download />, onSelect: () => window.open(urls.download(p.dxf!), "_self") }] : []),
      ...(p.cuts.length ? [{ label: `Take back the last ${sheets(p.cuts[p.cuts.length - 1].sheets)}`, icon: <Undo2 />, onSelect: () => void back(p, p.cuts[p.cuts.length - 1]) }] : []),
    ]} /> },
  ];
  const toCheck = picked.filter((p) => p.old || p.check > 0).length;
  const shownOpen = all.find((p) => p.id === open);
  return (
    <Part sign="laser" hue={1} title={`${laser.title} · next ${num(laser.shift_h)} hours`} note={picked.length ? pickedText(picked) : left.length ? "No program is ticked" : "All its programs of this day are cut"}
      end={picked.length > 0 && <a className="hd-btn hd-btn-main" href={today.papers(plan, picked.map((p) => p.id), order)} target="_blank" rel="noopener"><Printer /><span>Print {num(picked.length)} paper{picked.length === 1 ? "" : "s"}</span></a>}>
      <div className="hd-stack">
        <Segmented label={`Programs of ${laser.title}`} value={view} onChange={(v) => setView(v as View)} options={[
          { value: "next", label: "Next shift" }, { value: "left", label: `To cut (${left.length})` }, { value: "cut", label: `Cut (${cut.length})` }]} />
        <Table name="today-programs" {...table} label={`Programs of ${laser.title}`} noun={{ one: "program", other: "programs" }} rows={rows} all={all} columns={columns} keep={["turn", "tick", "name", "plate", "sheets", "n", "took", "done", "state", "more"]} rowKey={(p) => p.id}
          none={view === "cut" ? "Nothing is recorded as cut." : "Nothing is left to cut on this day."} phone="cards"
          note={view !== "cut" && toCheck ? `${toCheck} of the ${picked.length} ticked are not ready for the machine. Open the program to see why` : undefined} />
      </div>
      <Drawer open={!!shownOpen} onClose={() => setOpen(null)} title={shownOpen ? `Program ${shownOpen.name}` : ""}>{shownOpen && <Details key={shownOpen.id} plan={plan} order={order} p={shownOpen} busy={busy !== null} onBack={(c) => back(shownOpen, c)}
        onTime={(c, m) => one(shownOpen.id, async () => { await today.time(c.id, m); return "The time is saved"; })} />}</Drawer>
    </Part>
  );
}

const PARTS: Column<ProgramPart>[] = [
  { id: "label", header: "On the paper", pinned: true, width: 110, value: (r) => r.label, cell: (r) => <b>{r.label}</b> },
  { id: "model", header: "Model", width: 150, value: (r) => r.model }, { id: "mo", header: "MO", width: 110, value: (r) => shortMo(r.mo) || null }, { id: "assy", header: "Assembly", width: 100, value: (r) => r.assy },
  { id: "part", header: "Part", width: 220, value: (r) => r.part }, { id: "size", header: "Size", width: 130, value: (r) => `${num(r.L)} × ${num(r.W)}` }, { id: "qty", header: "Pieces a sheet", kind: "number", width: 110, value: (r) => r.qty, total: "sum" },
];
function Details({ plan, order, p, busy, onBack, onTime }: { plan: string; order: CutOrder; p: Program; busy: boolean; onBack: (c: Cut) => void; onTime: (c: Cut, m: number | null) => void }) {
  const table = useTable();
  const [min, setMin] = useState<Record<number, string>>({});
  return (
    <>
      <p>{plateName(p)}, {sizeText(p.sheet)}: {sheets(p.runs)}, {num(p.cut)} cut. {p.minutes !== null && <>About {num(Math.round(p.minutes))} min a sheet (estimate).</>}</p>
      <div className="hd-row">
        <a className="hd-btn" href={today.papers(plan, [p.id], order)} target="_blank" rel="noopener"><FileText /><span>Its paper</span></a>
        {p.dxf && !p.check ? <LinkButton download icon={<Download />} href={urls.download(p.dxf)}>Its cutting file (DXF)</LinkButton> : <span className="hd-muted">It has no cutting file that is ready.{p.old && ` ${OLD_FILES} Make its DXF files again on the plan's Nesting.`}</span>}
      </div>
      {p.closes.length > 0 && <p>Cut in its turn ({num(p.turn)}), it makes whole: {closesText(p)!.split("\n").join("; ")}.</p>}
      {p.check > 0 && <Notice tone="danger"><b>Not ready for the machine: {num(p.check)} piece{p.check === 1 ? " has" : "s have"} no sure drawing.</b> {HOW} <Lacking parts={p.missing} /><ToProjects /></Notice>}
      <Lent parts={p.borrowed} />
      {!!p.near && <Notice tone="danger">{num(p.near)} place{p.near === 1 ? "" : "s"} where two cuts run less than 2 mm apart: look at them on the machine before cutting. {p.near_text}</Notice>}
      {p.cuts.length > 0 && (
        <Section title="What was cut" level={3}>
          <ul className="pg-checks">{p.cuts.map((c) => { const t = min[c.id] ?? (c.minutes === null ? "" : String(c.minutes)), n = minutesTyped(t); return (
            <li key={c.id} className="pg-cutline"><span>{sheets(c.sheets)}<br /><small className="hd-muted">{stamp(c.at)}</small></span>
              <span className="hd-row"><label className="hd-row">Took, min <input type="text" inputMode="decimal" dir="ltr" className="hd-input hd-input-num pg-cut" value={t} aria-invalid={Number.isNaN(n) || undefined} onChange={(e) => setMin((m) => ({ ...m, [c.id]: e.target.value }))} /></label>
                {n !== c.minutes && <Button busy={busy} disabled={Number.isNaN(n)} onClick={() => onTime(c, n)}>Save</Button>}
                <Button variant="quiet" icon={<Undo2 />} disabled={busy} onClick={() => onBack(c)}>Take back</Button></span></li>); })}</ul>
        </Section>
      )}
      <Table name="today-parts" {...table} label={`Parts of ${p.name}`} noun={{ one: "part", other: "parts" }} rows={p.parts} columns={PARTS} keep={["label", "part", "qty"]} rowKey={(r) => r.label} phone="cards" />
    </>
  );
}
