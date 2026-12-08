"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { X, type LucideIcon } from "lucide-react";

// A centred popup over a dimmed page (Production-Control components/Modal):
// Escape or a click on the dim closes it, the page behind stops scrolling,
// focus moves into it and back out when it closes, and Tab stays inside.

/** Told on the window when a dialog opens or closes: inside Production-Control's frame the page's bar, drawn up in
 *  its top bar, is locked while one is open (components/LiftedBar). */
export const MODAL_EVENT = "planning:modal";
let dialogs = 0;   // how many are open now (one can open over another)
export const modalOpen = () => dialogs > 0;
const countDialog = (by: 1 | -1) => { dialogs += by; window.dispatchEvent(new Event(MODAL_EVENT)); };

export const FOCUSABLE = "a[href], button:not([disabled]), input:not([type=hidden]):not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])";

export function trapTab(ev: KeyboardEvent, box: HTMLElement | null) {
  if (ev.key !== "Tab" || !box) return;
  const items = Array.from(box.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((el) => el.offsetParent !== null);
  if (items.length === 0) { ev.preventDefault(); box.focus(); return; }
  const first = items[0];
  const last = items[items.length - 1];
  const active = document.activeElement as HTMLElement | null;
  const inside = active !== null && active !== box && box.contains(active);
  if (ev.shiftKey) {
    if (!inside || active === first) { ev.preventDefault(); last.focus(); }
  } else if (!inside || active === last) { ev.preventDefault(); first.focus(); }
}

export function Modal({ title, sub, icon: Icon, onClose, width = "max-w-2xl", children, footer }: {
  title: ReactNode;
  sub?: ReactNode;
  icon?: LucideIcon;
  onClose: () => void;
  width?: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  const box = useRef<HTMLDivElement>(null);
  const closeRef = useRef(onClose);
  useEffect(() => { closeRef.current = onClose; });

  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    box.current?.focus();
    countDialog(1);
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") closeRef.current();
      trapTab(ev, box.current);
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      countDialog(-1);
      document.body.style.overflow = overflow;
      before?.focus?.();
    };
  }, []);

  return createPortal(
    <div className="fixed inset-0 z-50 grid place-items-center p-3" role="dialog" aria-modal="true" aria-label={typeof title === "string" ? title : undefined}>
      <button type="button" aria-label="Close" tabIndex={-1} onClick={onClose} className="modal-scrim cursor-default" />
      <div ref={box} tabIndex={-1} className={`modal-box relative w-full ${width} max-h-[92dvh] flex flex-col overflow-hidden bg-surface border rounded-xl shadow-lg outline-none`}>
        <div className="modal-head">
          {Icon && <span className="modal-icon" aria-hidden><Icon size={18} /></span>}
          <div className="min-w-0 flex-1">
            <div role="heading" aria-level={2} className="modal-title">{title}</div>
            {sub && <p className="modal-sub">{sub}</p>}
          </div>
          <button type="button" onClick={onClose} aria-label="Close" title="Close (Esc)" className="icon-btn"><X size={16} aria-hidden /></button>
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto p-4">
          {children}
          {footer && <div className="modal-actions">{footer}</div>}
        </div>
      </div>
    </div>,
    document.querySelector("main") ?? document.body,
  );
}
