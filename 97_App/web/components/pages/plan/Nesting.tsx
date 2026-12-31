"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Download, FileDown } from "lucide-react";
import { Against, Beside, Button, Empty, Facts, Failed, Figure, Figures, Fold, Loading, Menu, Notice, Section, Segmented, SidePanel, Status, type Column } from "hadi-ui";
import { api, downloadFile, urls, type NestBlock, type NestDay, type Nesting as Read, type NestKpi, type NestPreview, type NestPull, type NestValues } from "@/lib/api";
import { fileDay, num, pct, signed } from "@/lib/format";
import { parseWays, reasonWords, shownWays, wayTitle } from "@/lib/nestWays";
import { useApi, usePoll, type Loaded } from "@/lib/useApi";
import { nestValuesBad } from "@/lib/nestValues";
import { nestingOf } from "@/lib/planBuild";
import { useToast } from "@/components/Toast";
import { Code, exportAs, LinkButton, Stale, useTable, Table } from "../bits";
import { BigFigure, Part } from "../PartSign";
import { DayPicker } from "../DayPicker";
import { ByHand, HandWaiting } from "../hand/Entry";
import { AllDrawings, Drawings, DrawingWindow, DXF_MEANS, DxfCount, dxfFiles, NotReady, OLD_FILES, type Shot } from "../nest/Drawings";
import { Batch } from "../nest/Batch";
import { Generate } from "../nest/Generate";
import { NestSettings } from "../nest/NestSettings";
import { Rough } from "../nest/Rough";
import { WaysTried } from "../nest/Ways";

// A plan's nesting. Before it is made: the way to it, the batches that go into it, and the rough one. Once made: its
// totals and files, a day's blocks, each with its drawings and DXF files beside the list, then its use against the operator's.

/** The nesting's lists by what they hold; the file keeps its own name. */
const LISTS: Record<string, string> = {
  "nest_blocks.csv": "Blocks", "nest_kpis.csv": "Use per thickness", "nest_placements.csv": "Every piece and its place", "pull_ahead.csv": "Parts pulled ahead", "remnants.csv": "Remnants and offcuts",
};

type Made = Extract<Read, { available: true }>;
/** The builds started here and the nesting settings typed here, kept by the page over its views. */
export interface NestRuns { nest: string | null; batch: string | null; settings: NestValues | null }

export function Nesting({ path, nest, preview, runs, onRuns, files }: {
  path: string; nest: Loaded<Read>; preview: Loaded<NestPreview>; runs: NestRuns; onRuns: (r: NestRuns) => void; /** the cutting files are asked for */ files?: boolean;
}) {
  const n = nest.data;
  usePoll(nest.reload, 3000, !!(n?.available && n.dxf_running));     // #376 until the DXF files are made
  if (nest.error && !n) return <Failed title="The nesting could not be read" onRetry={nest.reload}>{nest.error}</Failed>;
  if (!n) return <Loading rows={8} label="Reading the nesting" />;
  const batch = <Batch path={path} run={runs.batch} onRun={(id) => onRuns({ ...runs, batch: id })} />;
  const stale = nest.error && <Stale what="The nesting" of={nest} />;
  if (n.available) return <>{stale}<Done path={path} n={n} files={files} onStarted={nest.reload}>{batch}</Done></>;
  return (
    <>
      {stale}
      <div className="pg-nest-first"><FirstNesting path={path} reason={n.reason} preview={preview} runs={runs} onRuns={onRuns} />{batch}</div>
      <Rough path={path} preview={preview} />
    </>
  );
}

