"use client";

import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import { createPortal } from "react-dom";

// A page's one bar of filters and actions moves up into the top bar
// (#top-slot, components/AppNav) from a laptop up, whenever it fits there on
// one line; otherwise it stays over the page. Ported from Production-Control
// components/FilterControls (LiftedBar), without its wrap-up mode: only the
// DOM node moves, so React state under it (a search box being typed in, a
// select) is kept.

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

export function LiftedBar({ className, children, title }: { className: string; children: ReactNode; title?: string }) {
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
      {host ? createPortal(children, host) : <div className={className} title={title}>{children}</div>}
      <span ref={anchor} hidden />
    </>
  );
}
