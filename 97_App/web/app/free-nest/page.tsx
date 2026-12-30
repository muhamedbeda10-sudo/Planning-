"use client";

import { memo, useMemo, useState } from "react";
import { FileDown, History, PackagePlus, Image as ImageIcon, Layers, ListPlus, Plus, Shapes, Trash2, X } from "lucide-react";
import { api, urls, type FreeBlock, type FreeJob, type FreeLine, type FreeResult } from "@/lib/api";
import { useApi, usePoll, useStored } from "@/lib/useApi";
import { num, pct, stamp } from "@/lib/format";
import { addLines, countValue, lineKey, MAX_QTY, MAX_UNITS, partLine, unitLines } from "@/lib/freeNest";
import { durationText } from "@kit/lib/domain/format";
import { RunBadge } from "@/components/Badge";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { Meter, utilColor } from "@/components/Meter";
import { Alert, Button, EmptyState, Field, FormError, IconButton, Input, Kpi, KpiStrip, Ltr, PageSection, PageTitle, SectionCard, Select } from "@/components/primitives";
import { nestTitle } from "@/components/planner/Methods";
import { DxfLink, ShotLightbox, ShotThumbs, type Shot } from "@/components/plan/NestShots";
import { Old } from "@/components/frame/Old";

// Free nesting (#378, ADR 0039): Bodor parts and quantities nested without a weekly plan, with the plan's own rows of each
// part and the plan's own nest; the drawings and the DXF files come out as on a plan's Nesting tab. Transformers only:
// the library holds the TX models' parts (LV and MB have no cutting library in the planner).
export default function Page() { return <Old><FreeNesting /></Old>; }

