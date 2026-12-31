"use client";

import { memo, useMemo, useRef, useState } from "react";
import { FileDown, PackagePlus, Plus, RotateCcw, Shapes, Square, Trash2, X } from "lucide-react";
import { Beside, Button, Combobox, DataTable, Dialog, Empty, Failed, Field, Figure as Total, Figures, IconButton, Loading, Notice, NumberInput, PageHead, Section, Segmented, SidePanel, Status, type Column } from "hadi-ui";
import { Page as Room } from "hadi-ui/templates";
import { progressText } from "@/lib/buildRun";
import { useDelete } from "@/components/pages/DeletePlan";
import { useToast } from "@/components/Toast";
import { Code, exportAs, LinkButton, RowMenu, Stale, Table, useTable } from "@/components/pages/bits";
import { AllDrawings, Drawings, DrawingWindow, DXF_MEANS, DxfCount, dxfFiles, type Shot } from "@/components/pages/nest/Drawings";
import { nestTitle } from "@/lib/planInputs";
import { api, urls, type FreeBlock, type FreeJob, type FreeLine, type FreeResult } from "@/lib/api";
import { durationText, num, pct, stamp } from "@/lib/format";
import { addLines, countValue, isBest, lineKey, MAX_QTY, MAX_UNITS, onSheet, partLine, sheetGroups, SHEETS, sheetValue, trialGroups, unitLines, type Figure, type SheetGroup } from "@/lib/freeNest";
import { useApi, usePoll, useStored } from "@/lib/useApi";

