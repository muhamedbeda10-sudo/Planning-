"use client";

import { memo, useMemo, useState } from "react";
import { FileDown } from "lucide-react";
import { Beside, Button, DataTable, Empty, Failed, Loading, Notice, Section, Segmented, SidePanel, type Column } from "hadi-ui";
import { Code, exportAs, LinkButton, useTable } from "@/components/pages/bits";
import { Assembly, BigFigure, Part } from "@/components/pages/PartSign";
import { ByHand } from "@/components/pages/hand/Entry";
import { api, urls, type FreeBlock, type FreeResult } from "@/lib/api";
import { durationText, num, pct } from "@/lib/format";
import { unitsOf, wishText } from "@/lib/freeNest";
import { nestTitle } from "@/lib/planInputs";
import { parseWays, reasonWords, shownWays, wayTitle } from "@/lib/nestWays";
import { useApi } from "@/lib/useApi";
import { AllDrawings, Drawings, DrawingWindow, DXF_MEANS, DxfCount, dxfFiles, NotReady, OLD_FILES, type Shot } from "./Drawings";
import { DraftNotice } from "./Draft";
import { Operators } from "./Operators";
import { StockResult } from "./Stock";
import { WaysTried } from "./Ways";

// ---------------------------------------------------------------- a result

const blockNo = (b: FreeBlock) => `N${String(b.i).padStart(2, "0")}`;
type PartRow = FreeBlock["parts"][number] & { blk: string };
const PARTS: Column<PartRow>[] = [
  { id: "blk", header: "Block", pinned: true, width: 90, value: (p) => p.blk },
  { id: "model", header: "Model", width: 150, value: (p) => p.model, cell: (p) => <b>{p.model}</b> },
  { id: "assy", header: "Assembly", width: 110, value: (p) => p.assy, cell: (p) => <Assembly of={p.assy} /> },
  { id: "part", header: "Part", width: 300, value: (p) => p.part },
  { id: "size", header: "Length × width (mm)", width: 170, value: (p) => (p.L && p.W ? `${num(p.L, 1)} × ${num(p.W, 1)}` : "—") },
  { id: "qty", header: "Pieces", kind: "number", width: 90, value: (p) => p.qty },
  { id: "placed", header: "Placed", kind: "number", width: 90, value: (p) => p.placed, cell: (p) => (p.placed < p.qty ? <b data-tone="warning">{p.placed}</b> : p.placed) },
  { id: "mo", header: "Order", width: 210, value: (p) => p.mo || (p.order != null ? `Order ${p.order + 1}` : ""), cell: (p) => (p.order != null || p.mo ? <>{p.order != null && <b>{p.order + 1}{p.mo ? " " : ""}</b>}{p.mo}{p.due && <span className="hd-muted"> due {p.due}</span>}</> : "—"), about: { counts: "The order the pieces are cut for: its number in the list of orders and on the drawings, and its MO" } },
  { id: "shape", header: "Shape from", width: 180, value: (p) => p.shape },
];

// memo: the trials list is polled every 3 s while a nesting runs; the shown result does not change meanwhile
export const Result = memo(function Result({ id }: { id: string }) {
  const r = useApi(`free-result:${id}`, () => api.freeResult(id));
  if (r.error) return <Failed title="This trial could not be read" onRetry={r.reload}>{r.error}</Failed>;
  if (!r.data) return <Loading rows={6} label="Reading the result" />;
  return <Shown R={r.data} />;
});

