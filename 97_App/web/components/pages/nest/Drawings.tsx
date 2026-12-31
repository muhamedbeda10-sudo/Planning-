"use client";

import { useEffect, useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight, ExternalLink, FileDown, Upload } from "lucide-react";
import { Button, Dialog, Fold, Notice, Status, Zoomable } from "hadi-ui";
import { urls, type Borrowed, type Missing, type NestLayout } from "@/lib/api";
import { Code, LinkButton } from "../bits";
import { HandLink, useByHand } from "../hand/Entry";

// The nest drawings of a plan's Nesting view and of Nest (#378), shown the same way on both: every layout with its
// drawing, its cutting file and what still holds it back, and the drawing over the whole window.

/** One layout of a block. `block` is the key of its block, `words` name it where the block is not in sight; review = why the
 *  block needs a look. */
export interface Shot { block: string; words: string; layout: NestLayout; review?: string }
const shotId = (s: Shot) => `${s.block}:${s.layout.layout}`;
const pieces = (l: NestLayout) => `L${l.layout}${l.sheets ? ` ×${l.sheets}` : ""}${l.pieces ? ` · ${l.pieces} pcs` : ""}`;
const checks = (l: NestLayout) => l.dxf_check ?? 0;
/** Places where two cuts run less than 2 mm apart: the machine would cut both. */
const near = (l: NestLayout) => l.dxf_near ?? 0;
const NEAR = "with two cuts less than 2 mm apart";
const places = (n: number) => `${n} ${n === 1 ? "place" : "places"}`;

/** The layout's cutting file (one cutting program, cut `sheets` times): it goes straight into the machine. One with a part whose
 *  drawing is missing is a draft, and is not offered as a cutting file. */
const Dxf = ({ l, main }: { l: NestLayout; main?: boolean }) => l.dxf && !checks(l)
  ? <a className={`hd-btn${main ? " hd-btn-main" : ""}`} href={urls.download(l.dxf)} download title={near(l) ? `${places(near(l))} ${NEAR}: ${l.dxf_near_text ?? ""}` : "Ready to cut: every piece from its drawing"}><FileDown aria-hidden /><span>DXF</span></a>
  : null;

/** The parts that are cut by the shape other models draw them with. */
export function Lent({ parts }: { parts: Borrowed[] }) {
  if (!parts.length) return null;
  return <Notice tone="info"><b>{parts.length} part{parts.length === 1 ? " has" : "s have"} the shape of other models.</b> Their own model has no drawing of them; two or more models draw them alike.
    <ul className="pg-list">{parts.map((p) => <li key={p.no}><Code>{p.model}</Code> <Code>{p.part}</Code>: as in <Code>{p.of.slice(0, 3).join(", ")}</Code></li>)}</ul></Notice>;
}
/** Why the files of a nesting made before 31-12 are not offered. */
export const OLD_FILES = "Its files hold the frame of the sheet, which the machine would cut.";

/** The parts that have no sure drawing, a line for each, model by model. */
export function Lacking({ parts }: { parts: Missing[] }) {
  const by = new Map<string, Map<string, Missing>>();
  for (const p of parts) {
    const of = by.get(p.model) ?? new Map<string, Missing>(), k = `${p.part}|${p.thk}|${p.why}`, had = of.get(k);
    of.set(k, had ? { ...had, pieces: had.pieces + p.pieces } : p); by.set(p.model, of);
  }
  return <ul className="pg-list">{[...by].map(([model, of]) => <li key={model}><b><Code>{model}</Code></b>
    <ul className="pg-list">{[...of].map(([k, p]) => <li key={k}><Code>{p.part}</Code>, {p.thk} mm, {p.pieces} pcs: {p.why}</li>)}</ul></li>)}</ul>;
}
export const ToProjects = () => <LinkButton main href="/projects/" icon={<Upload />}>Upload a drawing</LinkButton>;
export const HOW = "Upload the combined drawing of the model, then nest again: the parts take their shape from it.";

