"use client";

import { useMemo, useState } from "react";
import { Gauge, Images, Loader2, PenLine, Table2 } from "lucide-react";
import { api, type NestPreview, type PreviewSheet } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { num } from "@/lib/format";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { Modal } from "@/components/Modal";
import { Alert, SectionCard, Segmented } from "@/components/primitives";
import { useToast } from "@/components/Toast";
import { nestTitle } from "@/components/planner/Methods";
import { LazySheet, modelColors, SheetDefs, SheetLegend, sheetLabel, SheetSvg, sheetTitle } from "@/components/plan/SheetSketch";

// D081 the fast rough nesting of a plan preview (rectangles, seconds): per expected sheet the day, machine, material +
// thickness + size, what is on it and the approximate use, plus the totals and the expected gap to the final true-shape
// nest. Beda 03-12: a picture of every sheet too (a sketch of the rectangles; Generate nesting makes the real one), as a
// thumbnail in the table, as cards, and large on click.

const contents = (s: PreviewSheet) => s.parts.map((p) => `${p.model} ${p.assy} ${p.part} ×${p.qty}${p.pulled_from ? ` (from ${p.pulled_from})` : ""}`).join(" · ");
const sheetKey = (s: PreviewSheet) => `${s.day}|${s.machine}|${s.mat}|${s.thk}|${s.size}|${s.n}`;
const PAGE = 60;
type View = "table" | "cards";
const VIEWS = [
  { value: "table" as const, label: "Table", icon: <Table2 size={14} aria-hidden />, word: "Table" },
  { value: "cards" as const, label: "Pictures", icon: <Images size={14} aria-hidden />, word: "Pictures" },
];

export function NestPreviewCard({ path }: { path: string }) {
  const pv = useApi(`nprev:${path}`, () => api.planNestPreview(path));
  const d = pv.data;
  if (pv.error) return <SectionCard icon={Gauge} title="Rough nesting"><ErrorState detail={pv.error} onRetry={pv.reload} /></SectionCard>;
  if (!d) return <SectionCard icon={Gauge} title="Rough nesting"><TableSkeleton rows={4} cols={6} /></SectionCard>;
  if (!d.available || !d.totals) return null;
  return <PreviewBody path={path} data={d} onDrawn={pv.reload} />;
}

function PreviewBody({ path, data: d, onDrawn }: { path: string; data: NestPreview; onDrawn: () => void }) {
  const toast = useToast();
  const sheets = useMemo(() => d.sheets ?? [], [d]);
  const t = d.totals!;
  const pics = !!d.pictures && sheets.length > 0;
  const colors = useMemo(() => modelColors(sheets), [sheets]);
  const [view, setView] = useState<View>("table");
  const [open, setOpen] = useState<PreviewSheet | null>(null);
  const [drawing, setDrawing] = useState(false);
  const [drawErr, setDrawErr] = useState<string | null>(null);     // a redraw that cannot work: say so, no second 20 s try

  const draw = async () => {
    setDrawing(true);
    try { await api.drawNestPreview(path); onDrawn(); }
    catch (e) { setDrawErr((e as Error).message); toast((e as Error).message, true); }
    setDrawing(false);
  };

  // stable columns: opening a sheet or drawing does not make the grid filter, sort and redraw every row again
  const cols = useMemo<Col<PreviewSheet>[]>(() => [
    ...(pics ? [{
      key: "pic", label: "Picture", noFilter: true, value: () => "",
      render: (s: PreviewSheet) => (
        <button type="button" className="sheet-thumb" onClick={() => setOpen(s)} title="Open the sheet picture" aria-label={`Open ${sheetTitle(s)}`}>
          <LazySheet sheet={s} colors={colors} />
        </button>
      ),
    } as Col<PreviewSheet>] : []),
    { key: "day", label: "Day", className: "tabnum whitespace-nowrap" },
    { key: "machine", label: "Machine" },
    { key: "mat", label: "Sheet", className: "whitespace-nowrap", value: sheetLabel },
    { key: "n", label: "#", num: true, value: (s) => s.n, render: (s) => <span className="tabnum ltr">{s.n}/{s.of}</span> },
    { key: "util", label: "Use %", num: true },
    { key: "layout", label: "Layout" },
    { key: "parts", label: "On the sheet", className: "start", value: contents, render: (s) => <span className="text-xs text-start line-clamp-2 min-w-[28ch] max-w-[80ch]" title={contents(s)}>{contents(s)}</span> },
  ], [pics, colors]);

  const needsDraw = !pics && sheets.length > 0;
  return (
    <SectionCard icon={Gauge} title="Rough nesting (preview)"
      description={<>{nestTitle(d.method)}: <b className="tabnum">{t.sheets}</b> sheets (true-area bound {t.lower_bound}), scrap {num(t.scrap_pct, 1)}%, {t.programs} programs{t.pulled_pcs ? `, ${t.pulled_pcs} pieces pulled from later days` : ""}{d.seconds != null ? ` · ${num(d.seconds, 0)} s` : ""}. {t.expected_gap.note}.</>}
      end={pics ? <Segmented label="View" value={view} onChange={setView} options={VIEWS} /> : undefined}>
      {needsDraw && (drawErr || !d.can_draw
        ? <Alert tone="warn" className="mb-2">{drawErr ?? "This preview was made before the sheet pictures and its inputs are not kept: build the plan again to see the sheets."}</Alert>
        : (
          <Alert tone="info" className="mb-2">
            <span className="flex flex-wrap items-center gap-2">
              This preview was made before the sheet pictures.
              <button type="button" className="btn btn-secondary btn-sm" onClick={draw} disabled={drawing}>
                {drawing ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <PenLine size={14} aria-hidden />}{drawing ? "Drawing the sheets…" : "Draw the sheets (about 20 s)"}
              </button>
            </span>
          </Alert>
        ))}
      {pics && <><SheetDefs /><div className="mb-2"><SheetLegend colors={colors} models={[...colors.keys()]} /></div></>}
      {view === "cards" && pics
        ? <SheetCards sheets={sheets} colors={colors} onOpen={setOpen} />
        : <DataGrid cards dense rows={sheets} columns={cols} rowKey={sheetKey} exportName="rough_nesting"
            maxHeight="520px" emptyTitle="No sheets" label="Rough nesting sheets" />}
      {open && <SheetModal sheet={open} colors={colors} onClose={() => setOpen(null)} />}
    </SectionCard>
  );
}