/** The way to a plan's nesting: its days, and the settings it is made with (kept when it starts, or without it for the next build). */
function FirstNesting({ path, reason, preview, runs, onRuns }: { path: string; reason: string; preview: Loaded<NestPreview>; runs: NestRuns; onRuns: (r: NestRuns) => void }) {
  const settings = useApi("nest_settings", api.nestSettings), values = runs.settings ?? settings.data?.values ?? null;
  const status = useApi("status", api.runStatus);      // a build that runs reads them: they are not changed under it
  usePoll(status.reload, 15000, true);
  // a nesting of this very plan runs already (a build that went on by itself, or another screen): it shows in place of the button
  const going = nestingOf(status.data?.runs, path);
  useEffect(() => { if (going && runs.nest !== going) onRuns({ ...runs, nest: going }); }, [going, runs, onRuns]);
  return (
    <div className="hd-stack">
      {going ? <Notice tone="info">This plan is being nested now; it goes on if you leave the page.</Notice> : <Notice tone="warning"><b>No nesting for this plan.</b> {reason}</Notice>}
      <Part sign="laser" title="Generate the nesting" note="The same plan again with sheet drawings: the same inputs, backlog and days. About 5 to 15 minutes; the page can be left meanwhile.">
        <Generate path={path} days={preview.data?.days ?? []} values={runs.settings ?? null} bad={nestValuesBad(values, settings.data?.schema ?? [])} run={runs.nest}
          onRun={(id) => { onRuns({ ...runs, nest: id }); settings.reload(); status.reload(); }}>
          <NestSettings settings={settings} value={values} onChange={(v) => onRuns({ ...runs, settings: v })} running={!!status.data?.running} />
        </Generate>
      </Part>
    </div>
  );
}

function Done({ path, n, files, onStarted, children }: { path: string; n: Made; files?: boolean; onStarted: () => void; children: React.ReactNode }) {
  const [day, setDay] = useState<string>();
  const head = useRef<HTMLDivElement>(null);
  useEffect(() => { if (files) head.current?.scrollIntoView({ block: "start" }); }, [files]);
  const cur = n.days.find((d) => d.day === day) ?? n.days[0];
  // what a person looks at stays from day to day; what is open is that day's
  const [list, setList] = useState("blocks");
  const tables = { blocks: useTable(), pulls: useTable() };
  const layouts = n.days.flatMap((d) => d.blocks.flatMap((b) => b.layout_list));
  const t = n.total, toast = useToast(), zip = Object.entries(n.files).find(([name]) => name.endsWith(".zip"));
  const lists = Object.entries(n.files).filter(([name]) => !name.endsWith(".zip")).map(([name, p]) => ({ label: LISTS[name] ?? name, icon: <FileDown />, onSelect: () => void downloadFile(urls.download(p), name).catch((e: Error) => toast(e.message, true)) }));
  return (
    <>
      {n.warnings.map((w) => <Notice key={w} tone="warning"><Code>{w}</Code></Notice>)}
      {!n.days.some((d) => d.blocks.some((b) => b.layout_list.some((l) => l.dxf))) && (
        <MakeDxf path={path} running={!!n.dxf_running} failed={n.warnings.some((w) => w.startsWith("DXF export failed"))} old={n.dxf_old} onStarted={onStarted} />
      )}
      {!n.true_shapes && <Notice tone="warning">No true shapes are known for this nesting: its parts may be laid as rectangles, which can take more sheets.</Notice>}
      <HandWaiting nest={path} />
      <NotReady layouts={layouts} />
      <div ref={head} className="pg-at"><Part sign="sheet" title="Nesting of the whole plan" end={<span className="hd-row">
        {lists.length > 0 && <Menu align="end" trigger={<Button icon={<FileDown />} title="The nesting's lists">Lists, CSV</Button>} items={lists} />}
        {zip && dxfFiles(layouts) > 0 && <LinkButton download main icon={<Download />} href={urls.download(zip[1])} title="The cutting files that are ready for the machine, of every day">Ready DXF, {dxfFiles(layouts)} of {layouts.length} (ZIP)</LinkButton>}
      </span>}>
        <div className="hd-stack">
          <ul className="pg-bigs" aria-label="Nesting totals">
            <BigFigure value={num(t.issue_sheets)} label="Sheets issued" note={`Net ${num(t.net_sheets, 1)}`} />
            {t.drawn_sheets !== t.expected_sheets && <BigFigure hue={1} value={num(t.drawn_sheets)} label="Sheets drawn" note={`${num(t.expected_sheets)} expected`} />}
            <BigFigure hue={2} value={pct(t.util_drawn_pct)} label="Plate use" share={t.util_drawn_pct === null ? null : t.util_drawn_pct / 100} note={`Of the drawn sheets. ${pct(t.util_issued_pct)} of the issued`} tone={t.util_drawn_pct !== null && t.util_drawn_pct < 70 ? "warning" : undefined} />
            <BigFigure hue={3} value={num(t.layouts)} label="Cutting programs" note={`In ${num(t.blocks)} blocks`} />
            <BigFigure hue={4} value={num(t.pieces)} label="Pieces" note={`${num(t.pull_pieces)} pulled ahead, ${num(t.pull_sheets)} sheets`} />
            <BigFigure hue={5} value={num(t.review)} label="Needs review" tone={t.review ? "warning" : undefined} />
            <BigFigure hue={1} value={num(t.remnant_sheets)} label="Remnants" note={`${num(t.offcuts)} offcuts`} />
          </ul>
        </div>
      </Part></div>
      {cur && (
        <Part sign="laser" hue={1} title={`Nested on ${cur.day}`} end={cur.dxf_zip && dxfFiles(cur.blocks.flatMap((b) => b.layout_list)) > 0 ? <LinkButton download icon={<FileDown />} href={urls.download(cur.dxf_zip)} title="The cutting files of this day that are ready for the machine, and the list of all">Ready DXF of the day (ZIP)</LinkButton> : undefined}>
          <div className="hd-stack">
            {n.days.length > 1 && <DayPicker days={n.days.map((d) => d.day)} value={cur.day} onChange={setDay} sub={(d) => { const x = n.days.find((y) => y.day === d)!.summary; return `${x.issue_sheets} sheets · ${pct(x.util_drawn_pct, 0)}`; }} />}
            <Day key={cur.day} path={path} d={cur} only={n.days.length === 1} list={list} onList={setList} tables={tables} />
          </div>
        </Part>
      )}
      <Use rows={n.kpis ?? []} />
      {children}
    </>
  );
}

