"use client";

import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, Image as ImageIcon, Layers } from "lucide-react";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { Meter, utilColor } from "@/components/Meter";
import { Modal } from "@/components/Modal";
import { Alert, Kpi, KpiStrip, Ltr, SectionCard } from "@/components/primitives";
import { nestLab, type Program, type StockResult, type TrialResult } from "@/lib/nestLab";
import { byStock, figure, notLaid, settingsLine, strategyTitle } from "@/lib/nestLabCalc";
import { num } from "@/lib/format";
import { useApi, usePoll } from "@/lib/useApi";
import { TrialBadge } from "@/components/nestlab/parts";

type StockRow = StockResult & { stock: string };
type Shot = Program & { stock: string; n: number };

/** One trial: its figures, each thickness, and a drawing of every cutting program. `mark` changes when its state does. */
export function TrialView({ id, mark, onAgain }: { id: string; mark: string; onAgain: (id: string) => void }) {
  const { data: t, error, reload } = useApi(`trial:${id}:${mark}`, () => nestLab.trial(id));
  usePoll(reload, 3000, t?.status === "running" || t?.status === "queued");
  if (error && !t) return <SectionCard icon={Layers} title="Trial"><ErrorState detail={error} onRetry={reload} /></SectionCard>;
  if (!t) return <SectionCard icon={Layers} title="Trial"><TableSkeleton rows={3} cols={6} /></SectionCard>;
  return <Result key={t.id} t={t} onAgain={onAgain} />;
}

function Result({ t, onAgain }: { t: TrialResult; onAgain: (id: string) => void }) {
  const [shot, setShot] = useState<number | null>(null);
  const stocks = Object.keys(t.by_stock).sort(byStock);
  const rows: StockRow[] = stocks.map((stock) => ({ stock, ...t.by_stock[stock] }));
  const shots: Shot[] = stocks.flatMap((stock) => (t.programs[stock] ?? []).map((p, i) => ({ ...p, stock, n: i + 1 })));
  const drawn = shots.filter((s) => s.picture);
  const missed = notLaid(t.not_laid);
  const broken = Object.entries(t.violations).filter(([, v]) => Object.keys(v).length);
  const short = rows.filter((r) => Object.keys(r.missing).length);
  const x = t.totals;

  const columns: Col<StockRow>[] = [
    { key: "stock", label: "Thickness", start: true, render: (r) => <Ltr className="font-semibold">{r.stock}</Ltr> },
    { key: "sheet", label: "Sheet", render: (r) => <Ltr>{r.sheet}</Ltr> },
    { key: "sheets", label: "Sheets", num: true },
    { key: "programs", label: "Programs", num: true },
    { key: "kit", label: "Kit", title: "Units in the repeated kit, and the units laid after it", render: (r) => (r.kit ? <Ltr>{r.kit}{r.rest ? ` + ${r.rest}` : ""}</Ltr> : "free") },
    { key: "utilisation", label: "Use", num: true, render: (r) => figure("utilisation", r.utilisation) },
    { key: "waste_m2", label: "Waste (m²)", num: true, render: (r) => num(r.waste_m2, 1) },
    { key: "offcut_m2", label: "Of it, one strip (m²)", num: true, render: (r) => num(r.offcut_m2, 1) },
    { key: "cut_length", label: "Cut (m)", num: true, render: (r) => figure("cut_length", r.cut_length) },
    { key: "pierces", label: "Pierces", num: true, render: (r) => figure("pierces", r.pierces) },
    { key: "pulled", label: "Later parts", num: true },
    { key: "margins", label: "Margin (mm)", title: "Left, right, bottom, top", value: (r) => r.margins.map((m) => m.join("/")).join(" "), render: (r) => <Ltr>{r.margins.map((m) => (new Set(m).size === 1 ? `${m[0]}` : m.join("/"))).join(", ")}</Ltr> },
  ];

  return (
    <SectionCard icon={Layers} title={`${strategyTitle(t.strategy)}, ${t.units} units`} description={settingsLine(t.config)} end={<TrialBadge t={t} />}>
      <div className="space-y-3">
        {t.status !== "done" && (
          <Alert tone={t.status === "failed" ? (t.why === "stopped" ? "warn" : "bad") : "info"}>
            {t.status === "failed" ? (t.why === "stopped" ? "Stopped before the end." : <Ltr>{t.why ?? "It failed"}</Ltr>) : t.status === "running" ? `Laying the parts: ${t.progress} ready` : t.status === "queued" ? "Waiting for the trial before it" : "Not started"}
          </Alert>
        )}
        {x && (
          <>
            {!x.ok && <Alert tone="bad">This layout breaks a rule or pieces are missing: it is never recommended.</Alert>}
            {missed && <Alert tone="warn">Not in these figures: {missed}. The units are not whole without them.</Alert>}
            <KpiStrip tight label="Trial totals">
              <Kpi label="Complete units" value={`${x.complete} / ${t.units}`} tone={x.complete < t.units ? "text-bad-fg" : "text-ok-fg"} sub={x.kept_back_by.length ? `Kept back by ${x.kept_back_by.join(", ")}` : undefined} />
              <Kpi label="Sheets" value={x.sheets} />
              <Kpi label="Cutting programs" value={x.programs} />
              <Kpi label="Sheet use" value={figure("utilisation", x.utilisation)} />
              <Kpi label="Cut length" value={`${figure("cut_length", x.cut_length)} m`} />
              <Kpi label="Pierces" value={x.pierces} />
              {x.pulled > 0 && <Kpi label="Later parts laid" value={x.pulled} />}
            </KpiStrip>
          </>
        )}
        {broken.map(([stock, v]) => <Alert key={stock} tone="bad"><Ltr>{stock}: {Object.entries(v).map(([k, n]) => `${k} ${typeof n === "object" ? JSON.stringify(n) : String(n)}`).join("; ")}</Ltr></Alert>)}
        {short.map((r) => <Alert key={r.stock} tone="bad"><Ltr>{r.stock}</Ltr>: missing <Ltr>{Object.entries(r.missing).map(([p, n]) => `${n} × ${p}`).join(", ")}</Ltr></Alert>)}
        {rows.length > 0 && <DataGrid rows={rows} columns={columns} rowKey={(r) => r.stock} filters={false} search={false} cards label="By thickness" exportName={`trial_${t.id}`} />}
        {rows.some((r) => r.notes.length) && (
          <details className="text-sm">
            <summary className="cursor-pointer text-muted font-semibold">How it was laid</summary>
            <ul className="mt-1.5 space-y-1 list-disc ps-5">
              {rows.flatMap((r) => r.notes.map((n, i) => <li key={`${r.stock}${i}`}><Ltr>{r.stock}: {n}</Ltr></li>))}
            </ul>
          </details>
        )}
        {drawn.length > 0 && (
          <div>
            <h3 className="filter-label mb-1.5">Cutting programs ({shots.length})</h3>
            <div className="thumbs">
              {drawn.map((s, i) => (
                <button key={s.picture} type="button" className="text-start" onClick={() => setShot(i)} aria-label={`${s.stock}, program ${s.n}, cut ${s.runs === 1 ? "once" : `${s.runs} times`}, ${s.pieces} pieces, use ${figure("utilisation", s.utilisation)}`}>
                  {/* eslint-disable-next-line @next/next/no-img-element -- a drawing the server made */}
                  <span className="thumb"><img src={nestLab.picture(t.id, s.picture!)} alt="" loading="lazy" /></span>
                  <span className="block text-xs mt-1"><Ltr>{s.stock} · ×{s.runs} · {figure("utilisation", s.utilisation)}</Ltr></span>
                </button>
              ))}
            </div>
          </div>
        )}
        {x && t.status === "done" && drawn.length < shots.length && (
          <Alert tone="warn">
            <div className="flex flex-wrap items-center gap-2">
              <span>{drawn.length ? "Some drawings are" : "The drawings are"} missing: the server stopped before they were made. Laying it again makes them; the figures may change a little.</span>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => onAgain(t.id)}>Lay it again</button>
            </div>
          </Alert>
        )}
      </div>
      {shot !== null && drawn[shot] && <Lightbox id={t.id} shots={drawn} at={shot} onAt={setShot} />}
    </SectionCard>
  );
}