function SheetCards({ sheets, colors, onOpen }: { sheets: PreviewSheet[]; colors: Map<string, string>; onOpen: (s: PreviewSheet) => void }) {
  const perDay = useMemo(() => {
    const n = new Map<string, number>();
    for (const s of sheets) n.set(s.day, (n.get(s.day) ?? 0) + 1);
    return n;
  }, [sheets]);
  const [day, setDay] = useState("");
  const [shown, setShown] = useState(PAGE);
  const rows = useMemo(() => (day ? sheets.filter((s) => s.day === day) : sheets), [sheets, day]);
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <label htmlFor="np-day" className="text-xs font-semibold text-muted">Day</label>
        <select id="np-day" className="ctl ctl-sm w-auto" value={day} onChange={(e) => { setDay(e.target.value); setShown(PAGE); }}>
          <option value="">All days ({sheets.length})</option>
          {[...perDay].map(([x, n]) => <option key={x} value={x}>{x} ({n})</option>)}
        </select>
        <span className="text-xs text-muted">Click a sheet for the large picture.</span>
      </div>
      <div className="grid gap-2 grid-cols-[repeat(auto-fill,minmax(13.5rem,1fr))] max-h-[640px] overflow-y-auto pe-1">
        {rows.slice(0, shown).map((s) => (
          <button key={sheetKey(s)} type="button" className="sheet-card" onClick={() => onOpen(s)} aria-label={`Open ${sheetTitle(s)}`}>
            <LazySheet sheet={s} colors={colors} />
            <span className="flex items-baseline justify-between gap-2 text-xs">
              <span className="font-semibold tabnum whitespace-nowrap">{s.day} · {s.machine}</span>
              <span className="tabnum font-bold">{num(s.util, 0)}%</span>
            </span>
            <span className="text-xs text-muted tabnum">{sheetLabel(s)} · {s.n}/{s.of} · {s.layout}</span>
          </button>
        ))}
      </div>
      {rows.length > shown && (
        <div className="more-rows">
          <span className="text-muted tabnum">{shown} of {rows.length}</span>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShown((n) => n + PAGE)}>Show {Math.min(PAGE, rows.length - shown)} more</button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShown(rows.length)}>Show all</button>
        </div>
      )}
    </div>
  );
}

function SheetModal({ sheet: s, colors, onClose }: { sheet: PreviewSheet; colors: Map<string, string>; onClose: () => void }) {
  return (
    <Modal title={sheetTitle(s)} sub={`${sheetLabel(s)} · ${num(s.util, 1)}% used · ${s.layout} · rough rectangles, not the final nest`}
      icon={Images} width="max-w-5xl" onClose={onClose}>
      <div className="space-y-3">
        <div className="sheet-box"><SheetSvg sheet={s} colors={colors} large /></div>
        <SheetLegend colors={colors} models={[...new Set(s.parts.map((p) => p.model))]} />
        <table className="w-full text-sm" aria-label="Pieces on the sheet">
          <thead><tr className="text-xs text-muted"><th className="text-start py-1">Model</th><th className="text-start">Assy</th><th className="text-start">Part</th><th className="text-end">Pcs</th><th className="text-start ps-3">Pulled from</th></tr></thead>
          <tbody>
            {s.parts.map((p, i) => (
              <tr key={i} className="border-t">
                <td className="code py-1"><span className="inline-block w-2.5 h-2.5 rounded-sm me-1.5 align-middle" style={{ background: colors.get(p.model) }} aria-hidden />{p.model}</td>
                <td className="font-semibold">{p.assy}</td>
                <td>{p.part}</td>
                <td className="text-end tabnum font-semibold">{p.qty}</td>
                <td className="ps-3 tabnum">{p.pulled_from || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Modal>
  );
}
