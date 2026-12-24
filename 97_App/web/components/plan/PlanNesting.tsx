"use client";

import { useMemo, useState } from "react";
import { NestPreviewCard } from "@/components/plan/NestPreviewCard";
import { ArrowDownToLine, Cpu, FileDown, Flag, Gauge, Image as ImageIcon, Layers } from "lucide-react";
import { api, urls, type NestBlock, type NestDay, type NestKpi, type NestPull } from "@/lib/api";
import { useApi, usePoll } from "@/lib/useApi";
import { num, pct, signed } from "@/lib/format";
import { Badge } from "@/components/Badge";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { Meter, utilColor } from "@/components/Meter";
import { Alert, Button, EmptyState, Kpi, KpiStrip, Ltr, SectionCard } from "@/components/primitives";
import { Tooltip } from "@/components/Tooltip";
import { useToast } from "@/components/Toast";
import { DayChips } from "@/components/plan/DayChips";
import { GenerateNesting } from "@/components/plan/PlanExtras";
import { PlanBatch } from "@/components/plan/PlanBatch";
import { DxfLink, ShotLightbox, ShotThumbs, type Shot } from "@/components/plan/NestShots";

export function PlanNesting({ path, run, onRun }: { path: string; /** The nesting run started from here, kept by the plan page across its tabs. */ run?: string | null; onRun?: (runId: string) => void }) {
  const nest = useApi(`nest:${path}`, () => api.nesting(path));
  usePoll(nest.reload, 3000, !!(nest.data?.available && nest.data.dxf_running));     // #376 until the DXF files are made
  const [day, setDay] = useState<string>();
  const [shot, setShot] = useState<number | null>(null);

  const n = nest.data;
  const days = n && n.available ? n.days : [];
  const cur: NestDay | undefined = days.find((d) => d.day === day) ?? days[0];
  const shots: Shot[] = useMemo(() => (cur ? cur.blocks.flatMap((b) => b.layout_list.filter((l) => l.image).map((l) => ({
    src: l.image!, title: b.tab, layout: l, review: b.review ? b.review_text : undefined,
    label: `${b.machine} · ${b.material} ${b.thk_mm} · L${l.layout}`,
    caption: `${b.machine} · ${b.material} ${b.thk_mm} mm · ${b.sheet} — L${l.layout}${l.sheets ? ` ×${l.sheets}` : ""}${l.pieces ? ` · ${l.pieces} pcs` : ""}`,
  }))) : []), [cur]);

  if (nest.error) return <ErrorState title="Could not read the nesting" detail={nest.error} onRetry={nest.reload} />;
  if (!n) return <TableSkeleton rows={6} cols={8} />;
  if (!n.available) {
    // the way to the real nesting first, the rough preview (hundreds of rows) under it
    return (
      <div className="space-y-4">
        <Alert tone="warn">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <div className="min-w-0 flex-[1_1_16rem]">
              <b>No nesting for this plan.</b> {n.reason}
              {n.engine && <span className="block text-xs ltr">engine: {n.engine}</span>}
            </div>
            <GenerateNesting path={path} className="btn btn-primary" run={run} onRun={onRun} />
          </div>
        </Alert>
        <PlanBatch path={path} />
        <NestPreviewCard path={path} />
      </div>
    );
  }
  const t = n.total;

  return (
    <div className="space-y-4">
      <PlanBatch path={path} />
      <div className="card p-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-muted">
        <span className="inline-flex items-center gap-1.5" dir="ltr"><Cpu size={14} aria-hidden /><b className="text-foreground">Engine:</b> <Ltr>{n.engine ?? "—"}</Ltr></span>
        {n.true_shapes && <Badge tone="info">True shapes</Badge>}
        {n.mode && <span className="inline-flex items-center gap-1.5 min-w-0" dir="ltr"><b className="text-foreground">Mode:</b> <Ltr className="truncate max-w-[52rem]">{n.mode}</Ltr></span>}
        <span className="ms-auto inline-flex flex-wrap gap-1.5">
          {Object.entries(n.files).map(([name, p]) => (
            <a key={name} className="btn btn-ghost btn-sm" href={urls.download(p)} download><ArrowDownToLine size={13} aria-hidden /><Ltr>{name}</Ltr></a>
          ))}
        </span>
      </div>
      {n.warnings.map((w) => <Alert key={w} tone="warn"><Ltr>{w}</Ltr></Alert>)}
      {!days.some((d) => d.blocks.some((b) => b.layout_list.some((l) => l.dxf))) && (
        <MakeDxf path={path} running={!!n.dxf_running} failed={n.warnings.some((w) => w.startsWith("DXF export failed"))} onStarted={nest.reload} />
      )}

      <KpiStrip tight label="Nesting totals">
        <Kpi label="Blocks" value={t.blocks} />
        <Kpi label="Sheets issued" value={t.issue_sheets} sub={`Net ${num(t.net_sheets, 1)}`} />
        <Kpi label="Expected / drawn" value={<>{t.expected_sheets} / {t.drawn_sheets}</>} />
        <Kpi label="Layouts" value={t.layouts} />
        <Kpi label="Pieces" value={t.pieces} />
        <Kpi label="Use (drawn)" value={pct(t.util_drawn_pct)} tone={t.util_drawn_pct !== null && t.util_drawn_pct < 70 ? "text-warn-fg" : "text-ok-fg"} />
        <Kpi label="Use (issued)" value={pct(t.util_issued_pct)} />
        <Kpi label="Needs review" value={t.review} tone={t.review ? "text-warn-fg" : ""} />
        <Kpi label="Pull-ahead" value={t.pull_pieces} sub={`${num(t.pull_sheets)} sheets`} />
      </KpiStrip>

      <NestUse rows={n.kpis ?? []} />

      <div className="card p-3">
        <DayChips days={days.map((d) => d.day)} value={cur?.day} onChange={setDay}
          sub={(d) => { const x = days.find((y) => y.day === d)!.summary; return `${x.issue_sheets} sh · ${pct(x.util_drawn_pct, 0)}`; }} />
      </div>

      {cur && <DayNest d={cur} onShot={(i) => setShot(i)} shots={shots} />}

      <ShotLightbox shots={shots} at={shot} onAt={setShot} />
    </div>
  );
}