/** What stands between the layouts and the machine: how many are ready, and which part of which model still needs its drawing. */
export function NotReady({ layouts }: { layouts: NestLayout[] }) {
  const all = layouts, wait = all.filter((l) => checks(l));
  if (!wait.length) return null;
  const parts = wait.flatMap((l) => (l.dxf_missing ?? []).map((m) => ({ ...m, pieces: m.pieces * (l.sheets ?? 1) })));
  const count = new Set(parts.map((p) => `${p.model}|${p.part}|${p.thk}`)).size;
  return (
    <Notice tone="warning">
      <b>{dxfFiles(all)} of {all.length} cutting files are ready for the machine.</b> The others hold {count ? `${count} part${count === 1 ? "" : "s"} without a sure drawing` : "parts without a sure drawing"}. {HOW}
      {parts.length > 0 && <Fold title="Which part of which model"><Lacking parts={parts} /></Fold>}
      <ToProjects />
    </Notice>
  );
}
/** What must be put right before cutting: the parts whose drawing is missing, and the places where two cuts run side by side. */
const Check = ({ l }: { l: NestLayout }) => <>
  {checks(l) > 0 && <Notice tone="danger"><b>Not ready for the machine: {checks(l)} pieces have no sure drawing.</b> {HOW}
    {l.dxf_missing && <Lacking parts={l.dxf_missing} />}
    {l.dxf && <p><a href={urls.download(l.dxf)} download>Take the draft</a> <span className="hd-muted">to look at, not to cut: these pieces are drawn as they were laid.</span></p>}
    <ToProjects /></Notice>}
  <Lent parts={l.dxf_borrowed ?? []} />
  {near(l) > 0 && <Notice tone="danger"><b>{places(near(l))} {NEAR}.</b> The machine cuts both: nest again, or put it right in the file before cutting. <Code>{l.dxf_near_text}</Code></Notice>}
</>;

/** The drawings: `large` with the reasons in full, for the block beside the list; else a small one each. `nest`: the nesting they
 *  are of, whose sheets can be changed by hand; none for a way that was not taken. */
export function Drawings({ shots, nest, large, onOpen }: { shots: Shot[]; nest?: string; large?: boolean; onOpen: (id: string) => void }) {
  const byHand = useByHand(nest);
  return (
    <div className="pg-drawings" data-large={large || undefined}>
      {shots.map((s) => {
        const l = s.layout, name = `${s.words} · ${pieces(l)}`;
        return (
          <figure key={shotId(s)}>
            {l.image
              /* eslint-disable-next-line @next/next/no-img-element */
              ? <button type="button" onClick={() => onOpen(shotId(s))} title={`Open large: ${name}`}><img src={urls.image(l.image)} alt={name} loading="lazy" /></button>
              : <p className="hd-muted">No drawing</p>}
            <figcaption>
              {!large && <span className="hd-muted"><Code>{s.words}</Code></span>}
              <span className="pg-drawing-line">
                <b className="hd-grow"><Code>{pieces(l)}</Code></b>
                <Dxf l={l} />
                {nest && byHand && <HandLink nest={nest} block={s.block} drawn={l} />}
                {large && l.image && <a className="hd-btn hd-btn-quiet hd-btn-icon" href={urls.image(l.image)} target="_blank" rel="noreferrer" aria-label="Open the image on its own" title="Open the image on its own"><ExternalLink aria-hidden /></a>}
              </span>
              {!large && s.review && <Status tone="warning">Review</Status>}
              {large ? <Check l={l} /> : <>
                {checks(l) > 0 && <Status tone="danger">Not ready: {checks(l)} pcs without a drawing</Status>}
                {near(l) > 0 && <Status tone="danger">DXF: {places(near(l))} {NEAR}</Status>}
              </>}
            </figcaption>
          </figure>
        );
      })}
    </div>
  );
}

/** A block's cutting files in a table: how many are ready, and what holds the others. */
export function DxfCount({ layouts }: { layouts: NestLayout[] }) {
  const ready = dxfFiles(layouts), wait = layouts.filter((l) => checks(l)).length, close = layouts.reduce((a, l) => a + (checks(l) ? 0 : near(l)), 0);
  const todo = [wait && `${wait} not ready`, close && `${places(close)} too close`].filter(Boolean).join(", ");
  return todo ? <Status tone="danger">{ready} ready, {todo}</Status> : ready || "—";
}
/** The files that can go into the machine. */
export const dxfFiles = (layouts: NestLayout[]) => layouts.filter((l) => l.dxf && !checks(l)).length;
export const DXF_MEANS = { counts: "Cutting files that are ready for the machine, one for each layout: true arcs, an edge two parts share is one line, no frame of the sheet. Not ready: a part in it has no sure drawing yet. Too close: two cuts less than 2 mm apart." };