// Free nesting (#378, ADR 0039): Bodor parts and quantities nested without a weekly plan, with the plan's own rows of each
// part and the plan's own nest; the drawings and the DXF files come out as on a plan's Nesting view. Transformers only:
// the library holds the TX models' parts (LV and MB have no cutting library in the planner).
export default function FreeNesting() {
  const [lines, setLines] = useStored<FreeLine[]>("free-nest-lines", []);
  const jobs = useApi("free-jobs", api.freeJobs);
  const running = !!jobs.data?.running;
  usePoll(jobs.reload, 3000, running);
  const [open, setOpen] = useState<string | null>(null);
  const shown = open ?? jobs.data?.jobs.find((j) => j.state === "done")?.id ?? null;
  const job = jobs.data?.jobs.find((j) => j.id === shown);      // a job just started shows its result once it is done
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const runs = useRef<HTMLDivElement>(null);                    // a long list of parts pushes the nestings below the screen: a start goes to them
  const start = async () => {
    setBusy(true); setErr(null);
    try { const r = await api.freeStart(lines); setOpen(r.id); jobs.reload(); runs.current?.scrollIntoView({ block: "start", behavior: "smooth" }); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  // the parts of an earlier nesting go into the list above, over what stands there: that is asked first
  const [again, setAgain] = useState<FreeJob | null>(null);
  const toast = useToast(), top = useRef<HTMLDivElement>(null);
  const take = async (j: FreeJob) => {
    setAgain(null);
    try { setLines((await api.freeLines(j.id)).lines); top.current?.scrollIntoView({ block: "start", behavior: "smooth" }); toast(`The parts of ${stamp(j.created)} stand in the list: change them, or nest them`); }
    catch (e) { toast((e as Error).message, true); }
  };
  const stop = (j: FreeJob) => void api.freeStop(j.id).then(() => toast("Stopped"), (e: Error) => toast(e.message, true)).finally(jobs.reload);

  return (
    <Room>
      <PageHead named title="Free nesting" sub="Nest any Bodor parts and quantities and get the drawings and DXF files, without a plan" />
      <div ref={top} />
      <Section title="Parts to nest" note="Material and thickness are the plan's (the ERP's, or the drawing's for a confirmed project), and so is the sheet unless you choose another. Nothing is written to a plan or to the machines."
        end={<Button variant="main" icon={<Shapes />} busy={busy} disabled={!lines.length || running} onClick={start} title={running ? "A free nesting is running; wait until it finishes" : undefined}>
          Nest {lines.length} line{lines.length === 1 ? "" : "s"} · {num(lines.reduce((a, l) => a + l.qty, 0))} pcs
        </Button>}>
        <div className="hd-stack">
          {err && <Notice tone="danger">{err}</Notice>}
          <AddParts onAdd={(more) => setLines(addLines(lines, more))} />
          {lines.length > 0 && <Sheets lines={lines} onChange={setLines} />}
          <Lines lines={lines} onChange={setLines} />
        </div>
      </Section>
      <div ref={runs} />
      <Section title="Trials" note="The last 20, those of the same parts together. One runs at a time, in the background, and not while a plan is built.">
        {jobs.error && jobs.data && <Stale what="The free nestings" of={jobs} />}
        <Jobs jobs={jobs.data?.jobs ?? []} loading={!jobs.data && !jobs.error} error={jobs.error} onRetry={jobs.reload} shown={shown} onOpen={setOpen}
          onStop={stop} onAgain={(j) => (lines.length ? setAgain(j) : void take(j))} onDeleted={(id) => { if (open === id) setOpen(null); jobs.reload(); }} />
      </Section>
      {job?.state === "done" && <Result key={job.id} id={job.id} />}
      <Dialog open={!!again} onClose={() => setAgain(null)} title="Put its parts in the list?" actions={<>
        <Button onClick={() => setAgain(null)}>Cancel</Button>
        <Button variant="main" icon={<RotateCcw />} onClick={() => again && void take(again)}>Put them in</Button>
      </>}><p>The {num(lines.length)} line{lines.length === 1 ? "" : "s"} in the list now go, and the parts of the nesting of {stamp(again?.created)} stand there instead. No nesting is deleted.</p></Dialog>
    </Room>
  );
}

/** Whole units of a model (every Bodor part of one unit x N), or one part of it with its pieces. */
function AddParts({ onAdd }: { onAdd: (lines: FreeLine[]) => void }) {
  const models = useApi("free-models", api.freeModels);
  const [model, setModel] = useState<string | null>(null);
  const parts = useApi(model ? `free-parts:${model}` : null, () => api.freeParts(model!));
  const [units, setUnits] = useState<number | null>(1);
  const [pick, setPick] = useState<string | null>(null);
  const [pcs, setPcs] = useState<number | null>(1);
  const list = useMemo(() => parts.data?.parts ?? [], [parts.data]);
  const options = useMemo(() => list.map((p) => ({ value: lineKey(p), label: `${p.assy} · ${p.part} · ${p.mat} ${p.thk} mm · ${p.size} · ${p.per_unit}/unit` })), [list]);
  const part = list.find((p) => lineKey(p) === pick) ?? list[0];
  const n = countValue(String(units ?? ""), MAX_UNITS), q = countValue(String(pcs ?? ""));
  return (
    <div className="hd-stack">
      {models.error && <Notice tone="warning" action={<Button onClick={models.reload}>Try again</Button>}>The models could not be read: {models.error}</Notice>}
      {parts.error && <Notice tone="warning" action={<Button onClick={parts.reload}>Try again</Button>}>The parts of {model} could not be read: {parts.error}</Notice>}
      {parts.data && !list.length && <Notice tone="warning">{model} has no laser parts in the library, so there is nothing of it to nest.</Notice>}
      <div className="pg-form">
        <div className="pg-model"><Field label="Model">
          <Combobox label="Model" placeholder={models.data ? "Such as 14002E13M13" : "Reading the models"} value={model} onChange={(m) => { setModel(m); setPick(null); }} options={(models.data ?? []).map((m) => ({ value: m, label: m }))} />
        </Field></div>
        <Field label="Units" error={n === null ? `1 to ${num(MAX_UNITS)}` : undefined}><NumberInput value={units} onChange={setUnits} /></Field>
        <Button icon={<PackagePlus />} disabled={!list.length || n === null} busy={!!model && parts.loading} onClick={() => onAdd(unitLines(list, n!))}>Add {n ?? "?"} unit{n === 1 ? "" : "s"}</Button>
        {list.length > 0 && <span className="hd-muted">{list.length} Bodor parts per unit</span>}
      </div>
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

/** The sheet of each material and thickness in the list: the plan's own, or another one for all its parts. */
function Sheets({ lines, onChange }: { lines: FreeLine[]; onChange: (l: FreeLine[]) => void }) {
  return (
    <div className="pg-form" role="group" aria-label="Sheets to nest on">
      {sheetGroups(lines).map((g) => <SheetPick key={g.key} g={g} onPick={(s) => onChange(onSheet(lines, g.key, s))} />)}
    </div>
  );
}
const OTHER = "other";
function SheetPick({ g, onPick }: { g: SheetGroup; onPick: (sheet: string | null) => void }) {
  const [typing, setTyping] = useState(false), [text, setText] = useState("");
  const name = `${g.mat} ${g.thk} mm`, given = [...new Set([...SHEETS, ...(g.sheet ? [g.sheet] : [])])], size = sheetValue(text);
  const done = () => { if (size) { onPick(size); setTyping(false); } };
  if (typing) return (
    <Field label={name} error={text && !size ? "Such as 1250x2500" : undefined}>
      <input className="hd-input" dir="ltr" autoFocus value={text} placeholder="1250x2500" onChange={(e) => setText(e.target.value)}
        onBlur={() => (size ? done() : setTyping(false))} onKeyDown={(e) => { if (e.key === "Enter") done(); if (e.key === "Escape") setTyping(false); }} />
    </Field>
  );
  return (
    <div className="pg-sheet"><Field label={name}>
      <Combobox label={`Sheet of ${name}`} value={g.sheet} all={`${g.plan.join(", ")} (plan)`} placeholder={`${g.plan.join(", ")} (plan)`}
        onChange={(v) => (v === OTHER ? (setText(""), setTyping(true)) : onPick(v))}
        options={[...given.map((s) => ({ value: s, label: s })), { value: OTHER, label: "Another size" }]} />
    </Field></div>
  );
}

function Lines({ lines, onChange }: { lines: FreeLine[]; onChange: (l: FreeLine[]) => void }) {
  const table = useTable();
  // pieces typed by hand: the line becomes loose pieces (no longer whole units); a value that is not 1 to MAX_QTY goes back
  const set = (l: FreeLine, box: HTMLInputElement) => {
    const q = countValue(box.value);
    if (q === null) { box.value = String(l.qty); return; }
    if (q !== l.qty) onChange(lines.map((x) => (lineKey(x) === lineKey(l) ? { ...x, qty: q, units: 0 } : x)));
  };
  const columns: Column<FreeLine>[] = [
    { id: "model", header: "Model", pinned: true, width: 150, value: (l) => l.model, cell: (l) => <b>{l.model}</b> },
    { id: "assy", header: "Assembly", width: 110, value: (l) => l.assy },
    { id: "part", header: "Part", width: 320, value: (l) => l.part },
    { id: "mat", header: "Material", width: 110, value: (l) => l.mat },
    { id: "thk", header: "Thickness (mm)", kind: "number", width: 130, value: (l) => l.thk },
    { id: "size", header: "Sheet", width: 120, value: (l) => l.sheet ?? l.size, cell: (l) => (l.sheet && l.sheet !== l.size ? <b title={`The plan's: ${l.size}`}>{l.sheet}</b> : l.size) },
    { id: "units", header: "Units", kind: "number", width: 85, value: (l) => l.units, cell: (l) => l.units || <span className="hd-muted">loose</span> },
    { id: "qty", header: "Pieces", kind: "number", width: 115, filterable: false, value: (l) => l.qty,
      cell: (l) => <input key={`${lineKey(l)}:${l.qty}`} type="text" inputMode="numeric" dir="ltr" className="hd-input hd-input-num pg-cut" defaultValue={l.qty} aria-label={`Pieces of ${l.part}`}
        onBlur={(e) => set(l, e.target)} onKeyDown={(e) => { if (e.key === "Enter") set(l, e.currentTarget); }} /> },
    { id: "x", header: "Remove", width: 105, sortable: false, filterable: false, value: () => "", cell: (l) => <IconButton icon={<X />} label={`Remove ${l.part}`} onClick={() => onChange(lines.filter((y) => lineKey(y) !== lineKey(l)))} /> },
  ];
  if (!lines.length) return <p className="hd-muted">No parts yet. Add units of a model or a part above.</p>;
  return (
    <DataTable name="free-lines" {...table} label="Parts to nest" noun={{ one: "line", other: "lines" }} rows={lines} columns={columns} rowKey={lineKey} phone="cards" pageSize={100}
      toolbar={<Button variant="quiet" icon={<Trash2 />} onClick={() => onChange([])}>Clear the list</Button>} onExport={exportAs("free_nesting_parts", columns)} />
  );
}

const STATE = { running: { tone: "info", word: "Running" }, done: { tone: "success", word: "Done" }, stopped: { tone: "neutral", word: "Stopped" }, failed: { tone: "danger", word: "Failed" } } as const;
function Jobs({ jobs, loading, error, onRetry, shown, onOpen, onStop, onAgain, onDeleted }: {
  jobs: FreeJob[]; loading: boolean; error: string | null; onRetry: () => void; shown: string | null; onOpen: (id: string) => void; onStop: (j: FreeJob) => void; onAgain: (j: FreeJob) => void; onDeleted: (id: string) => void;
}) {
  const groups = trialGroups(jobs), marked = jobs.some((j) => FIGURES.some((k) => isBest(j, jobs, k)));
  const figure = (id: Figure, header: string, digits = 0): Column<FreeJob> => ({ id, header, kind: "number", width: 106, value: (j) => j.totals?.[id] ?? null,
    cell: (j) => { const v = j.totals?.[id]; return v == null ? "—" : isBest(j, jobs, id) ? <span className="pg-best" title="The best of its group">{num(v, digits)}</span> : num(v, digits); } });
  const columns: Column<FreeJob>[] = [
    { id: "created", header: "Made", pinned: true, width: 150, value: (j) => j.created, cell: (j) => <b className="pg-nowrap">{stamp(j.created)}</b> },
    { id: "state", header: "State", width: 176, value: (j) => j.state, cell: (j) => (
      <span className="hd-row">
        <Status tone={STATE[j.state].tone}>{STATE[j.state].word}</Status>
        {j.state === "running" && <span className="hd-muted">{progressText(j)}</span>}
        {j.error && <span className="pg-wrap">{j.error}</span>}
        {!!j.missing && <Status tone="warning">{j.missing} line{j.missing > 1 ? "s" : ""} not nested</Status>}
        {j.totals && j.totals.placed < j.totals.pieces && <Status tone="warning">{num(j.totals.pieces - j.totals.placed)} pieces not placed</Status>}
      </span>
    ) },
    figure("sheets", "Sheets"), figure("layouts", "Programs"), figure("use_pct", "Plate used %", 1), figure("cut_m", "Cut (m)", 1), figure("pierces", "Pierces"),
    { id: "pieces", header: "Pieces", kind: "number", width: 82, value: (j) => j.pieces },
    { id: "from", header: "Parts from", width: 170, value: (j) => partsFrom(j) },
    { id: "seconds", header: "Took", kind: "number", width: 82, value: (j) => j.seconds ?? null, cell: (j) => (j.seconds != null ? durationText(j.seconds * 1000) : "—") },
    { id: "open", header: "", width: 150, sortable: false, filterable: false, value: () => "", cell: (j) => <TrialActions j={j} shown={j.id === shown} {...{ onOpen, onStop, onAgain, onDeleted }} /> },
  ];
  return (
    <div className="hd-stack">
      {marked && <p className="hd-muted"><span className="pg-best">Green</span> is the best of the trials of the same parts.</p>}
      <Table label="Trials" noun={{ one: "trial", other: "trials" }} rows={jobs} columns={columns} keep={["created", "state", ...FIGURES, "open"]} rowKey={(j) => j.id} phone="cards" loading={loading} onExport={exportAs("free_nestings", columns)}
        groupBy={{ key: (j) => groups[j.id] }}
        error={error && !jobs.length ? { title: "The trials could not be read", body: error, onRetry } : undefined}
        empty={<Empty title="No trial yet">Add parts above and nest them.</Empty>} />
    </div>
  );
}

const FIGURES: Figure[] = ["sheets", "layouts", "use_pct", "cut_m", "pierces"];
const partsFrom = (j: FreeJob) => j.models.map((m) => (j.versions?.[m] ? `${j.models.length > 1 ? `${m}: ` : ""}drawing, version ${j.versions[m]}` : j.models.length > 1 ? `${m}: old data` : "the old data")).join("; ");
function TrialActions({ j, shown, onOpen, onStop, onAgain, onDeleted }: { j: FreeJob; shown: boolean; onOpen: (id: string) => void; onStop: (j: FreeJob) => void; onAgain: (j: FreeJob) => void; onDeleted: (id: string) => void }) {
  const del = useDelete({ thing: "trial", what: `${stamp(j.created)} · ${j.what}`, detail: "Its result, its drawings and its DXF files. No plan stands on it.", onDelete: () => api.freeDelete(j.id), onDone: () => onDeleted(j.id) });
  return (
    <span className="hd-row pg-acts">
      {j.state === "done" && <Button aria-pressed={shown} onClick={() => onOpen(j.id)}>{shown ? "Shown" : "Show"}</Button>}
      {j.state === "running" ? <Button icon={<Square />} onClick={() => onStop(j)}>Stop</Button> : <RowMenu of={`the trial of ${stamp(j.created)}`} items={[
        { label: "Again: put its parts in the list", icon: <RotateCcw />, onSelect: () => onAgain(j) }, { label: "Delete", icon: <Trash2 />, danger: true, onSelect: del.start }]} />}
      {del.dialog}
    </span>
  );
}

// ---------------------------------------------------------------- a result

const blockNo = (b: FreeBlock) => `N${String(b.i).padStart(2, "0")}`;
type PartRow = FreeBlock["parts"][number] & { blk: string };
const PARTS: Column<PartRow>[] = [
  { id: "blk", header: "Block", pinned: true, width: 90, value: (p) => p.blk },
  { id: "model", header: "Model", width: 150, value: (p) => p.model, cell: (p) => <b>{p.model}</b> },
  { id: "assy", header: "Assembly", width: 110, value: (p) => p.assy },
  { id: "part", header: "Part", width: 300, value: (p) => p.part },
  { id: "size", header: "Length × width (mm)", width: 170, value: (p) => (p.L && p.W ? `${num(p.L, 1)} × ${num(p.W, 1)}` : "—") },
  { id: "qty", header: "Pieces", kind: "number", width: 90, value: (p) => p.qty },
  { id: "placed", header: "Placed", kind: "number", width: 90, value: (p) => p.placed, cell: (p) => (p.placed < p.qty ? <b data-tone="warning">{p.placed}</b> : p.placed) },
  { id: "mo", header: "Filler for", width: 190, value: (p) => p.mo || "", cell: (p) => (p.mo ? <>{p.mo} <span className="hd-muted">due {p.due}</span></> : "—"), about: { counts: "The MO of this week's plan a filler part is cut for" } },
  { id: "shape", header: "Shape from", width: 180, value: (p) => p.shape },
];

// memo: the jobs list is polled every 3 s while a nesting runs; the shown result does not change meanwhile
const Result = memo(function Result({ id }: { id: string }) {
  const r = useApi(`free-result:${id}`, () => api.freeResult(id));
  if (r.error) return <Failed title="This free nesting could not be read" onRetry={r.reload}>{r.error}</Failed>;
  if (!r.data) return <Loading rows={6} label="Reading the result" />;
  return <Shown R={r.data} />;
});

function Shown({ R }: { R: FreeResult }) {
  const [list, setList] = useState("blocks");
  const [open, setOpen] = useState<string | null>(null);
  const [keys, setKeys] = useState<string[]>([]);
  const [large, setLarge] = useState<string | null>(null);
  const blockTable = useTable(), partTable = useTable();
  const t = R.totals;
  const shots = useMemo<Shot[]>(() => R.blocks.flatMap((b) => b.layouts.map((layout) => ({ block: b.block, words: `${blockNo(b)} · ${b.material} ${b.thk} mm · ${b.size}`, layout, review: b.note || undefined }))), [R]);
  const parts = useMemo<PartRow[]>(() => R.blocks.flatMap((b) => b.parts.map((p) => ({ ...p, blk: blockNo(b) }))), [R]);
  const row = R.blocks.find((b) => b.block === open);
  const columns: Column<FreeBlock>[] = [
    { id: "i", header: "Block", pinned: true, width: 90, value: (b) => b.i, cell: (b) => <b>{blockNo(b)}</b> },
    { id: "material", header: "Material", width: 110, value: (b) => b.material },
    { id: "thk", header: "Thickness (mm)", kind: "number", width: 130, value: (b) => b.thk },
    { id: "size", header: "Sheet", width: 120, value: (b) => b.size },
    { id: "sheets", header: "Sheets", kind: "number", width: 85, value: (b) => b.sheets },
    { id: "util_pct", header: "Use %", kind: "number", width: 140, value: (b) => b.util_pct, bar: { to: 100 } },
    { id: "pieces", header: "Placed", kind: "number", width: 110, value: (b) => b.pieces, cell: (b) => (b.placed < b.pieces ? <b data-tone="warning">{b.placed} / {b.pieces}</b> : `${b.placed} / ${b.pieces}`) },
    { id: "img", header: "Drawings", kind: "number", width: 95, filterable: false, value: (b) => b.layouts.length },
    { id: "dxf", header: "DXF", kind: "number", width: 164, filterable: false, value: (b) => dxfFiles(b.layouts), cell: (b) => <DxfCount layouts={b.layouts} />, about: DXF_MEANS },
    { id: "note", header: "Note", width: 260, value: (b) => b.note, cell: (b) => (b.note ? <span data-tone="warning">{b.note}</span> : "—") },
  ];
  return (
    <Section title={`Result ${R.id}`} note={`${R.lines.length} lines · ${nestTitle(R.method)} · ${durationText(R.seconds * 1000)}`}
      end={R.all_dxf ? <LinkButton main download icon={<FileDown />} href={urls.download(R.all_dxf)} title="Every layout as a cut-ready DXF + index.csv">All DXF (ZIP)</LinkButton> : undefined}>
      <div className="hd-stack">
        <Figures label="Free nesting totals">
          <Total value={num(t.sheets)} label="Sheets" />
          <Total value={num(t.layouts)} label="Layouts" note="Cutting programs" />
          <Total value={num(R.blocks.length)} label="Blocks" note="Material, thickness, sheet" />
          <Total value={`${num(t.placed)} of ${num(t.pieces)}`} label="Pieces placed" tone={t.placed < t.pieces ? "warning" : undefined} />
          {R.fill && R.fill.horizon !== "none" && <Total value={num(t.filler ?? 0)} label="Filler pieces" note={R.fill.week ? `Week ${R.fill.week}'s plan` : "None offered"} />}
        </Figures>
        {R.fill?.note && <Notice tone={R.fill.week ? "info" : "warning"}>{R.fill.note}{R.fill.week ? `: ${num(t.filler ?? 0)} pieces put on the free space of these sheets. The parts list names each one's MO, so the cutting papers record it on that MO.` : "."}</Notice>}
        {R.missing.length > 0 && <Notice tone="warning"><b>{R.missing.length} line{R.missing.length > 1 ? "s were" : " was"} not nested:</b> {R.missing.map((m) => `${m.model} ${m.part} (${m.reason})`).join("; ")}</Notice>}
        {R.dxf_error && <Notice tone="danger"><Code>{R.dxf_error}</Code></Notice>}
        <div className="hd-row pg-lists">
          <Segmented label="What to list" value={list} onChange={setList} options={[
            { value: "blocks", label: `Blocks (${R.blocks.length})` }, { value: "drawings", label: `All drawings (${shots.length})` }, { value: "parts", label: `Parts placed (${parts.length})` },
          ]} />
        </div>
        {list === "blocks" && (
          <Beside name="nest-block" width={460} panel={row && (
            <SidePanel panelKey={row.block} title={`${blockNo(row)} · ${row.material} ${row.thk} mm`} sub={row.size} onClose={() => setOpen(null)} steps={{ keys, now: row.block, onGo: setOpen }}>
              <div className="hd-stack">
                {row.note && <Notice tone="warning">{row.note}</Notice>}
                <p>{num(row.sheets)} sheets · {pct(row.util_pct, 0)} used · {num(row.placed)} of {num(row.pieces)} pieces placed</p>
                <Drawings shots={shots.filter((s) => s.block === row.block)} large onOpen={setLarge} />
              </div>
            </SidePanel>
          )}>
            <DataTable name="free-blocks" {...blockTable} label="Free nesting blocks" noun={{ one: "block", other: "blocks" }} rows={R.blocks} columns={columns} rowKey={(b) => b.block} phone="cards"
              openKey={open} onOpen={(b) => setOpen(b.block)} onShown={setKeys} onExport={exportAs(`free_nesting_blocks_${R.id}`, columns)}
              note="A block is a material, a thickness and a sheet size, every model together. It opens with its drawings and DXF files." />
          </Beside>
        )}
        {list === "drawings" && (shots.length ? <AllDrawings shots={shots} onOpen={setLarge} /> : <Empty title="Nothing was nested" />)}
        {list === "parts" && <DataTable name="free-parts" {...partTable} label="Parts placed" noun={{ one: "part", other: "parts" }} rows={parts} columns={PARTS} rowKey={(p) => `${p.blk}:${p.no}`} phone="cards" pageSize={100}
          onExport={exportAs(`free_nesting_parts_${R.id}`, PARTS)} note="Each part, its block and the pieces placed; a filler part names the MO it is cut for." />}
        <DrawingWindow shots={shots} at={large} onAt={setLarge} />
      </div>
    </Section>
  );
}