/** #465 the nesting's use per thickness and sheet size beside the operator's average for the same sheet (nest_kpis.csv). */
function NestUse({ rows }: { rows: NestKpi[] }) {
  const all = rows.find((r) => r.material === "all");
  const parts = rows.filter((r) => r !== all);
  if (!all) return <Alert tone="info">This nesting was made before the use per thickness was kept. Generate the nesting again to see it beside the operator&apos;s average.</Alert>;
  const part = all.compared_sheets > 0 && all.compared_sheets < all.sheets;      // the operator nested some of the sheets only
  const tone = (v: number | null) => v === null ? "" : v < 0 ? "text-warn-fg" : "text-ok-fg";      // under / over his use
  const diff = (v: number | null) => v === null ? <span className="cell-dim">—</span> : <b className={`tabnum ${tone(v)}`}>{signed(v, 1)}</b>;
  const cols: Col<NestKpi>[] = [
    { key: "material", label: "Material" },
    { key: "thk_mm", label: "Thk mm", num: true, value: (r) => r.thk_mm ?? 0 },
    { key: "sheet", label: "Sheet", className: "code" },
    { key: "blocks", label: "Blocks", num: true },
    { key: "sheets", label: "Drawn", num: true },
    {
      key: "use_pct", label: "Use %", num: true, style: { minWidth: 130 },
      render: (r) => (
        <span className="flex items-center gap-2 min-w-[110px]">
          <Meter value={r.use_pct / 100} color={utilColor(r.use_pct)} className="flex-1" />
          <span className="tabnum font-semibold w-10 text-end">{pct(r.use_pct, 0)}</span>
        </span>
      ),
    },
    { key: "operator_pct", label: "Operator %", num: true, value: (r) => r.operator_pct ?? "", render: (r) => <Tooltip content={r.operator_source}><span className={`tabnum ${r.operator_pct === null ? "cell-dim" : ""}`} tabIndex={0}>{pct(r.operator_pct, 0)}</span></Tooltip> },
    { key: "diff_pts", label: "Difference (pts)", num: true, value: (r) => r.diff_pts ?? "", render: (r) => diff(r.diff_pts) },
    { key: "weak_sheets", label: "Weak sheets", num: true, render: (r) => <span className={`tabnum ${r.weak_sheets ? "text-warn-fg font-semibold" : ""}`}>{r.weak_sheets}</span> },
    { key: "programs", label: "Programs", num: true },
  ];
  return (
    <SectionCard icon={Gauge} title="Use per thickness">
      <div className="space-y-3">
        <KpiStrip tight label="Use against the operator">
          <Kpi label="Use" value={pct(all.compared_use_pct ?? all.use_pct)} tone={tone(all.diff_pts)} />
          <Kpi label="Operator" value={pct(all.operator_pct)} hint={all.operator_source} />
          <Kpi label="Difference" value={diff(all.diff_pts)} />
          <Kpi label="Weak sheets" value={all.weak_sheets} tone={all.weak_sheets ? "text-warn-fg" : ""} />
          <Kpi label="Programs" value={all.programs} />
        </KpiStrip>
        <p className="text-xs text-muted">
          Use = parts area over the drawn sheets&apos; area. Operator = his own CypNest nests of the same material, thickness and
          sheet; — = he never nested that sheet.
          {part && <> Use, operator and difference here cover the {all.compared_sheets} of {all.sheets} sheets he has nested; the use of all sheets is Use (drawn) above.</>} {all.note}.
        </p>
        <DataGrid rows={parts} columns={cols} rowKey={(r) => `${r.material} ${r.thk_mm} ${r.sheet}`} exportName="nest_use_per_thickness" dense label="Use per thickness" />
      </div>
    </SectionCard>
  );
}

