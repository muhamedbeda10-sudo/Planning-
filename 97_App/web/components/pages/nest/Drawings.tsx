"use client";

import { useEffect, useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight, ExternalLink, FileDown } from "lucide-react";
import { Button, Dialog, Notice, Status, Zoomable } from "hadi-ui";
import { urls, type NestLayout } from "@/lib/api";
import { Code } from "../bits";
import { HandLink, useByHand } from "../hand/Entry";

// The nest drawings of a plan's Nesting view and of Nest (#378), shown the same way on both: every layout with its
// drawing, its cut-ready DXF and what must be put right in it before cutting, and the drawing over the whole window.

/** One layout of a block. `block` is the key of its block, `words` name it where the block is not in sight; review = why the
 *  block needs a look. */
export interface Shot { block: string; words: string; layout: NestLayout; review?: string }
const shotId = (s: Shot) => `${s.block}:${s.layout.layout}`;
const pieces = (l: NestLayout) => `L${l.layout}${l.sheets ? ` ×${l.sheets}` : ""}${l.pieces ? ` · ${l.pieces} pcs` : ""}`;
const checks = (l: NestLayout) => l.dxf_check ?? 0;
const CHECK = "on the red CHECK layer";
/** Places where two cuts run less than 2 mm apart: the machine would cut both. */
const near = (l: NestLayout) => l.dxf_near ?? 0;
const NEAR = "with two cuts less than 2 mm apart";
const places = (n: number) => `${n} ${n === 1 ? "place" : "places"}`;

/** The layout's DXF, cut-ready (one cutting program; cut `sheets` times). */
const Dxf = ({ l, main }: { l: NestLayout; main?: boolean }) => l.dxf
  ? <a className={`hd-btn${main ? " hd-btn-main" : ""}`} href={urls.download(l.dxf)} download title={[checks(l) && `${checks(l)} piece(s) ${CHECK}: ${l.dxf_check_text ?? ""}`, near(l) && `${places(near(l))} ${NEAR}: ${l.dxf_near_text ?? ""}`].filter(Boolean).join(". ") || "Cut-ready DXF: every piece from its drawing"}><FileDown aria-hidden /><span>DXF</span></a>
  : null;
/** What must be put right before cutting: the pieces that were not drawn from their own outline, and the places where two cuts
 *  run side by side, each piece with its number on the drawing. */
const Check = ({ l }: { l: NestLayout }) => <>
  {checks(l) > 0 && <Notice tone="danger"><b>DXF: {checks(l)} piece(s) {CHECK}.</b> Replace them in CypCut before cutting. <Code>{l.dxf_check_text}</Code></Notice>}
  {near(l) > 0 && <Notice tone="danger"><b>DXF: {places(near(l))} {NEAR}.</b> Join the two lines or move the part in CypCut before cutting. <Code>{l.dxf_near_text}</Code></Notice>}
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
                {nest && byHand && <HandLink nest={nest} block={s.block} layout={l.layout} />}
                {large && l.image && <a className="hd-btn hd-btn-quiet hd-btn-icon" href={urls.image(l.image)} target="_blank" rel="noreferrer" aria-label="Open the image on its own" title="Open the image on its own"><ExternalLink aria-hidden /></a>}
              </span>
              {!large && s.review && <Status tone="warning">Review</Status>}
              {large ? <Check l={l} /> : <>
                {checks(l) > 0 && <Status tone="danger">DXF: {checks(l)} {CHECK}</Status>}
                {near(l) > 0 && <Status tone="danger">DXF: {places(near(l))} {NEAR}</Status>}
              </>}
            </figcaption>
          </figure>
        );
      })}
    </div>
  );
}

/** A block's DXF files in a table: how many, and the pieces in them that must be replaced before cutting. */
export function DxfCount({ layouts }: { layouts: NestLayout[] }) {
  const files = dxfFiles(layouts), bad = layouts.reduce((a, l) => a + checks(l), 0), close = layouts.reduce((a, l) => a + near(l), 0);
  const todo = [bad && `${bad} to replace`, close && `${places(close)} too close`].filter(Boolean).join(", ");
  return todo ? <Status tone="danger">{files}, {todo}</Status> : files || "—";
}
export const dxfFiles = (layouts: NestLayout[]) => layouts.filter((l) => l.dxf).length;
export const DXF_MEANS = { counts: "Cut-ready DXF files, one for each layout: true arcs, and an edge two parts share is one line. To replace: pieces on the red CHECK layer, to be put right in CypCut before cutting. Too close: two cuts less than 2 mm apart." };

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
    id: shotId(s), src: urls.image(s.layout.image), name: `${s.words} · ${pieces(s.layout)}`, action: <>{nest && byHand && <HandLink nest={nest} block={s.block} layout={s.layout.layout} />}<Dxf l={s.layout} main /></>,
    under: <>{s.review && <Notice tone="warning"><b>Review.</b> <Code>{s.review}</Code></Notice>}<Check l={s.layout} /></>,
  }] : []))} />;
}