function Shown({ R }: { R: FreeResult }) {
  const [list, setList] = useState("drawings");
  const [open, setOpen] = useState<string | null>(null);
  const [keys, setKeys] = useState<string[]>([]);
  const [large, setLarge] = useState<string | null>(null);
  const blockTable = useTable(), partTable = useTable();
  const t = R.totals;
  const shots = useMemo<Shot[]>(() => R.blocks.flatMap((b) => b.layouts.map((layout) => ({ block: b.block, words: `${blockNo(b)} · ${b.material} ${b.thk} mm · ${b.size}`, layout, review: b.note || undefined }))), [R]);
  const parts = useMemo<PartRow[]>(() => R.blocks.flatMap((b) => b.parts.map((p) => ({ ...p, blk: blockNo(b) }))), [R]);
  const row = R.blocks.find((b) => b.block === open);
  const columns: Column<FreeBlock>[] = [
    { id: "i", header: "Block", pinned: true, width: 104, value: (b) => b.i, cell: (b) => <b>{blockNo(b)}</b> },
    { id: "material", header: "Material", width: 100, value: (b) => b.material },
    { id: "thk", header: "Thickness (mm)", kind: "number", width: 122, value: (b) => b.thk },
    { id: "size", header: "Sheet", width: 104, value: (b) => b.size },
    { id: "sheets", header: "Sheets", kind: "number", width: 76, value: (b) => b.sheets },
    { id: "util_pct", header: "Use %", kind: "number", width: 124, value: (b) => b.util_pct, bar: { to: 100 } },
    { id: "pieces", header: "Placed", kind: "number", width: 100, value: (b) => b.pieces, cell: (b) => (b.placed < b.pieces ? <b data-tone="warning">{b.placed} / {b.pieces}</b> : `${b.placed} / ${b.pieces}`) },
    { id: "img", header: "Drawings", kind: "number", width: 95, filterable: false, value: (b) => b.layouts.length },
    { id: "dxf", header: "DXF", kind: "number", width: 164, filterable: false, value: (b) => dxfFiles(b.layouts), cell: (b) => <span className="pg-wrap"><DxfCount layouts={b.layouts} /></span>, about: DXF_MEANS },
    { id: "note", header: "Note", width: 200, value: (b) => b.note, cell: (b) => (b.note ? <span data-tone="warning">{b.note}</span> : "—") },
  ];
  const layouts = R.blocks.flatMap((b) => b.layouts);
  return (
    <Part sign="laser" title={`Result ${R.id}`} note={`${R.lines.length} line${R.lines.length === 1 ? "" : "s"} · ${nestTitle(R.method)} · ${durationText(R.seconds * 1000)}`}
      end={R.all_dxf && dxfFiles(layouts) > 0 ? <LinkButton main download icon={<FileDown />} href={urls.download(R.all_dxf)} title="The cutting files that are ready for the machine, and the list of all">Ready DXF, {dxfFiles(layouts)} of {layouts.length} (ZIP)</LinkButton> : undefined}>
      <div className="hd-stack">
        <ul className="pg-bigs" aria-label="Trial totals">
          <BigFigure label="Sheets" value={num(t.sheets)} note={`${num(R.blocks.length)} block${R.blocks.length === 1 ? "" : "s"}: material, thickness, sheet`} />
          <BigFigure hue={1} label="Programs" value={num(t.layouts)} note="Different layouts to cut" />
          {t.use_pct != null && <BigFigure hue={4} label="Plate used" value={pct(t.use_pct, 1)} share={t.use_pct / 100} />}
          <BigFigure hue={3} label="Pieces placed" value={num(t.placed)} note={`of ${num(t.pieces)}`} share={t.pieces ? t.placed / t.pieces : null} tone={t.placed < t.pieces ? "warning" : undefined} />
          {R.fill && R.fill.horizon !== "none" && <BigFigure hue={5} label="Filler pieces" value={num(t.filler ?? 0)} note={R.fill.week ? `Week ${R.fill.week}'s plan` : "None offered"} />}
        </ul>
        {R.fill?.note && <Notice tone={R.fill.week ? "info" : "warning"}>{R.fill.note}{R.fill.week ? `: ${num(t.filler ?? 0)} pieces put on the free space of these sheets. The parts list names each one's MO, so the cutting papers record it on that MO.` : "."}</Notice>}
        <StockResult R={R} />
        {!!R.orders?.length && <OrdersCut R={R} />}
        {!!R.wishes?.length && <WishCost R={R} />}
        {Object.entries(R.draft ?? {}).map(([m, d]) => <DraftNotice key={m} model={m} d={d} />)}
        {R.missing.length > 0 && <Notice tone="warning"><b>{R.missing.length} line{R.missing.length > 1 ? "s were" : " was"} not nested:</b> {R.missing.map((m) => `${m.model} ${m.part} (${m.reason})`).join("; ")}</Notice>}
        {R.dxf_old ? <Notice tone="warning"><b>No cutting files of this nesting.</b> {OLD_FILES} Nest it again.</Notice> : <NotReady layouts={layouts} />}
        {R.dxf_error && <Notice tone="danger"><Code>{R.dxf_error}</Code></Notice>}
        <div className="hd-row pg-lists">
          <Segmented label="What to list" value={list} onChange={setList} options={[
            { value: "drawings", label: `Drawings (${shots.length})` }, { value: "blocks", label: `Blocks (${R.blocks.length})` }, { value: "parts", label: `Parts placed (${parts.length})` },
          ]} />
        </div>
        {list === "blocks" && (
          <Beside name="nest-block" width={460} panel={row && (
            <SidePanel panelKey={row.block} title={`${blockNo(row)} · ${row.material} ${row.thk} mm`} sub={row.size} onClose={() => setOpen(null)} steps={{ keys, now: row.block, onGo: setOpen }}>
              <OneBlock key={row.block} nest={R.id} b={row} shots={shots.filter((s) => s.block === row.block)} />
            </SidePanel>
          )}>
            <DataTable name="free-blocks" {...blockTable} label="Trial blocks" noun={{ one: "block", other: "blocks" }} rows={R.blocks} columns={columns} rowKey={(b) => b.block} phone="cards"
              openKey={open} onOpen={(b) => setOpen(b.block)} onShown={setKeys} onExport={exportAs(`trial_blocks_${R.id}`, columns)}
              note="A block opens with its drawings and DXF files." />
          </Beside>
        )}
        {list === "drawings" && (shots.length ? <AllDrawings first={8} shots={shots} nest={R.id} onOpen={setLarge} /> : <Empty title="Nothing was nested" />)}
        {list === "parts" && <DataTable name="free-parts" {...partTable} label="Parts placed" noun={{ one: "part", other: "parts" }} rows={parts} columns={PARTS} rowKey={(p) => `${p.blk}:${p.no}`} phone="cards" pageSize={100}
          onExport={exportAs(`trial_parts_${R.id}`, PARTS)} note="Each part, its block, the pieces placed and the order they are cut for." />}
        <DrawingWindow shots={shots} nest={R.id} at={large} onAt={setLarge} />
        <Operators ids={[R.id]} />
      </div>
    </Part>
  );
}