// ---------------------------------------------------------------- use against the operator

const size = (r: NestKpi) => `${r.material} ${r.thk_mm} mm · ${r.sheet}`;
const USE: Column<NestKpi>[] = [
  { id: "material", header: "Material", pinned: true, width: 120, value: (r) => r.material },
  { id: "thk_mm", header: "Thickness (mm)", kind: "number", width: 130, value: (r) => r.thk_mm ?? 0 },
  { id: "sheet", header: "Sheet", width: 120, value: (r) => r.sheet },
  { id: "blocks", header: "Blocks", kind: "number", width: 85, value: (r) => r.blocks },
  { id: "sheets", header: "Drawn", kind: "number", width: 85, value: (r) => r.sheets },
  { id: "use_pct", header: "Use %", kind: "number", width: 150, value: (r) => r.use_pct, bar: { to: 100 } },
  { id: "operator_pct", header: "Operator %", kind: "number", width: 120, value: (r) => r.operator_pct, about: (r) => (r ? { source: r.operator_source } : { counts: "The operator's own nests of the same material, thickness and sheet. A dash: that sheet was never nested." }) },
  { id: "diff_pts", header: "Difference (points)", kind: "number", width: 150, value: (r) => r.diff_pts, cell: (r) => (r.diff_pts === null ? undefined : <Diff v={r.diff_pts} />) },
  { id: "weak_sheets", header: "Weak sheets", kind: "number", width: 120, value: (r) => r.weak_sheets, paleZero: true },
  { id: "programs", header: "Programs", kind: "number", width: 105, value: (r) => r.programs },
];
const Diff = ({ v }: { v: number }) => <b data-tone={v < 0 ? "warning" : "success"}>{signed(v, 1)}</b>;