function Lightbox({ id, shots, at, onAt }: { id: string; shots: Shot[]; at: number; onAt: (i: number | null) => void }) {
  const s = shots[at];
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight" && at < shots.length - 1) onAt(at + 1);
      else if (e.key === "ArrowLeft" && at > 0) onAt(at - 1);
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [at, shots.length, onAt]);
  const src = nestLab.picture(id, s.picture!);
  return (
    <Modal title={`${s.stock}, program ${s.n}`} sub={`Cut ${s.runs === 1 ? "once" : `${s.runs} times`}, ${s.pieces} pieces on a sheet`} icon={ImageIcon} width="max-w-6xl" onClose={() => onAt(null)}>
      <Meter value={s.utilisation} color={utilColor(s.utilisation * 100)} size="sm" label="Sheet use" valueText={figure("utilisation", s.utilisation)} className="mb-3" />
      {/* eslint-disable-next-line @next/next/no-img-element -- a drawing the server made */}
      <img className="lightbox-img" src={src} alt={`Layout of ${s.stock}, program ${s.n}`} />
      <div className="flex flex-wrap items-center gap-2 mt-3">
        <span className="me-auto text-xs text-muted tabnum">{at + 1} / {shots.length} · use {figure("utilisation", s.utilisation)}</span>
        <button type="button" className="btn btn-secondary btn-sm" disabled={at === 0} onClick={() => onAt(at - 1)}><ChevronLeft size={14} aria-hidden />Previous</button>
        <button type="button" className="btn btn-secondary btn-sm" disabled={at === shots.length - 1} onClick={() => onAt(at + 1)}>Next<ChevronRight size={14} aria-hidden /></button>
        <a className="btn btn-secondary btn-sm" href={src} target="_blank" rel="noreferrer">Open the drawing alone</a>
      </div>
    </Modal>
  );
}