type Cut = NonNullable<FreeResult["orders"]>[number] & { no: number };
/** Each order of the trial: what of it lies on these sheets and what is still to cut. */
function OrdersCut({ R }: { R: FreeResult }) {
  const table = useTable();
  const rows: Cut[] = R.orders!.map((o, i) => ({ ...o, no: i + 1 }));
  const left = (o: Cut) => o.left.map((x) => `${x.qty} × ${x.part} (${x.thk} mm)`).join("; ");
  const columns: Column<Cut>[] = [
    { id: "no", header: "Order", pinned: true, width: 190, value: (o) => o.no, cell: (o) => <b>{o.no}: {o.model} {o.mo}</b> },
    { id: "units", header: "Units", width: 120, value: (o) => unitsOf(o) },
    { id: "role", header: "Role", width: 140, value: (o) => (o.role === "fill" ? "Fills free room" : "Must be complete") },
    { id: "placed", header: "Pieces placed", kind: "number", width: 124, value: (o) => o.placed, cell: (o) => (o.placed < o.pieces && o.role === "whole" ? <b data-tone="warning">{num(o.placed)} of {num(o.pieces)}</b> : `${num(o.placed)} of ${num(o.pieces)}`) },
    { id: "left", header: "Still to cut", width: 180, value: left, cell: (o) => (o.left.length ? <details><summary>{num(o.pieces - o.placed)} pcs of {o.left.length} part{o.left.length === 1 ? "" : "s"}</summary><span className="pg-wrap">{left(o)}</span></details> : "Nothing") },
  ];
  return <DataTable name="trial-orders" {...table} label="Orders of the trial" noun={{ one: "order", other: "orders" }} rows={rows} columns={columns} rowKey={(o) => String(o.no)} phone="cards" zoom={false} onExport={exportAs(`trial_orders_${R.id}`, columns)} />;
}

