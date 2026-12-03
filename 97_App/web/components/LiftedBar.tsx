"use client";

import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { isEmbedded, parentOrigin } from "@/lib/embed";
import { BAR_ASK, BAR_HEARD, BAR_MESSAGE, BAR_PRESS, pressBar, readBar, type BarItem } from "@/lib/pageBar";
import { MODAL_EVENT, modalOpen } from "@/components/Modal";

// A page's one bar of filters and actions moves up into the top bar
// (#top-slot, components/AppNav) from a laptop up, whenever it fits there on
// one line; otherwise it stays over the page. Ported from Production-Control
// components/FilterControls (LiftedBar), without its wrap-up mode: only the
// DOM node moves, so React state under it (a search box being typed in, a
// select) is kept.
// Inside Production-Control's frame (D112) there is no top bar of ours: the bar
// stays here, hidden, and goes to the framing page as data (lib/pageBar) — it
// draws it in its own top bar and sends the presses back; what it cannot draw
// shows here (FramedBar).

type Lift = { up: boolean; downWidth: number };

function fitsSlot(el: HTMLElement, slot: HTMLElement): boolean {
  const room = slot.getBoundingClientRect().width;
  return room > 0 && el.getBoundingClientRect().width <= room + 0.5;
}

function settle(el: HTMLElement, anchor: HTMLElement, st: Lift, className: string, title?: string) {
  const parent = anchor.parentNode;
  if (!parent) return;
  if (el.className !== className) el.className = className;
  if (title !== undefined) { if (title) el.title = title; else el.removeAttribute("title"); }
  const slot = document.getElementById("top-slot");
  const focused = document.activeElement instanceof HTMLElement && el.contains(document.activeElement) ? document.activeElement : null;
  const down = () => {
    if (el.parentNode !== parent || el.nextSibling !== anchor) parent.insertBefore(el, anchor);
    st.up = false;
    st.downWidth = slot ? slot.getBoundingClientRect().width : 0;
  };
  const taken = !!slot?.firstElementChild && slot.firstElementChild !== el; // one bar up there at a time
  if (!slot || taken) down();
  else if (st.up) { if (!fitsSlot(el, slot)) down(); }
  else if (!el.isConnected || slot.getBoundingClientRect().width !== st.downWidth) {
    slot.appendChild(el);
    if (fitsSlot(el, slot)) st.up = true;
    else down();
  }
  if (focused && document.activeElement !== focused) focused.focus({ preventScroll: true });
}

const noSubscribe = () => () => {};

/** How long the framing page has to answer a bar it is told before the bar is shown here instead. */
const HEARD_WAIT_MS = 800;
/** A select's value and a switch's side change with no mark on the DOM: the bar is read again this long after a
 *  change, a click or a press, once React has drawn. */
const REDRAW_MS = 60;

/** The bar inside the frame: its real controls, out of sight (globals.css html.embedded [data-bar]), told to the
 *  framing page whenever they change. It is shown here instead (`data-alone`) when the framing page cannot draw it:
 *  no answer (an older Production-Control), fewer items drawn than told, or a control that does not travel (an input). */