/** #465 the nesting's use per thickness and sheet size beside the operator's average for the same sheet (nest_kpis.csv). */
function Use({ rows }: { rows: NestKpi[] }) {
  const table = useTable();
  const all = rows.find((r) => r.material === "all");
  if (!all) return <Notice tone="info">This nesting was made before the use per thickness was kept. Generate the nesting again to see it beside the operator&apos;s average.</Notice>;
  const parts = rows.filter((r) => r !== all), held = parts.filter((r) => r.operator_pct !== null), under = held.filter((r) => (r.diff_pts ?? 0) < 0).length;
  const some = all.compared_sheets > 0 && all.compared_sheets < all.sheets;      // the operator nested some of the sheets only
  return (
    <Part sign="transformer" hue={2} title="Use against the operator" note={<>
      Use is the parts&apos; area over the drawn sheets&apos; area. The operator&apos;s is that of their own nests of the same material, thickness and sheet.
      {some && <> Use, operator and difference cover the {all.compared_sheets} of {all.sheets} sheets he has nested; the use of all sheets is the plate use above.</>} {all.note}.
    </>}>
      <div className="hd-stack">
        <Figures label="Use against the operator">
          <Figure value={pct(all.compared_use_pct ?? all.use_pct)} label="Use" />
          <Figure value={pct(all.operator_pct)} label="Operator" how={{ source: all.operator_source }} />
          <Figure value={all.diff_pts === null ? "—" : signed(all.diff_pts, 1)} label="Difference (points)" tone={all.diff_pts === null ? undefined : all.diff_pts < 0 ? "warning" : "success"} />
          <Figure value={num(all.weak_sheets)} label="Weak sheets" tone={all.weak_sheets ? "warning" : undefined} />
        </Figures>
        {held.length > 0 && <Against title={under ? `Under the operator's use on ${under} of ${held.length} sheet sizes he has nested` : "On no sheet size under the operator's use"} words={{ actual: "This nesting", plan: "Operator" }}
          items={[...held].sort((a, b) => (a.diff_pts ?? 0) - (b.diff_pts ?? 0)).map((r) => ({ label: size(r), actual: r.use_pct, plan: r.operator_pct, unit: "%", better: "more" }))} />}
        <Fold title="Use per thickness, every sheet size" count={parts.length}>
          <Table {...table} label="Use per thickness" noun={{ one: "sheet size", other: "sheet sizes" }} rows={parts} columns={USE} rowKey={size} phone="cards" onExport={exportAs("nest_use_per_thickness", USE)} />
        </Fold>
      </div>
    </Part>
  );
}

/** #376 a nesting with no DXF files (made before the DXF export of 08-12, or the export failed): make them from this nesting.
 *  Nothing is nested again; the files appear in the blocks, the day ZIPs and ALL_DXF.zip when it ends. */
function MakeDxf({ path, running, failed, old, onStarted }: { path: string; running: boolean; failed: boolean; onStarted: () => void; /** made before 31-12 */ old?: boolean }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    try { await api.makeDxf(path); onStarted(); } catch (e) { toast((e as Error).message, true); } finally { setBusy(false); }
  };
  return (
    <Notice tone={failed ? "danger" : "info"} action={<Button variant="main" icon={<FileDown />} busy={busy || running} onClick={go}>{busy || running ? "Making DXF files" : failed ? "Try again" : "Make DXF files"}</Button>}>
      <b>No cutting files for this nesting.</b> {old ? OLD_FILES : "It was made before the DXF export, or the export failed."} Make them from this nesting with today&apos;s drawings: nothing is nested again and no figure changes.
    </Notice>
  );
}

// ---------------------------------------------------------------- a day