type Cost = NonNullable<FreeResult["wishes"]>[number];
/** What each wish costs: the sheets of its thicknesses with it, and without it. */
function WishCost({ R }: { R: FreeResult }) {
  const table = useTable();
  const columns: Column<Cost>[] = [
    { id: "wish", header: "Wish", pinned: true, width: 300, value: (w) => wishText(w), cell: (w) => <span className="pg-wrap">{wishText(w)}</span> },
    { id: "sheets", header: "Sheets with it", kind: "number", width: 124, value: (w) => w.sheets },
    { id: "without", header: "Without it", kind: "number", width: 110, value: (w) => w.without },
    { id: "cost", header: "Cost", kind: "number", width: 140, value: (w) => w.cost, cell: (w) => <b data-tone={w.cost > 0 ? "warning" : undefined}>{w.cost > 0 ? `${w.cost} sheet${w.cost === 1 ? "" : "s"} more` : w.cost < 0 ? `${-w.cost} fewer` : "Nothing"}</b> },
    { id: "said", header: "Note", width: 320, hidden: !R.wishes!.some((w) => w.said), value: (w) => w.said, cell: (w) => (w.said ? <span className="pg-wrap" data-tone="warning">{w.said}</span> : "—") },
  ];
  return <DataTable name="trial-wishes" {...table} label="What the wishes cost" noun={{ one: "wish", other: "wishes" }} rows={R.wishes!} columns={columns} rowKey={(w) => wishText(w)} phone="cards" zoom={false} />;
}

/** A block beside the list: its figures, the ways that were tried and its drawings. A way that was not taken and has drawings
 *  shows them in place of the taken one's, without cutting files. */
function OneBlock({ nest, b, shots }: { nest: string; b: FreeBlock; shots: Shot[] }) {
  const [other, setOther] = useState<number | null>(null);
  const [large, setLarge] = useState<string | null>(null);
  const ways = shownWays(parseWays(b.ways ?? ""), b.way ?? "", b.way_programs);
  const way = other === null ? undefined : b.others?.[other];
  const words = `${blockNo(b)} · ${b.material} ${b.thk} mm · ${b.size}`;
  const shown: Shot[] = way ? way.layouts.map((layout) => ({ block: `${b.block}~${other}`, words: `${words} · not taken: ${wayTitle(way.name)}`, layout })) : shots;
  return (
    <div className="hd-stack">
      {b.note && <Notice tone="warning">{b.note}</Notice>}
      <p>{num(b.sheets)} sheets · {pct(b.util_pct, 0)} used · {num(b.placed)} of {num(b.pieces)} pieces placed</p>
      <ByHand nest={nest} block={b.block} />
      {b.choice && ways.length > 0 && <p className="hd-muted"><Code>{reasonWords(b.choice)}</Code></p>}
      {ways.length > 0 && (
        <Section level={3} title="The ways that were tried">
          <WaysTried ways={ways} />
        </Section>
      )}
      {!!b.others?.length && (
        <div className="hd-row" role="group" aria-label="Which way to draw">
          <Button aria-pressed={other === null} onClick={() => setOther(null)}>Taken</Button>
          {b.others.map((o, i) => <Button key={i} aria-pressed={other === i} onClick={() => setOther(i)}>{wayTitle(o.name)}: {num(o.sheets)} sheets, {num(o.programs)} programs</Button>)}
        </div>
      )}
      {way && <Notice tone="warning"><b>Not taken.</b> {wayTitle(way.name)}, as it would have been laid. No DXF files.</Notice>}
      <Section level={3} title={`${way ? "Drawings" : "Drawings and DXF files"} (${shown.length})`}>
        {shown.length ? <Drawings shots={shown} nest={way ? undefined : nest} large onOpen={setLarge} /> : <p className="hd-muted">No drawings for this block.</p>}
      </Section>
      <DrawingWindow shots={shown} nest={way ? undefined : nest} at={large} onAt={setLarge} />
    </div>
  );
}
