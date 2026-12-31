"use client";

import { useMemo, useState } from "react";
import { Images, PenLine, Table2 } from "lucide-react";
import { Beside, Button, Combobox, Failed, Loading, Notice, SearchInput, Segmented, SidePanel, useMedia, type Column } from "hadi-ui";
import { Part } from "@/components/pages/PartSign";
import { api, type NestPreview, type PreviewPart, type PreviewSheet } from "@/lib/api";
import { num } from "@/lib/format";
import type { Loaded } from "@/lib/useApi";
import { nestTitle } from "@/lib/planInputs";
import { LazySheet, modelColors, SheetDefs, sheetLabel, SheetSvg, sheetTitle } from "./SheetSketch";
import { useToast } from "@/components/Toast";
import { exportAs, Stale, useTable, Table } from "../bits";
import { More, PAGE } from "./Drawings";

// D081 the fast rough nesting of a plan (rectangles, seconds): per expected sheet the day, machine, material + thickness +
// size, what is on it and the approximate use, plus the totals and the expected gap to the final true-shape nest. Beda 03-12:
// a picture of every sheet too (a sketch of the rectangles; Generate nesting makes the real one). A sheet opens beside the list.

const contents = (s: PreviewSheet) => s.parts.map((p) => `${p.model} ${p.assy} ${p.part} ×${p.qty}${p.pulled_from ? ` (from ${p.pulled_from})` : ""}`).join(" · ");
/** A sheet's parts as one short line; the whole of them under the hand and in the panel. */
const counted = (s: PreviewSheet) => {
  const models = [...new Set(s.parts.map((p) => p.model))];
  return `${s.parts.length} ${s.parts.length === 1 ? "part" : "parts"} · ${models.length === 1 ? models[0] : `${models.length} models`}`;
};
const sheetKey = (s: PreviewSheet) => `${s.day}|${s.machine}|${s.mat}|${s.thk}|${s.size}|${s.n}`;

export function Rough({ path, preview: pv }: { path: string; preview: Loaded<NestPreview> }) {
  const d = pv.data;
  if (pv.error && !d) return <Failed title="The rough nesting could not be read" onRetry={pv.reload}>{pv.error}</Failed>;
  if (!d) return <Loading rows={6} label="Reading the rough nesting" />;
  if (!d.available || !d.totals) return null;
  return <>{pv.error && <Stale what="The rough nesting" of={pv} />}<Body path={path} d={d} onDrawn={pv.reload} /></>;
}