/** #376 a nesting with no DXF files (made before the DXF export of 08-12, or the export failed): make them from this nesting.
 *  Nothing is nested again; the files appear in the DXF column, the day ZIPs and ALL_DXF.zip when it ends. */
function MakeDxf({ path, running, failed, onStarted }: { path: string; running: boolean; failed: boolean; onStarted: () => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    try { await api.makeDxf(path); onStarted(); } catch (e) { toast((e as Error).message, true); } finally { setBusy(false); }
  };
  return (
    <Alert tone={failed ? "bad" : "info"}>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <div className="min-w-0 flex-[1_1_16rem]">
          <b>No DXF files for this nesting.</b> It was made before the DXF export, or the export failed. Make them from this nesting with today&apos;s drawings: nothing is nested again and no figure changes.
        </div>
        <Button variant="primary" size="sm" icon={FileDown} busy={busy || running} busyLabel="Making DXF files…" onClick={go}>{failed ? "Try again" : "Make DXF files"}</Button>
      </div>
    </Alert>
  );
}

function DayNest({ d, shots, onShot }: { d: NestDay; shots: Shot[]; onShot: (i: number) => void }) {
  const s = d.summary;
  const cols: Col<NestBlock>[] = [
    { key: "machine", label: "Machine", render: (b) => <span className="font-semibold">{b.machine}</span> },
    { key: "material", label: "Material" },
    { key: "thk_mm", label: "Thk mm", num: true },
    { key: "sheet", label: "Sheet", className: "code" },
    { key: "net_sheets", label: "Net", num: true },
    { key: "issue_sheets", label: "Issued", num: true, render: (b) => <span className="font-bold tabnum">{b.issue_sheets}{b.raised_from_net && <Tooltip content={b.raised_from_net}><span className="text-warn-fg ms-1" tabIndex={0}>*</span></Tooltip>}</span> },
    { key: "expected_sheets", label: "Expected", num: true },
    { key: "drawn_sheets", label: "Drawn", num: true },
    { key: "layouts", label: "Layouts", num: true },
    { key: "pieces", label: "Pieces", num: true },
    {
      key: "drawing_util_pct", label: "Util %", num: true, style: { minWidth: 130 },
      render: (b) => (
        <Tooltip content={<>drawing {pct(b.drawing_util_pct)} · used {pct(b.util_used_pct)}<br />{b.util_source}</>}>
          <span className="flex items-center gap-2 min-w-[110px]" tabIndex={0}>
            <Meter value={b.drawing_util_pct / 100} color={utilColor(b.drawing_util_pct)} className="flex-1" />
            <span className="tabnum font-semibold w-10 text-end">{pct(b.drawing_util_pct, 0)}</span>
          </span>
        </Tooltip>
      ),
    },
    { key: "remnant_sheets", label: "Remnants", num: true, render: (b) => <span className="tabnum">{b.remnant_sheets || "—"}{b.offcuts ? <span className="text-muted text-xs"> +{b.offcuts} off</span> : null}</span> },
    {
      key: "review", label: "Review", value: (b) => (b.review ? b.review_text || "review" : ""),
      render: (b) => b.review ? <Tooltip content={b.review_text}><span tabIndex={0}><Badge tone="warning" icon={<Flag size={11} />}>Review</Badge></span></Tooltip> : <Badge tone="success">OK</Badge>,
    },
    {
      key: "img", label: "Drawings", noFilter: true, value: (b) => b.images.length,
      render: (b) => {
        const i = shots.findIndex((x) => x.title === b.tab);
        return b.images.length ? <button type="button" className="btn btn-ghost btn-sm" onClick={() => onShot(i)}><ImageIcon size={13} aria-hidden />{b.images.length}</button> : <span className="cell-dim">—</span>;
      },
    },
    {
      key: "dxf", label: "DXF", noFilter: true, value: (b) => b.layout_list.filter((l) => l.dxf).length,
      render: (b) => {
        const ls = b.layout_list.filter((l) => l.dxf);
        return ls.length
          ? <span className="flex flex-wrap gap-1">{ls.map((l) => <DxfLink key={l.layout} l={l} label={`L${l.layout}${l.sheets ? ` ×${l.sheets}` : ""}`} />)}</span>
          : <span className="cell-dim">—</span>;
      },
    },
  ];
  const pullCols: Col<NestPull>[] = [
    { key: "from_day", label: "From day", render: (p) => <Ltr>{p.from_day}</Ltr> },
    { key: "machine", label: "Machine" },
    { key: "material", label: "Material", value: (p) => `${p.material} ${p.thk_mm}` },
    { key: "sheet", label: "Sheet", className: "code" },
    { key: "model", label: "Model", className: "code" },
    { key: "assy", label: "Assy" },
    { key: "part", label: "Part", start: true },
    { key: "pieces", label: "Pieces", num: true },
    { key: "sheets", label: "Sheets", num: true },
  ];
  return (
    <div className="space-y-4">
      <KpiStrip tight label={`Nesting ${d.day}`}>
        <Kpi label="Day" value={<Ltr>{d.day}</Ltr>} />
        <Kpi label="Blocks" value={s.blocks} />
        <Kpi label="Issued / Net" value={<>{s.issue_sheets} <span className="text-muted text-base">/ {num(s.net_sheets, 1)}</span></>} />
        <Kpi label="Drawn" value={s.drawn_sheets} sub={`expected ${s.expected_sheets}`} />
        <Kpi label="Pieces" value={s.pieces} />
        <Kpi label="Use (drawn)" value={pct(s.util_drawn_pct)} />
        <Kpi label="Use (issued)" value={pct(s.util_issued_pct)} />
        <Kpi label="Remnants" value={s.remnant_sheets} sub={`${s.offcuts} offcuts`} />
        <Kpi label="Review" value={s.review} tone={s.review ? "text-warn-fg" : ""} />
      </KpiStrip>
      {d.images_overwritten && <Alert tone="warn">The drawings for this day were overwritten by another day with the same first 3 letters (build naming) — not shown.</Alert>}

      <SectionCard icon={ImageIcon} title={<>Nest drawings <span className="text-muted font-medium">· {shots.length}</span></>} description="Click a drawing to enlarge it — arrow keys move between them"
        end={d.dxf_zip ? <a className="btn btn-secondary btn-sm" href={urls.download(d.dxf_zip)} download title="Every layout of this day as a cut-ready DXF + index.csv"><FileDown size={13} aria-hidden />DXF of the day (ZIP)</a> : undefined}>
        {shots.length === 0 ? <EmptyState compact icon={ImageIcon} title="No drawings for this day" /> : (
          <ShotThumbs shots={shots} onShot={onShot} />
        )}
      </SectionCard>

      <SectionCard icon={Layers} title="Blocks" description="Each block = machine + material + thickness + sheet size">
        <DataGrid rows={d.blocks} columns={cols} rowKey={(b) => b.tab} exportName={`nest_blocks_${d.day.replace(" ", "_")}`} maxHeight="520px" label="Nesting blocks"
          rowClass={(b) => (b.review ? "!bg-[color-mix(in_srgb,var(--warn-bg)_45%,transparent)]" : "")} />
      </SectionCard>

      {d.pulls_in.length > 0 && (
        <SectionCard icon={ArrowDownToLine} title={<>Parts pulled ahead into this day <span className="text-muted font-medium">· {d.pulls_in.length}</span></>}>
          <DataGrid rows={d.pulls_in} columns={pullCols} rowKey={(_, i) => String(i)} exportName={`pull_ahead_${d.day.replace(" ", "_")}`} maxHeight="380px" dense label="Pull-ahead" />
        </SectionCard>
      )}
    </div>
  );
}
