"use client";

import { useEffect, useRef } from "react";
import { ChevronLeft, ChevronRight, FileDown, Image as ImageIcon, TriangleAlert } from "lucide-react";
import { urls, type NestLayout } from "@/lib/api";
import { Badge } from "@/components/Badge";
import { Modal, ModalActions } from "@/components/Modal";
import { Alert, Ltr } from "@/components/primitives";

// The nest drawings of a plan's Nesting tab and of Free nesting (#378): one thumbnail per layout, the lightbox that pages
// through them with the arrow keys, and each layout's DXF link. One component, so both screens show a nesting the same way.

/** One layout's drawing. title = its block, label = the thumbnail's caption, caption = the lightbox's line; review = why it needs a look. */
export interface Shot { src: string; title: string; label: string; caption: string; layout: NestLayout; review?: string }

export function ShotThumbs({ shots, onShot }: { shots: Shot[]; onShot: (i: number) => void }) {
  return (
    <div className="thumbs">
      {shots.map((x, i) => (
        <button key={x.src} type="button" className="thumb" onClick={() => onShot(i)} title={x.caption}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={urls.image(x.src)} alt={x.caption} loading="lazy" />
          <span className="thumb-cap ltr">{x.label}</span>
          {x.review && <span className="absolute top-1.5 start-1.5"><Badge tone="warning" icon={<TriangleAlert size={11} />}>Review</Badge></span>}
        </button>
      ))}
    </div>
  );
}

/** The enlarged drawing `at` of `shots`, with Previous / Next (and the arrow keys), its DXF and the image on its own. */
export function ShotLightbox({ shots, at, onAt }: { shots: Shot[]; at: number | null; onAt: (i: number | null) => void }) {
  if (at === null || !shots[at]) return null;
  const s = shots[at];
  const prev = () => onAt(at > 0 ? at - 1 : at), next = () => onAt(at < shots.length - 1 ? at + 1 : at);
  return (
    <Modal title={<Ltr>{s.title}</Ltr>} sub={<Ltr>{s.caption}</Ltr>} icon={ImageIcon} width="max-w-6xl" onClose={() => onAt(null)}>
      <LightboxKeys onPrev={prev} onNext={next} />
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img className="lightbox-img" src={urls.image(s.src)} alt={s.caption} />
      {s.review && <Alert tone="warn" className="mt-3"><Ltr>{s.review}</Ltr></Alert>}
      {!!s.layout.dxf_check && <Alert tone="warn" className="mt-3"><b>DXF: {s.layout.dxf_check} piece(s) on the red CHECK layer</b> — replace them in CypCut before cutting. <Ltr>{s.layout.dxf_check_text}</Ltr></Alert>}
      <ModalActions>
        <span className="me-auto text-xs text-muted tabnum ltr">{at + 1} / {shots.length}</span>
        <button type="button" className="btn btn-secondary btn-sm" disabled={at === 0} onClick={prev}><ChevronLeft size={14} aria-hidden />Previous</button>
        <button type="button" className="btn btn-secondary btn-sm" disabled={at === shots.length - 1} onClick={next}>Next<ChevronRight size={14} aria-hidden /></button>
        {s.layout.dxf && <DxfLink l={s.layout} label="DXF" />}
        <a className="btn btn-primary btn-sm" href={urls.image(s.src)} target="_blank" rel="noreferrer">Open image on its own</a>
      </ModalActions>
    </Modal>
  );
}

/** Download link of one layout's cut-ready DXF (one cutting program; cut `sheets` times). Red when pieces are on the CHECK layer. */
export function DxfLink({ l, label }: { l: NestLayout; label: string }) {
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