function Body({ path, d, onDrawn }: { path: string; d: NestPreview; onDrawn: () => void }) {
  const toast = useToast();
  const sheets = useMemo(() => d.sheets ?? [], [d]);
  const t = d.totals!, pics = !!d.pictures && sheets.length > 0;
  const colors = useMemo(() => modelColors(sheets), [sheets]);
  const [view, setView] = useState("table");
  const [day, setDay] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [n, setN] = useState(PAGE);
  const [open, setOpen] = useState<string | null>(null);
  const [inTable, setInTable] = useState<string[]>([]);
  const [drawing, setDrawing] = useState(false);
  const [drawErr, setDrawErr] = useState<string | null>(null);     // a redraw that cannot work: say so, no second 20 s try
  const table = useTable();
  const desk = useMedia("(min-width: 1024px)");
  const days = useMemo(() => {
    const count = new Map<string, number>();
    for (const s of sheets) count.set(s.day, (count.get(s.day) ?? 0) + 1);
    return [...count].map(([value, c]) => ({ value, label: value, count: c }));
  }, [sheets]);
  const rows = useMemo(() => {
    const term = query.trim().toLowerCase();
    return sheets.filter((s) => (!day || s.day === day) && (!term || [s.day, s.machine, sheetLabel(s), s.layout, contents(s)].some((x) => x.toLowerCase().includes(term))));
  }, [sheets, day, query]);
  const cards = view === "cards" && pics, shown = cards ? rows.map(sheetKey) : inTable;
  const now = rows.find((s) => sheetKey(s) === open);
  const draw = async () => {
    setDrawing(true);
    try { await api.drawNestPreview(path); onDrawn(); }
    catch (e) { setDrawErr((e as Error).message); toast((e as Error).message, true); }
    setDrawing(false);
  };
  const columns = useMemo<Column<PreviewSheet>[]>(() => [
    ...(pics ? [{ id: "pic", header: "Picture", pinned: true, width: 150, sortable: false, filterable: false, value: () => "", cell: (s) => <span className="pg-thumb"><span className="hd-sr">{sheetTitle(s)}</span><LazySheet sheet={s} colors={colors} /></span> } as Column<PreviewSheet>] : []),
    { id: "day", header: "Day", width: 105, value: (s) => s.day },
    { id: "machine", header: "Machine", width: 105, value: (s) => s.machine },
    { id: "mat", header: "Sheet", width: 210, value: sheetLabel },
    { id: "n", header: "No.", kind: "number", width: 80, value: (s) => s.n, cell: (s) => `${s.n}/${s.of}`, about: { counts: "The sheet's number, of the sheets with the same machine, material and size on that day" } },
    { id: "util", header: "Use %", kind: "number", width: 130, value: (s) => s.util, bar: { to: 100 } },
    { id: "layout", header: "Layout", width: 130, value: (s) => s.layout },
    { id: "parts", header: "On the sheet", width: 260, value: contents, cell: (s) => <span title={contents(s)}>{counted(s)}</span> },
  ], [pics, colors]);

  return (
    <Part sign="sheet" hue={2} title="Rough nesting (preview)" note={<>
      {nestTitle(d.method)}: <b>{t.sheets}</b> sheets (true-area bound {t.lower_bound}), scrap {num(t.scrap_pct, 1)}%, {t.programs} programs{t.pulled_pcs ? `, ${num(t.pulled_pcs)} pieces pulled from later days` : ""}{d.seconds != null ? `, ${num(d.seconds, 0)} s` : ""}. {t.expected_gap.note}.
    </>}>
      <div className="hd-stack">
        {!pics && sheets.length > 0 && (drawErr || !d.can_draw
          ? <Notice tone="warning">{drawErr ?? "This preview was made before the sheet pictures and its inputs are not kept: build the plan again to see the sheets."}</Notice>
          : <Notice tone="info" action={<Button icon={<PenLine />} busy={drawing} onClick={draw}>{drawing ? "Drawing the sheets" : "Draw the sheets (about 20 s)"}</Button>}>This preview was made before the sheet pictures.</Notice>)}
        <div className="hd-row">
          {pics && <Segmented label="View" value={view} onChange={(v) => { setView(v); setN(PAGE); }} options={[{ value: "table", label: "Table", icon: <Table2 /> }, { value: "cards", label: "Pictures", icon: <Images /> }]} />}
          <Combobox look="filter" steady label="Day" all="All days" value={day} onChange={(v) => { setDay(v); setN(PAGE); }} options={days} />
          <SearchInput label="Search the sheets" placeholder="Model, part, sheet" value={query} onChange={(v) => { setQuery(v); setN(PAGE); }} />
        </div>
        {pics && <><SheetDefs /><Legend colors={colors} models={[...colors.keys()]} /></>}
        <Beside name="rough-sheets" width={560} panel={now && (
          <SidePanel panelKey={open!} title={sheetTitle(now)} sub={sheetLabel(now)} onClose={() => setOpen(null)} steps={{ keys: shown, now: open!, onGo: setOpen }}>
            <OneSheet s={now} colors={colors} pics={pics} />
          </SidePanel>
        )}>
          {cards ? (
            <div className="hd-stack">
              <div className="pg-sheets">
                {rows.slice(0, n).map((s) => (
                  <button key={sheetKey(s)} type="button" aria-pressed={sheetKey(s) === open} onClick={() => setOpen(sheetKey(s))}>
                    <LazySheet sheet={s} colors={colors} />
                    <span><b>{s.day} · {s.machine}</b><b>{num(s.util, 0)}%</b></span>
                    <small>{sheetLabel(s)} · {s.n}/{s.of} · {s.layout}</small>
                  </button>
                ))}
              </div>
              <More shown={n} of={rows.length} onMore={setN} />
              {!rows.length && <p className="hd-muted">No sheet fits this search.</p>}
            </div>
          ) : (
            <div className="pg-box"><Table name="rough-sheets" {...table} label="Rough nesting sheets" noun={{ one: "sheet", other: "sheets" }} rows={rows} all={sheets} columns={columns} keep={["n"]} rowKey={sheetKey} phone="cards" full fill={desk} pageSize={desk ? undefined : 40}
              openKey={open} onOpen={(s) => setOpen(sheetKey(s))} onShown={setInTable} onExport={exportAs("rough_nesting", columns)} /></div>
          )}
        </Beside>
      </div>
    </Part>
  );
}

type OnSheet = PreviewPart & { i: number };
function OneSheet({ s, colors, pics }: { s: PreviewSheet; colors: Map<string, string>; pics: boolean }) {
  const parts: Column<OnSheet>[] = [
    { id: "model", header: "Model", width: 125, value: (p) => p.model, cell: (p) => <><i className="pg-dot" style={{ background: colors.get(p.model) }} aria-hidden />{p.model}</> },
    { id: "assy", header: "Assembly", width: 88, value: (p) => p.assy },
    { id: "part", header: "Part", width: 145, value: (p) => p.part },
    { id: "qty", header: "Pieces", kind: "number", width: 70, value: (p) => p.qty, total: "sum" },
    { id: "from", header: "Pulled from", width: 90, value: (p) => p.pulled_from || null },
  ];
  return (
    <div className="hd-stack">
      {pics && <><SheetSvg sheet={s} colors={colors} large /><Legend colors={colors} models={[...new Set(s.parts.map((p) => p.model))]} /></>}
      <p>{num(s.util, 1)}% used · {s.layout} · <span className="hd-muted">rough rectangles, not the final nest</span></p>
      <Table label="Pieces on the sheet" noun={{ one: "part", other: "parts" }} rows={s.parts.map((p, i) => ({ ...p, i }))} columns={parts} rowKey={(p) => String(p.i)} keep={["model"]} zoom={false} />
    </div>
  );
}

/** The models on the sheets with their colour, and the mark of a pulled piece. */
const Legend = ({ colors, models }: { colors: Map<string, string>; models: string[] }) => (
  <ul className="pg-legend">
    {models.map((m) => <li key={m}><i className="pg-dot" style={{ background: colors.get(m) }} aria-hidden />{m}</li>)}
    <li><i className="pg-dot" data-pulled aria-hidden />pulled from a later day</li>
  </ul>
);