function FramedBar({ className, children }: { className: string; children: ReactNode }) {
  const bar = useRef<HTMLDivElement>(null);
  const [alone, setAlone] = useState(false);
  const retell = useRef<(() => void) | null>(null);
  useEffect(() => {
    const el = bar.current;
    if (!el) return;
    const to = parentOrigin();
    let seq = 0;   // each bar told carries its number, and an answer is read only for the bar told last
    const post = (items: BarItem[], locked = false) => window.parent.postMessage({ type: BAR_MESSAGE, items, locked, n: ++seq }, to);
    let targets: ReadonlyMap<string, Element> = new Map();   // the real control behind each item told last
    let told = "", redraw = 0, unheard = 0;
    let ours = false;   // the framing page cannot draw this bar: it is shown here for this page's life
    const keepHere = () => { ours = true; window.clearTimeout(unheard); setAlone(true); post([]); };
    const tell = () => {
      if (ours) return;
      const read = readBar(el);
      if (!read.whole) return keepHere();
      const locked = modalOpen();
      const now = JSON.stringify([read.items, locked]);
      targets = read.targets;
      if (now === told) return;
      told = now;
      post(read.items, locked);
      window.clearTimeout(unheard);
      if (read.items.length) unheard = window.setTimeout(() => setAlone(true), HEARD_WAIT_MS);
    };
    const tellAgain = () => { told = ""; tell(); };
    const soon = (what = tell) => { window.clearTimeout(redraw); redraw = window.setTimeout(what, REDRAW_MS); };
    const onChange = () => soon();
    const changes = new MutationObserver(tell);
    changes.observe(el, { subtree: true, childList: true, attributes: true, characterData: true });
    el.addEventListener("change", onChange);
    el.addEventListener("click", onChange);
    const hear = (e: MessageEvent) => {
      if (e.source !== window.parent || e.origin !== to) return;
      const d = e.data as { type?: unknown; id?: unknown; value?: unknown; drawn?: unknown; n?: unknown } | null;
      if (!d || ours) return;
      if (d.type === BAR_ASK) tellAgain();   // the framing page woke up after our first bar was told
      else if (d.type === BAR_HEARD) {
        if (d.n !== seq) return;   // the answer to an earlier bar: this one's is on its way
        window.clearTimeout(unheard);
        if (typeof d.drawn === "number" && d.drawn !== targets.size) keepHere();
        else setAlone(false);
      } else if (d.type === BAR_PRESS && typeof d.id === "string" && !modalOpen()) {   // a dialog open here holds the bar
        pressBar(targets, d.id, typeof d.value === "string" ? d.value : undefined);
        // told again whatever came of it: the framing page shows the pick at once, and a press may change nothing
        soon(tellAgain);
      }
    };
    window.addEventListener("message", hear);
    window.addEventListener(MODAL_EVENT, tell);
    const gone = () => post([]);   // a full load leaves no effect to clean up after it
    window.addEventListener("pagehide", gone);
    retell.current = tell;
    tell();
    return () => {
      retell.current = null;
      changes.disconnect(); window.clearTimeout(redraw); window.clearTimeout(unheard);
      el.removeEventListener("change", onChange); el.removeEventListener("click", onChange);
      window.removeEventListener("message", hear); window.removeEventListener(MODAL_EVENT, tell); window.removeEventListener("pagehide", gone);
      post([]);
    };
  }, []);
  // every draw of the page: a select whose value follows the page's state (the address) is read when it has changed
  useEffect(() => { retell.current?.(); });
  return <div ref={bar} className={className} data-bar data-alone={alone ? "" : undefined}>{children}</div>;
}

export function LiftedBar(props: { className: string; children: ReactNode; title?: string }) {
  const framed = useSyncExternalStore(noSubscribe, isEmbedded, () => false);
  return framed ? <FramedBar className={props.className}>{props.children}</FramedBar> : <OwnBar {...props} />;
}

function OwnBar({ className, children, title }: { className: string; children: ReactNode; title?: string }) {
  const anchor = useRef<HTMLSpanElement>(null);
  const [node] = useState(() => (typeof document === "undefined" ? null : document.createElement("div")));
  const live = useSyncExternalStore(noSubscribe, () => true, () => false);
  const host = live ? node : null;
  const st = useRef<Lift>({ up: false, downWidth: -1 });

  useEffect(() => {
    if (!host) return;
    return () => { host.remove(); st.current = { up: false, downWidth: -1 }; };
  }, [host]);

  useLayoutEffect(() => {
    const a = anchor.current;
    if (!host || !a) return;
    settle(host, a, st.current, className, title ?? "");
  });

  // the room changing (window, sidebar) or the bar's own width changing: settled on the next frame
  useEffect(() => {
    const a = anchor.current;
    const slot = document.getElementById("top-slot");
    if (!host || !a || !slot) return;
    let frame = 0;
    const obs = new ResizeObserver(() => {
      if (!frame) frame = requestAnimationFrame(() => { frame = 0; settle(host, a, st.current, className); });
    });
    obs.observe(slot);
    obs.observe(host);
    return () => { obs.disconnect(); cancelAnimationFrame(frame); };
  }, [host, className]);

  return (
    <>
      {host ? createPortal(children, host) : <div className={className} title={title} data-bar>{children}</div>}
      <span ref={anchor} hidden />
    </>
  );
}