/** How many pictures are shown at once. */
export const PAGE = 60;
/** Every drawing of a day or a result, a page at a time. */
export function AllDrawings({ shots, nest, onOpen, first = PAGE }: { shots: Shot[]; nest?: string; onOpen: (id: string) => void; /** how many to begin with */ first?: number }) {
  const [n, setN] = useState(first);
  return (
    <div className="hd-stack">
      <Drawings shots={shots.slice(0, n)} nest={nest} onOpen={onOpen} />
      <More shown={n} of={shots.length} onMore={setN} />
    </div>
  );
}
/** What stands under a list that shows a part of its things. */
export function More({ shown, of, onMore }: { shown: number; of: number; onMore: (n: number) => void }) {
  if (of <= shown) return null;
  return <div className="hd-row"><span className="hd-muted">{shown} of {of}</span><Button onClick={() => onMore(shown + PAGE)}>Show {Math.min(PAGE, of - shown)} more</Button><Button variant="quiet" onClick={() => onMore(of)}>Show all</Button></div>;
}

/** A picture of the window: `words` stand beside its number, `under` under it, `action` at the end of the buttons. */
export interface Picture { id: string; src: string; name: string; words?: ReactNode; under?: ReactNode; action?: ReactNode }

/** One picture over the whole window, larger and smaller, with the ones before and after it: by its buttons and by the arrow keys. */
export function PictureWindow({ pictures, at, onAt }: { pictures: Picture[]; at: string | null; onAt: (id: string | null) => void }) {
  const i = pictures.findIndex((p) => p.id === at), p = pictures[i];
  const go = (by: number) => { const next = pictures[i + by]; if (next) onAt(next.id); };
  useEffect(() => {
    if (!p) return;
    const h = (e: KeyboardEvent) => {
      const step = e.altKey || e.ctrlKey || e.metaKey || e.shiftKey ? 0 : e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (step) { e.preventDefault(); go(step); }
    };
    window.addEventListener("keydown", h, true);
    return () => window.removeEventListener("keydown", h, true);
  });
  if (!p) return null;
  return (
    <Dialog open wide onClose={() => onAt(null)} title={p.name} actions={<>
      <span className="hd-muted hd-grow">{i + 1} of {pictures.length}{p.words && <> · {p.words}</>}</span>
      <Button icon={<ChevronLeft />} disabled={i === 0} onClick={() => go(-1)}>Previous</Button>
      <Button icon={<ChevronRight />} disabled={i === pictures.length - 1} onClick={() => go(1)}>Next</Button>
      <a className="hd-btn" href={p.src} target="_blank" rel="noreferrer"><ExternalLink aria-hidden /><span>Open image on its own</span></a>
      {p.action}
    </>}>
      <div className="pg-large pg-words">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <Zoomable key={p.id} label={p.name} min={0.5} max={5} height="calc(100dvh - 320px)"><img src={p.src} alt={p.name} /></Zoomable>
        {p.under}
      </div>
    </Dialog>
  );
}

/** The drawing of a layout over the whole window. What must be known before cutting it stands under it in full: its pieces are
 *  numbered on the drawing. */
export function DrawingWindow({ shots, nest, at, onAt }: { shots: Shot[]; nest?: string; at: string | null; onAt: (id: string | null) => void }) {
  const byHand = useByHand(nest);
  return <PictureWindow at={at} onAt={onAt} pictures={shots.flatMap((s) => (s.layout.image ? [{
    id: shotId(s), src: urls.image(s.layout.image), name: `${s.words} · ${pieces(s.layout)}`, action: <>{nest && byHand && <HandLink nest={nest} block={s.block} drawn={s.layout} />}<Dxf l={s.layout} main /></>,
    under: <>{s.review && <Notice tone="warning"><b>Review.</b> <Code>{s.review}</Code></Notice>}<Check l={s.layout} /></>,
  }] : []))} />;
}