// in the order of the file, as people know it
const BLOCKS: Column<NestBlock>[] = [
  { id: "machine", header: "Block", pinned: true, width: 145, value: (b) => b.machine, cell: (b) => <b>{b.tab.split(" ")[1]} · {b.machine}</b> },
  { id: "material", header: "Material", width: 95, value: (b) => b.material },
  { id: "thk_mm", header: "Thk mm", kind: "number", width: 75, value: (b) => b.thk_mm },
  { id: "sheet", header: "Sheet", width: 95, value: (b) => b.sheet },
  { id: "net_sheets", header: "Net", kind: "number", width: 65, value: (b) => b.net_sheets },
  { id: "issue_sheets", header: "Issued", kind: "number", width: 75, value: (b) => b.issue_sheets, cell: (b) => <b>{b.issue_sheets}{b.raised_from_net && <span data-tone="warning">*</span>}</b>, about: (b) => (b?.raised_from_net ? { counts: b.raised_from_net } : null) },
  { id: "expected_sheets", header: "Expected", kind: "number", width: 90, value: (b) => b.expected_sheets },
  { id: "drawn_sheets", header: "Drawn", kind: "number", width: 70, value: (b) => b.drawn_sheets },
  { id: "layouts", header: "Layouts", kind: "number", width: 80, value: (b) => b.layouts },
  { id: "pieces", header: "Pieces", kind: "number", width: 70, value: (b) => b.pieces },
  { id: "drawing_util_pct", header: "Use %", kind: "number", width: 110, value: (b) => b.drawing_util_pct, bar: { to: 100 }, about: (b) => (b ? { counts: `Drawing ${pct(b.drawing_util_pct)}, used ${pct(b.util_used_pct)}`, source: b.util_source } : null) },
  { id: "remnant_sheets", header: "Remnants", kind: "number", width: 105, value: (b) => b.remnant_sheets, cell: (b) => `${b.remnant_sheets || "—"}${b.offcuts ? ` +${b.offcuts} off` : ""}` },
  { id: "review", header: "Review", width: 95, value: (b) => (b.review ? b.review_text || "review" : ""), cell: (b) => (b.review ? <Status tone="warning">Review</Status> : <Status tone="success">OK</Status>) },
  { id: "img", header: "Drawings", kind: "number", width: 95, hidden: true, filterable: false, value: (b) => b.images.length },
  { id: "dxf", header: "DXF", kind: "number", width: 164, filterable: false, value: (b) => dxfFiles(b.layout_list), cell: (b) => <span className="pg-wrap"><DxfCount layouts={b.layout_list} /></span>, about: DXF_MEANS },
];
// on the page what wants a look, and the files, stand first; a layout is a drawing, so their count starts hidden
const FIRST = ["machine", "material", "thk_mm", "sheet", "review", "dxf", "issue_sheets"];
const SEEN = [...FIRST.map((id) => BLOCKS.find((c) => c.id === id)!), ...BLOCKS.filter((c) => !FIRST.includes(c.id))];
type Pull = NestPull & { n: number };
const PULLS: Column<Pull>[] = [
  { id: "from_day", header: "From day", pinned: true, width: 115, value: (p) => p.from_day },
  { id: "machine", header: "Machine", width: 105, value: (p) => p.machine },
  { id: "material", header: "Material", width: 120, value: (p) => `${p.material} ${p.thk_mm}` },
  { id: "sheet", header: "Sheet", width: 120, value: (p) => p.sheet },
  { id: "model", header: "Model", width: 150, value: (p) => p.model, cell: (p) => <b>{p.model}</b> },
  { id: "assy", header: "Assembly", width: 110, value: (p) => p.assy },
  { id: "part", header: "Part", width: 320, value: (p) => p.part },
  { id: "pieces", header: "Pieces", kind: "number", width: 95, value: (p) => p.pieces, total: "sum" },
  { id: "sheets", header: "Sheets", kind: "number", width: 95, value: (p) => p.sheets },
];

/** `only`: the nesting has no other day, and its totals above are this day's figures. */
function Day({ path, d, only, list, onList, tables }: { path: string; d: NestDay; only: boolean; list: string; onList: (v: string) => void; tables: Record<"blocks" | "pulls", ReturnType<typeof useTable>> }) {
  const [open, setOpen] = useState<string | null>(null);
  const [shown, setShown] = useState<string[]>([]);
  const [large, setLarge] = useState<string | null>(null);
  const s = d.summary;
  const shots = useMemo<Shot[]>(() => d.blocks.flatMap((b) => b.layout_list.map((layout) => ({
    block: b.tab, words: `${b.machine} · ${b.material} ${b.thk_mm} mm · ${b.sheet}`, layout, review: b.review ? b.review_text || "look at this block" : undefined,
  }))), [d]);
  const drawn = shots.filter((x) => x.layout.image);
  const pulled = useMemo(() => d.pulls_in.map((p, n) => ({ ...p, n })), [d]);
  const row = d.blocks.find((b) => b.tab === open);
  return (
    <>
      {!only && <ul className="pg-bigs" aria-label={`Nesting ${d.day}`}>
        <BigFigure value={num(s.issue_sheets)} label="Sheets issued" note={`Net ${num(s.net_sheets, 1)}`} />
        {s.drawn_sheets !== s.expected_sheets && <BigFigure hue={1} value={num(s.drawn_sheets)} label="Sheets drawn" note={`${num(s.expected_sheets)} expected`} />}
        <BigFigure hue={2} value={pct(s.util_drawn_pct)} label="Plate use" share={s.util_drawn_pct === null ? null : s.util_drawn_pct / 100} note={`Of the drawn sheets. ${pct(s.util_issued_pct)} of the issued`} />
        <BigFigure hue={3} value={num(s.pieces)} label="Pieces" note={`In ${num(s.blocks)} blocks`} />
        <BigFigure hue={4} value={num(s.review)} label="Needs review" tone={s.review ? "warning" : undefined} />
        <BigFigure hue={5} value={num(s.remnant_sheets)} label="Remnants" note={`${num(s.offcuts)} offcuts`} />
      </ul>}
      {d.images_overwritten && <Notice tone="warning">The drawings for this day were overwritten by another day with the same first 3 letters (build naming), so they are not shown.</Notice>}
      <div className="hd-row pg-lists">
        <Segmented label="What to list" value={list} onChange={onList} options={[
          { value: "blocks", label: `Blocks (${d.blocks.length})` },
          { value: "drawings", label: `All drawings (${drawn.length})` },
          { value: "pulls", label: `Pulled ahead (${pulled.length})` },
        ]} />
      </div>
      {list === "blocks" && (
        <Beside name="nest-block" width={460} panel={row && (
          <SidePanel panelKey={row.tab} title={`${row.machine} · ${row.material} ${row.thk_mm} mm`} sub={row.sheet} onClose={() => setOpen(null)} steps={{ keys: shown, now: row.tab, onGo: setOpen }}>
            <OneBlock nest={path} b={row} shots={shots.filter((x) => x.block === row.tab)} onOpen={setLarge} />
          </SidePanel>
        )}>
          <Table name="nest-blocks" {...tables.blocks} label="Nesting blocks" noun={{ one: "block", other: "blocks" }} rows={d.blocks} columns={SEEN} keep={["issue_sheets", "remnant_sheets", "dxf", "review"]} rowKey={(b) => b.tab} rowTone={(b) => (b.review ? "warning" : undefined)} phone="cards" full
            openKey={open} onOpen={(b) => setOpen(b.tab)} onShown={setShown} onExport={exportAs(`nest_blocks_${fileDay(d.day)}`, BLOCKS)} note="A block is a machine, a material, a thickness and a sheet size. It opens with its drawings and DXF files." />
        </Beside>
      )}
      {list === "drawings" && (drawn.length ? <AllDrawings shots={drawn} nest={path} onOpen={setLarge} /> : <Empty title="No drawings for this day" />)}
      {list === "pulls" && <Table name="nest-pulls" {...tables.pulls} label="Parts pulled ahead into this day" noun={{ one: "part", other: "parts" }} rows={pulled} columns={PULLS} rowKey={(p) => String(p.n)} phone="cards" pageSize={100}
        none={pulled.length ? undefined : "No part was pulled ahead into this day."} onExport={exportAs(`pull_ahead_${fileDay(d.day)}`, PULLS)} />}
      <DrawingWindow shots={shots} nest={path} at={large} onAt={setLarge} />
    </>
  );
}