function FreeNesting() {
  const [lines, setLines] = useStored<FreeLine[]>("free-nest-lines", []);
  const jobs = useApi("free-jobs", api.freeJobs);
  const running = !!jobs.data?.running;
  usePoll(jobs.reload, 3000, running);
  const [open, setOpen] = useState<string | null>(null);
  const shown = open ?? jobs.data?.jobs.find((j) => j.state === "done")?.id ?? null;
  const shownJob = jobs.data?.jobs.find((j) => j.id === shown);      // a job just started shows its result once it is done
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const start = async () => {
    setBusy(true); setErr(null);
    try { const r = await api.freeStart(lines); setOpen(r.id); jobs.reload(); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  const pieces = lines.reduce((a, l) => a + l.qty, 0);

  return (
    <div className="space-y-4 sm:space-y-5">
      <PageTitle title="Free nesting" sub="Nest any Bodor parts and quantities and get the drawings and DXF files, without a plan" />
      <SectionCard icon={ListPlus} title="Parts to nest" description="Add whole units of a model, or single parts with their pieces. Material, thickness and sheet size are the plan's (ERP); nothing is written to a plan or to the machines.">
        <AddParts onAdd={(more) => setLines(addLines(lines, more))} />
        <div className="mt-3">
          <LinesGrid lines={lines} onChange={setLines} />
        </div>
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <Button variant="primary" icon={Shapes} busy={busy} busyLabel="Starting…" disabled={!lines.length || running} onClick={start}
            title={running ? "A free nesting is running; wait until it finishes" : undefined}>
            Nest {lines.length} line{lines.length === 1 ? "" : "s"} · {num(pieces)} pcs
          </Button>
        </div>
        <FormError error={err} className="mt-2" />
      </SectionCard>

      <SectionCard icon={History} title="Free nestings" description="The last 20, newest first. One runs at a time, in the background, and not while a plan is built.">
        {jobs.error ? <ErrorState detail={jobs.error} onRetry={jobs.reload} /> : !jobs.data ? <TableSkeleton rows={3} cols={7} />
          : <JobsGrid jobs={jobs.data.jobs} shown={shown} onOpen={setOpen} />}
      </SectionCard>

      {shownJob?.state === "done" && <Result key={shownJob.id} id={shownJob.id} />}
    </div>
  );
}

/** Whole units of a model (every Bodor part of one unit x N), or one part of it with its pieces. */
function AddParts({ onAdd }: { onAdd: (lines: FreeLine[]) => void }) {
  const models = useApi("free-models", api.freeModels);
  const [model, setModel] = useState("");
  const known = !!models.data?.includes(model.trim());
  const parts = useApi(known ? `free-parts:${model.trim()}` : null, () => api.freeParts(model.trim()));
  const [units, setUnits] = useState("1");
  const [pick, setPick] = useState("");
  const [pcs, setPcs] = useState("1");
  const list = parts.data?.parts ?? [];
  const part = list.find((p) => lineKey(p) === pick) ?? list[0];
  const n = countValue(units, MAX_UNITS), q = countValue(pcs);
  return (
    <div className="flex flex-wrap items-end gap-3">
      <Field label="Model" layout="stack" note={model && models.data && !known ? "Not a model of the library" : parts.error ?? (known && parts.data ? `${list.length} Bodor parts per unit` : undefined)}>
        <Input value={model} onChange={(e) => setModel(e.target.value)} list="free-models" placeholder="e.g. 14002E13M13" className="w-44 ltr" spellCheck={false} />
        <datalist id="free-models">{(models.data ?? []).map((m) => <option key={m} value={m} />)}</datalist>
      </Field>
      <Field label="Units" layout="stack" note={n === null ? `1 to ${MAX_UNITS}` : undefined}>
        <Input type="number" min={1} max={MAX_UNITS} value={units} onChange={(e) => setUnits(e.target.value)} className="w-20 tabnum" />
      </Field>
      <Button icon={PackagePlus} disabled={!known || !list.length || n === null} busy={known && parts.loading} onClick={() => onAdd(unitLines(list, n!))}>
        Add {n ?? "?"} unit{n === 1 ? "" : "s"}
      </Button>
      <span className="w-px self-stretch bg-[var(--line)] hidden sm:block" aria-hidden />
      <Field label="Part" layout="stack">
        <Select value={part ? lineKey(part) : ""} onChange={(e) => setPick(e.target.value)} disabled={!list.length} className="w-[min(30rem,80vw)]">
          {!list.length && <option value="">Pick a model first</option>}
          {list.map((p) => <option key={lineKey(p)} value={lineKey(p)}>{p.assy} · {p.part} · {p.mat} {p.thk} mm · {p.size} · {p.per_unit}/unit</option>)}
        </Select>
      </Field>
      <Field label="Pieces" layout="stack" note={q === null ? `1 to ${num(MAX_QTY)}` : undefined}>
        <Input type="number" min={1} value={pcs} onChange={(e) => setPcs(e.target.value)} className="w-20 tabnum" />
      </Field>
      <Button icon={Plus} disabled={!part || q === null} onClick={() => onAdd([partLine(part!, q!)])}>Add part</Button>
    </div>
  );
}

function LinesGrid({ lines, onChange }: { lines: FreeLine[]; onChange: (l: FreeLine[]) => void }) {
  // pieces typed by hand: the line becomes loose pieces (no longer whole units); a value that is not 1 to MAX_QTY goes back
  const set = (l: FreeLine, box: HTMLInputElement) => {
    const q = countValue(box.value);
    if (q === null) { box.value = String(l.qty); return; }
    if (q !== l.qty) onChange(lines.map((x) => (lineKey(x) === lineKey(l) ? { ...x, qty: q, units: 0 } : x)));
  };
  const cols: Col<FreeLine>[] = [
    { key: "model", label: "Model", className: "code", pin: true },
    { key: "assy", label: "Assy" },
    { key: "part", label: "Part", start: true },
    { key: "mat", label: "Material" },
    { key: "thk", label: "Thk mm", num: true },
    { key: "size", label: "Sheet", className: "code" },
    { key: "units", label: "Units", num: true, render: (l) => (l.units ? l.units : <span className="text-xs text-muted">loose</span>) },
    {
      key: "qty", label: "Pieces", num: true, noFilter: true,
      render: (l) => <Input compact type="number" min={1} defaultValue={l.qty} key={`${lineKey(l)}:${l.qty}`} aria-label={`Pieces of ${l.part}`} className="w-20 tabnum"
        onBlur={(e) => set(l, e.target)} onKeyDown={(e) => { if (e.key === "Enter") set(l, e.currentTarget); }} />,
    },
    { key: "x", label: <span className="sr-only">Remove</span>, noFilter: true, render: (l) => <IconButton icon={X} label={`Remove ${l.part}`} onClick={() => onChange(lines.filter((y) => lineKey(y) !== lineKey(l)))} /> },
  ];
  return (
    <DataGrid rows={lines} columns={cols} rowKey={lineKey} exportName="free_nesting_parts" maxHeight="420px" dense label="Parts to nest"
      emptyTitle="No parts yet" emptyHint="Add units of a model or a part above."
      toolbarEnd={lines.length ? <Button size="sm" icon={Trash2} onClick={() => onChange([])}>Clear the list</Button> : undefined} />
  );
}

function JobsGrid({ jobs, shown, onOpen }: { jobs: FreeJob[]; shown: string | null; onOpen: (id: string) => void }) {
  const cols: Col<FreeJob>[] = [
    { key: "created", label: "Started", render: (j) => <Ltr>{stamp(j.created)}</Ltr> },
    { key: "models", label: "Models", value: (j) => j.models.join(", "), className: "code", start: true },
    { key: "lines", label: "Lines", num: true },
    { key: "pieces", label: "Pieces", num: true },
    {
      key: "state", label: "State", start: true, value: (j) => j.state,
      render: (j) => j.state === "running"
        ? <span className="inline-flex flex-wrap items-center gap-2"><RunBadge status={j.state} /><span className="text-xs text-muted tabnum">{[j.elapsed_s != null && durationText(j.elapsed_s * 1000), j.progress].filter(Boolean).join(" · ")}</span></span>
        : <span className="inline-flex flex-wrap items-center gap-2"><RunBadge status={j.state} />{j.error && <span className="text-xs text-muted break-words">{j.error}</span>}{!!j.missing && <span className="text-xs text-warn-fg">{j.missing} line{j.missing > 1 ? "s" : ""} not nested</span>}</span>,
    },
    { key: "sheets", label: "Sheets", num: true, value: (j) => j.totals?.sheets ?? null },
    { key: "layouts", label: "Layouts", num: true, value: (j) => j.totals?.layouts ?? null },
    { key: "seconds", label: "Time", num: true, value: (j) => j.seconds ?? null, render: (j) => (j.seconds != null ? durationText(j.seconds * 1000) : "—") },
    { key: "open", label: <span className="sr-only">Open</span>, noFilter: true, render: (j) => j.state === "done" ? <Button size="sm" variant={j.id === shown ? "primary" : "secondary"} aria-pressed={j.id === shown} onClick={() => onOpen(j.id)}>{j.id === shown ? "Shown" : "Show"}</Button> : null },
  ];
  return <DataGrid rows={jobs} columns={cols} rowKey={(j) => j.id} exportName="free_nestings" maxHeight="340px" dense label="Free nestings" filters={false}
    emptyTitle="No free nesting yet" emptyHint="Add parts above and nest them." />;
}

const blockNo = (b: FreeBlock) => `N${String(b.i).padStart(2, "0")}`;
const blockName = (b: FreeBlock) => `${blockNo(b)} · ${b.material} ${b.thk} mm · ${b.size}`;

// memo: the jobs list is polled every 3 s while a nesting runs; the shown result does not change meanwhile
const Result = memo(function Result({ id }: { id: string }) {
  const r = useApi(`free-result:${id}`, () => api.freeResult(id));
  const [shot, setShot] = useState<number | null>(null);
  const R = r.data;
  const shots: Shot[] = useMemo(() => (R ? R.blocks.flatMap((b) => b.layouts.map((l) => ({
    src: l.image ?? "", title: blockName(b), layout: l, review: b.note || undefined,
    label: `${b.material} ${b.thk} · ${b.size} · L${l.layout}`, caption: `${blockName(b)} — L${l.layout} ×${l.sheets} · ${l.pieces} pcs`,
  }))) : []), [R]);
  if (r.error) return <ErrorState title="Could not read this free nesting" detail={r.error} onRetry={r.reload} />;
  if (!R) return <TableSkeleton rows={4} cols={6} />;
  return (
    <PageSection title={<>Result <Ltr className="text-brand-ink">{R.id}</Ltr></>} description={`${R.lines.length} lines · ${nestTitle(R.method)} · ${durationText(R.seconds * 1000)}`}
      end={R.all_dxf ? <a className="btn btn-primary btn-sm" href={urls.download(R.all_dxf)} download title="Every layout as a cut-ready DXF + index.csv"><FileDown size={14} aria-hidden />All DXF (ZIP)</a> : undefined}>
      <div className="space-y-4">
        <KpiStrip tight label="Free nesting totals">
          <Kpi label="Sheets" value={R.totals.sheets} />
          <Kpi label="Layouts" value={R.totals.layouts} sub="cutting programs" />
          <Kpi label="Blocks" value={R.blocks.length} sub="material · thk · sheet" />
          <Kpi label="Pieces placed" value={<>{num(R.totals.placed)} <span className="text-muted text-base">/ {num(R.totals.pieces)}</span></>} tone={R.totals.placed < R.totals.pieces ? "text-warn-fg" : ""} />
          {R.fill && R.fill.horizon !== "none" && <Kpi label="Filler pieces" value={num(R.totals.filler ?? 0)} sub={R.fill.week ? `week ${R.fill.week}'s plan` : "none offered"} />}
        </KpiStrip>
        {R.fill?.note && <Alert tone={R.fill.week ? "info" : "warn"}>{R.fill.note}{R.fill.week ? `: ${num(R.totals.filler ?? 0)} pieces put on the free space of these sheets. The parts list names each one's MO, so the cutting papers record it on that MO.` : "."}</Alert>}
        {R.missing.length > 0 && (
          <Alert tone="warn"><b>{R.missing.length} line{R.missing.length > 1 ? "s were" : " was"} not nested:</b> {R.missing.map((m) => `${m.model} ${m.part} (${m.reason})`).join("; ")}</Alert>
        )}
        {R.dxf_error && <Alert tone="bad"><Ltr>{R.dxf_error}</Ltr></Alert>}
        <SectionCard icon={ImageIcon} title={<>Nest drawings <span className="text-muted font-medium">· {shots.length}</span></>} description="Click a drawing to enlarge it — arrow keys move between them">
          {shots.length ? <ShotThumbs shots={shots} onShot={setShot} /> : <EmptyState compact icon={ImageIcon} title="Nothing was nested" />}
        </SectionCard>
        <SectionCard icon={Layers} title="Blocks" description="Each block = material + thickness + sheet size, every model together">
          <BlocksGrid R={R} onShot={(b) => setShot(shots.findIndex((s) => s.title === blockName(b)))} />
        </SectionCard>
        <SectionCard icon={ListPlus} title="Parts placed" description="Each part, its block and the pieces placed; a filler part names the MO it is cut for">
          <PartsGrid R={R} />
        </SectionCard>
      </div>
      <ShotLightbox shots={shots} at={shot} onAt={setShot} />
    </PageSection>
  );
});

function BlocksGrid({ R, onShot }: { R: FreeResult; onShot: (b: FreeBlock) => void }) {
  const cols: Col<FreeBlock>[] = [
    { key: "i", label: "Block", value: (b) => b.i, render: (b) => <span className="font-semibold tabnum">{blockNo(b)}</span>, pin: true },
    { key: "material", label: "Material" },
    { key: "thk", label: "Thk mm", num: true },
    { key: "size", label: "Sheet", className: "code" },
    { key: "sheets", label: "Sheets", num: true },
    {
      key: "util_pct", label: "Use %", num: true, style: { minWidth: 130 },
      render: (b) => <span className="flex items-center gap-2 min-w-[110px]"><Meter value={b.util_pct / 100} color={utilColor(b.util_pct)} className="flex-1" /><span className="tabnum font-semibold w-10 text-end">{pct(b.util_pct, 0)}</span></span>,
    },
    { key: "pieces", label: "Placed", num: true, render: (b) => <span className={`tabnum ${b.placed < b.pieces ? "text-warn-fg font-semibold" : ""}`}>{b.placed} / {b.pieces}</span> },
    { key: "img", label: "Drawings", noFilter: true, value: (b) => b.layouts.length, render: (b) => <button type="button" className="btn btn-ghost btn-sm" onClick={() => onShot(b)}><ImageIcon size={13} aria-hidden />{b.layouts.length}</button> },
    {
      key: "dxf", label: "DXF", noFilter: true, value: (b) => b.layouts.filter((l) => l.dxf).length,
      render: (b) => <span className="flex flex-wrap gap-1">{b.layouts.filter((l) => l.dxf).map((l) => <DxfLink key={l.layout} l={l} label={`L${l.layout} ×${l.sheets}`} />)}</span>,
    },
    { key: "note", label: "Note", start: true, render: (b) => (b.note ? <span className="text-xs text-warn-fg">{b.note}</span> : <span className="cell-dim">—</span>) },
  ];
  return <DataGrid rows={R.blocks} columns={cols} rowKey={(b) => b.block} exportName={`free_nesting_blocks_${R.id}`} maxHeight="480px" label="Free nesting blocks" />;
}

type PartRow = FreeBlock["parts"][number] & { blk: string };
function PartsGrid({ R }: { R: FreeResult }) {
  const rows: PartRow[] = useMemo(() => R.blocks.flatMap((b) => b.parts.map((p) => ({ ...p, blk: blockNo(b) }))), [R]);
  const cols: Col<PartRow>[] = [
    { key: "blk", label: "Block", className: "tabnum", pin: true },
    { key: "model", label: "Model", className: "code" },
    { key: "assy", label: "Assy" },
    { key: "part", label: "Part", start: true },
    { key: "size", label: "L × W mm", value: (p) => (p.L && p.W ? `${num(p.L, 1)} × ${num(p.W, 1)}` : "—") },
    { key: "qty", label: "Pieces", num: true },
    { key: "placed", label: "Placed", num: true, render: (p) => <span className={p.placed < p.qty ? "text-warn-fg font-semibold tabnum" : "tabnum"}>{p.placed}</span> },
    { key: "mo", label: "Filler for", start: true, value: (p) => p.mo || "", render: (p) => (p.mo ? <span className="whitespace-nowrap"><Ltr className="code">{p.mo}</Ltr> <span className="text-xs text-muted">due {p.due}</span></span> : <span className="cell-dim">—</span>) },
    { key: "shape", label: "Shape from", start: true, render: (p) => <span className="text-xs text-muted">{p.shape}</span> },
  ];
  return <DataGrid rows={rows} columns={cols} rowKey={(p) => `${p.blk}:${p.no}`} exportName={`free_nesting_parts_${R.id}`} maxHeight="420px" dense label="Parts placed" />;
}
