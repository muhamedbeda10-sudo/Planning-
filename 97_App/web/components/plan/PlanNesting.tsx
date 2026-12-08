"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { NestPreviewCard } from "@/components/plan/NestPreviewCard";
import { ArrowDownToLine, ChevronLeft, ChevronRight, Cpu, FileDown, Flag, Image as ImageIcon, Layers, TriangleAlert } from "lucide-react";
import { api, urls, type NestBlock, type NestDay, type NestLayout, type NestPull } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { num, pct } from "@/lib/format";
import { Badge } from "@/components/Badge";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { Meter, utilColor } from "@/components/Meter";
import { Modal } from "@/components/Modal";
import { Alert, EmptyState, Kpi, KpiStrip, Ltr, SectionCard } from "@/components/primitives";
import { Tooltip } from "@/components/Tooltip";
import { DayChips } from "@/components/plan/DayChips";
import { GenerateNesting } from "@/components/plan/PlanExtras";

interface Shot { src: string; caption: string; block: NestBlock; layout: NestLayout }

export function PlanNesting({ path, run, onRun }: { path: string; /** The nesting run started from here, kept by the plan page across its tabs. */ run?: string | null; onRun?: (runId: string) => void }) {
  const nest = useApi(`nest:${path}`, () => api.nesting(path));
  const [day, setDay] = useState<string>();
  const [shot, setShot] = useState<number | null>(null);

  const n = nest.data;
  const days = n && n.available ? n.days : [];
  const cur: NestDay | undefined = days.find((d) => d.day === day) ?? days[0];
  const shots: Shot[] = useMemo(() => (cur ? cur.blocks.flatMap((b) => b.layout_list.filter((l) => l.image).map((l) => ({
    src: l.image!, block: b, layout: l,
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
        <NestPreviewCard path={path} />
      </div>
    );
  }
  const t = n.total;

  return (
    <div className="space-y-4">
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

      <div className="card p-3">
        <DayChips days={days.map((d) => d.day)} value={cur?.day} onChange={setDay}
          sub={(d) => { const x = days.find((y) => y.day === d)!.summary; return `${x.issue_sheets} sh · ${pct(x.util_drawn_pct, 0)}`; }} />
      </div>

      {cur && <DayNest d={cur} onShot={(i) => setShot(i)} shots={shots} />}

      {shot !== null && shots[shot] && (
        <Modal title={<Ltr>{shots[shot].block.tab}</Ltr>} sub={<Ltr>{shots[shot].caption}</Ltr>} icon={ImageIcon} width="max-w-6xl" onClose={() => setShot(null)}
          footer={<>
            <span className="me-auto text-xs text-muted tabnum ltr">{shot + 1} / {shots.length}</span>
            <button type="button" className="btn btn-secondary btn-sm" disabled={shot === 0} onClick={() => setShot(shot - 1)}><ChevronLeft size={14} aria-hidden />Previous</button>
            <button type="button" className="btn btn-secondary btn-sm" disabled={shot === shots.length - 1} onClick={() => setShot(shot + 1)}>Next<ChevronRight size={14} aria-hidden /></button>
            {shots[shot].layout.dxf && <DxfLink l={shots[shot].layout} label="DXF" />}
            <a className="btn btn-primary btn-sm" href={urls.image(shots[shot].src)} target="_blank" rel="noreferrer">Open image on its own</a>
          </>}>
          <LightboxKeys onPrev={() => setShot((s) => (s && s > 0 ? s - 1 : s))} onNext={() => setShot((s) => (s !== null && s < shots.length - 1 ? s + 1 : s))} />
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img className="lightbox-img" src={urls.image(shots[shot].src)} alt={shots[shot].caption} />
          {shots[shot].block.review && <Alert tone="warn" className="mt-3"><Ltr>{shots[shot].block.review_text}</Ltr></Alert>}
          {!!shots[shot].layout.dxf_check && <Alert tone="warn" className="mt-3"><b>DXF: {shots[shot].layout.dxf_check} piece(s) on the red CHECK layer</b> — replace them in CypCut before cutting. <Ltr>{shots[shot].layout.dxf_check_text}</Ltr></Alert>}
        </Modal>
      )}
    </div>
  );
}

/** Download link of one layout's cut-ready DXF (one cutting program; cut `sheets` times). Red when pieces are on the CHECK layer. */
function DxfLink({ l, label }: { l: NestLayout; label: string }) {
  const check = (l.dxf_check ?? 0) > 0;
  const title = check ? `${l.dxf_check} piece(s) on the red CHECK layer: ${l.dxf_check_text ?? ""}` : "Cut-ready DXF: every piece from its drawing";
  return (
    <a className={`btn btn-sm btn-secondary${check ? " btn-danger" : ""}`} href={urls.download(l.dxf!)} download title={title}>
      <FileDown size={13} aria-hidden /><Ltr>{label}</Ltr>{check && <TriangleAlert size={12} aria-label="has CHECK pieces" />}
    </a>
  );
}

/** The lightbox's arrow keys — the right arrow goes forward. */
function LightboxKeys({ onPrev, onNext }: { onPrev: () => void; onNext: () => void }) {
  const ref = useRef({ onPrev, onNext });
  useEffect(() => { ref.current = { onPrev, onNext }; });
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight") ref.current.onNext();
      else if (e.key === "ArrowLeft") ref.current.onPrev();
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, []);
  return null;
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
        const i = shots.findIndex((x) => x.block.tab === b.tab);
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

      <SectionCard icon={ImageIcon} tone={5} title={<>Nest drawings <span className="text-muted font-medium">· {shots.length}</span></>} description="Click a drawing to enlarge it — arrow keys move between them"
        end={d.dxf_zip ? <a className="btn btn-secondary btn-sm" href={urls.download(d.dxf_zip)} download title="Every layout of this day as a cut-ready DXF + index.csv"><FileDown size={13} aria-hidden />DXF of the day (ZIP)</a> : undefined}>
        {shots.length === 0 ? <EmptyState compact icon={ImageIcon} title="No drawings for this day" /> : (
          <div className="thumbs">
            {shots.map((x, i) => (
              <button key={x.src} type="button" className="thumb" onClick={() => onShot(i)} title={x.caption}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={urls.image(x.src)} alt={x.caption} loading="lazy" />
                <span className="thumb-cap ltr">{x.block.machine} · {x.block.material} {x.block.thk_mm} · L{x.src.match(/_L(\d+)\./)?.[1] ?? ""}</span>
                {x.block.review && <span className="absolute top-1.5 start-1.5"><Badge tone="warning" icon={<TriangleAlert size={11} />}>Review</Badge></span>}
              </button>
            ))}
          </div>
        )}
      </SectionCard>

      <SectionCard icon={Layers} tone={2} title="Blocks" description="Each block = machine + material + thickness + sheet size">
        <DataGrid rows={d.blocks} columns={cols} rowKey={(b) => b.tab} exportName={`nest_blocks_${d.day.replace(" ", "_")}`} maxHeight="520px" label="Nesting blocks"
          rowClass={(b) => (b.review ? "!bg-[color-mix(in_srgb,var(--warn-bg)_45%,transparent)]" : "")} />
      </SectionCard>

      {d.pulls_in.length > 0 && (
        <SectionCard icon={ArrowDownToLine} tone={4} title={<>Parts pulled ahead into this day <span className="text-muted font-medium">· {d.pulls_in.length}</span></>}>
          <DataGrid rows={d.pulls_in} columns={pullCols} rowKey={(_, i) => String(i)} exportName={`pull_ahead_${d.day.replace(" ", "_")}`} maxHeight="380px" dense label="Pull-ahead" />
        </SectionCard>
      )}
    </div>
  );
}
