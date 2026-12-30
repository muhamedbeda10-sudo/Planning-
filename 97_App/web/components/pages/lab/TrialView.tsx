"use client";

import { useState } from "react";
import { Button, DataTable, Failed, Figure, Figures, Fold, Loading, Notice, Section, type Column } from "hadi-ui";
import { num } from "@/lib/format";
import { nestLab, type Program, type StockResult, type TrialResult } from "@/lib/nestLab";
import { byStock, figure, notLaid, settingsLine } from "@/lib/nestLabCalc";
import { reasonWords, shownWays, wayTitle } from "@/lib/nestWays";
import { useApi, usePoll } from "@/lib/useApi";
import { Code, exportAs, useTable } from "../bits";
import { PictureWindow } from "../nest/Drawings";
import { WaysTried } from "../nest/Ways";
import { TrialState } from "./parts";

type StockRow = StockResult & { stock: string };
type Shot = Program & { stock: string; n: number };
const piecesOf = (n: number) => (n === 1 ? "1 piece" : `${n} pieces`);
const times = (n: number) => (n === 1 ? "once" : `${n} times`);
const margins = (r: StockRow) => r.margins.map((m) => (new Set(m).size === 1 ? `${m[0]}` : m.join("/"))).join(", ");

/** the way taken; a trial made before 2026-12-30 says only its kit */
const taken = (r: StockRow) => wayTitle(r.way ?? (r.kit ? `kit ${r.kit}` : "free"));

const COLUMNS: Column<StockRow>[] = [
  { id: "stock", header: "Thickness", pinned: true, width: 110, value: (r) => r.stock, cell: (r) => <b><Code>{r.stock}</Code></b> },
  { id: "sheet", header: "Sheet", width: 110, value: (r) => r.sheet },
  { id: "sheets", header: "Sheets", kind: "number", width: 80, value: (r) => r.sheets },
  { id: "programs", header: "Programs", kind: "number", width: 95, value: (r) => r.programs },
  { id: "way", header: "Way taken", width: 190, value: taken, cell: (r) => <>{taken(r)}{r.rest ? `, ${r.rest} units after` : ""}</>, about: { counts: "How the pieces of this thickness were laid, and the units laid after the repeated ones" } },
  { id: "utilisation", header: "Use", kind: "number", width: 85, value: (r) => r.utilisation, cell: (r) => figure("utilisation", r.utilisation) },
  { id: "waste_m2", header: "Waste (m²)", kind: "number", width: 100, value: (r) => r.waste_m2, cell: (r) => num(r.waste_m2, 1) },
  { id: "offcut_m2", header: "Of it, one strip (m²)", kind: "number", width: 120, value: (r) => r.offcut_m2, cell: (r) => num(r.offcut_m2, 1) },
  { id: "cut_length", header: "Cut (m)", kind: "number", width: 90, value: (r) => r.cut_length, cell: (r) => figure("cut_length", r.cut_length) },
  { id: "pierces", header: "Pierces", kind: "number", width: 85, value: (r) => r.pierces },
  { id: "pulled", header: "Later parts", kind: "number", width: 100, value: (r) => r.pulled },
  { id: "margins", header: "Margin (mm)", width: 120, value: (r) => r.margins.map((m) => m.join("/")).join(" "), cell: (r) => <Code>{margins(r)}</Code>, about: { counts: "Left, right, bottom, top" } },
];

/** One trial: its figures, each thickness, and a drawing of every cutting program. `mark` changes when its state does. */
export function TrialView({ id, mark, onAgain }: { id: string; mark: string; onAgain: (id: string) => void }) {
  const { data: t, error, reload } = useApi(`trial:${id}:${mark}`, () => nestLab.trial(id));
  usePoll(reload, 3000, t?.status === "running" || t?.status === "queued");
  if (error && !t) return <Section title="Trial"><Failed title="The trial could not be read" onRetry={reload}>{error}</Failed></Section>;
  if (!t) return <Section title="Trial"><Loading rows={5} label="Reading the trial" /></Section>;
  return <Result key={t.id} t={t} onAgain={onAgain} />;
}