function OneBlock({ nest, b, shots, onOpen }: { nest: string; b: NestBlock; shots: Shot[]; onOpen: (id: string) => void }) {
  const ways = shownWays(parseWays(b.ways ?? ""), b.way ?? "", b.way_programs);
  return (
    <div className="hd-stack">
      <ByHand nest={nest} block={b.tab} />
      {b.review && <Notice tone="warning"><b>Review.</b> <Code>{b.review_text}</Code></Notice>}
      <Facts items={[
        { label: "Sheets", value: `${b.issue_sheets} issued, net ${num(b.net_sheets)}` },
        ...(b.raised_from_net ? [{ label: "Raised from net", value: b.raised_from_net }] : []),
        { label: "Drawn", value: `${b.drawn_sheets} of ${b.expected_sheets} expected, in ${b.layouts} layouts` },
        ...(b.way && ways.length ? [{ label: "Way taken", value: wayTitle(b.way) }] : []),
        ...(b.programs_cut === undefined ? [] : [{ label: "Programs as cut", value: num(b.programs_cut) }]),
        ...(b.choice && ways.length ? [{ label: "Why", value: <Code>{reasonWords(b.choice)}</Code> }] : []),
        { label: "Use", value: `Drawing ${pct(b.drawing_util_pct)}, used ${pct(b.util_used_pct)}` },
        { label: "From", value: b.util_source },
        { label: "Pieces", value: `${num(b.pieces)}${b.pulled_in_pieces ? `, ${num(b.pulled_in_pieces)} pulled ahead` : ""}` },
        { label: "Remnants", value: `${b.remnant_sheets || "None"}${b.offcuts ? `, ${b.offcuts} offcuts` : ""}` },
      ]} />
      {ways.length > 0 && (
        <Section level={3} title="The ways that were tried" note="Before pieces of later days were added">
          <WaysTried ways={ways} />
        </Section>
      )}
      <Section level={3} title={`Drawings and DXF files (${shots.length})`}>
        {shots.length ? <Drawings shots={shots} nest={nest} large onOpen={onOpen} /> : <p className="hd-muted">No drawings for this block.</p>}
      </Section>
    </div>
  );
}