function Result({ t, onAgain }: { t: TrialResult; onAgain: (id: string) => void }) {
  const [at, setAt] = useState<string | null>(null);
  const table = useTable();
  const stocks = Object.keys(t.by_stock).sort(byStock);
  const rows: StockRow[] = stocks.map((stock) => ({ stock, ...t.by_stock[stock] }));
  const shots: Shot[] = stocks.flatMap((stock) => (t.programs[stock] ?? []).map((p, i) => ({ ...p, stock, n: i + 1 })));
  const drawn = shots.filter((s) => s.picture);
  const missed = notLaid(t.not_laid);
  const broken = Object.entries(t.violations).filter(([, v]) => Object.keys(v).length);
  const short = rows.filter((r) => Object.keys(r.missing).length), notes = rows.flatMap((r) => r.notes.map((n) => `${r.stock}: ${reasonWords(n)}`));
  const x = t.totals, tried = rows.filter((r) => r.tried?.length);
  return (
    <Section title={`${t.units} units`} note={settingsLine(t.config)} end={<TrialState t={t} />}>
      <div className="hd-stack">
        {t.status !== "done" && (
          <Notice tone={t.status === "failed" ? (t.why === "stopped" ? "warning" : "danger") : "info"}>
            {t.status === "failed" ? (t.why === "stopped" ? "Stopped before the end." : <Code>{t.why ?? "It failed"}</Code>) : t.status === "running" ? `Laying the parts: ${t.progress} ready` : t.status === "queued" ? "Waiting for the trial before it" : "Not started"}
          </Notice>
        )}
        {x && (
          <>
            {!x.ok && <Notice tone="danger">This layout breaks a rule or pieces are missing: it is never recommended.</Notice>}
            {missed && <Notice tone="warning">Not in these figures: {missed}. The units are not whole without them.</Notice>}
            <Figures label="Trial totals">
              <Figure value={`${x.complete} / ${t.units}`} label="Complete units" tone={x.complete < t.units ? "danger" : "success"} note={x.kept_back_by.length ? `Kept back by ${x.kept_back_by.join(", ")}` : undefined} />
              <Figure value={num(x.sheets)} label="Sheets" />
              <Figure value={num(x.programs)} label="Cutting programs" />
              <Figure value={figure("utilisation", x.utilisation)} label="Sheet use" />
              <Figure value={`${figure("cut_length", x.cut_length)} m`} label="Cut length" />
              <Figure value={num(x.pierces)} label="Pierces" />
              {x.pulled > 0 && <Figure value={num(x.pulled)} label="Later parts laid" />}
            </Figures>
          </>
        )}
        {broken.map(([stock, v]) => <Notice key={stock} tone="danger"><Code>{stock}: {Object.entries(v).map(([k, n]) => `${k} ${typeof n === "object" ? JSON.stringify(n) : String(n)}`).join("; ")}</Code></Notice>)}
        {short.map((r) => <Notice key={r.stock} tone="danger"><Code>{r.stock}</Code>: missing <Code>{Object.entries(r.missing).map(([p, n]) => `${n} × ${p}`).join(", ")}</Code></Notice>)}
        {rows.length > 0 && <DataTable {...table} label="By thickness" noun={{ one: "thickness", other: "thicknesses" }} rows={rows} columns={COLUMNS} rowKey={(r) => r.stock} zoom={false} phone="cards" onExport={exportAs(`trial_${t.id}`, COLUMNS)} />}
        {tried.length > 0 && (
          <Fold title="The ways that were tried">
            <div className="hd-stack">{tried.map((r) => <div key={r.stock}><b><Code>{r.stock}</Code></b><WaysTried ways={shownWays(r.tried!, r.way!)} /></div>)}</div>
          </Fold>
        )}
        {notes.length > 0 && <Fold title="How it was laid" count={notes.length}><ul className="pg-list">{notes.map((n, i) => <li key={i}><Code>{n}</Code></li>)}</ul></Fold>}
        {drawn.length > 0 && (
          <Section level={3} title="Cutting programs" note={`${shots.length}`}>
            <div className="pg-drawings">
              {drawn.map((s) => (
                <figure key={s.picture}>
                  <button type="button" onClick={() => setAt(s.picture)} aria-label={`${s.stock}, program ${s.n}, cut ${times(s.runs)}, ${piecesOf(s.pieces)}, use ${figure("utilisation", s.utilisation)}`}>
                    {/* eslint-disable-next-line @next/next/no-img-element -- a drawing the server made */}
                    <img src={nestLab.picture(t.id, s.picture!)} alt="" loading="lazy" />
                  </button>
                  <figcaption><Code>{s.stock} · ×{s.runs} · {figure("utilisation", s.utilisation)}</Code></figcaption>
                </figure>
              ))}
            </div>
          </Section>
        )}
        {x && t.status === "done" && drawn.length < shots.length && (
          <Notice tone="warning" action={<Button onClick={() => onAgain(t.id)}>Lay it again</Button>}>
            {drawn.length ? "Some drawings are" : "The drawings are"} missing: the server stopped before they were made. Laying it again makes them; the figures may change a little.
          </Notice>
        )}
      </div>
      <PictureWindow at={at} onAt={setAt} pictures={drawn.map((s) => ({
        id: s.picture!, src: nestLab.picture(t.id, s.picture!), name: `${s.stock}, program ${s.n}`, words: `Cut ${times(s.runs)}, ${piecesOf(s.pieces)} on a sheet, use ${figure("utilisation", s.utilisation)}`,
      }))} />
    </Section>
  );
}
