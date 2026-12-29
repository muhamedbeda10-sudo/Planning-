"use client";

import { useEffect, useId, useRef, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";
import { X, type LucideIcon } from "lucide-react";

// A centred popup over a dimmed page: Escape or a click on the dim closes it
// (unless `busy` — a save in flight is not abandoned half-way), the page
// behind stops scrolling, and focus moves into it and back out when it
// closes. Only its body scrolls, under a title that stays; a body whose
// table sits straight in it (TableFrame) lets the table take the rest of the
// window and scroll in its own frame instead — one scroll, with what is above
// the table (tabs, counts, toggles) kept in view (app/globals.css,
// .modal-body). It is drawn straight into the page's `.old` (a portal) — where the
// control and table styles live — so it can be opened from anywhere,
// a table row included, without breaking the markup there. Only ever
// rendered in the browser (after a click, or a poll's news), so the document
// is there. Popups stack: one opened over another takes Escape and Tab alone
// until it closes.

/** The open popups, the last one on top — the only one the keys reach. */
const stack: object[] = [];
/** Whether a popup is open: it takes Escape, so a panel under it (Popover) leaves the key alone. */
export const popupOpen = () => stack.length > 0;

export const FOCUSABLE = "a[href], button:not([disabled]), input:not([type=hidden]):not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])";

// Keeps Tab and Shift+Tab inside `box` while it is open as a dialog: the page
// behind is only dimmed, not inert, so without this the keys walk focus out
// into it. Called from a keydown handler; a key other than Tab is left alone.
// Focus that is already outside the box (or on the box itself) goes to its
// first or last control, so the trap also recovers it.
export function trapTab(ev: KeyboardEvent, box: HTMLElement | null) {
  if (ev.key !== "Tab" || !box) return;
  const items = Array.from(box.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((el) => el.offsetParent !== null || el === document.activeElement);
  if (items.length === 0) { ev.preventDefault(); box.focus(); return; }
  const first = items[0];
  const last = items[items.length - 1];
  const active = document.activeElement as HTMLElement | null;
  const inside = active !== null && active !== box && box.contains(active);
  if (ev.shiftKey) {
    if (!inside || active === first) { ev.preventDefault(); last.focus(); }
  } else if (!inside || active === last) { ev.preventDefault(); first.focus(); }
}

/** Puts `box` on the popups' stack while it is mounted: on top, Escape calls
 *  `close` and Tab stays inside `box`; under another, it leaves both keys to
 *  that one. The Escape is claimed (marked handled) before anything under it
 *  reads it, so a window under it stays; with `stopEscape` nothing else hears
 *  it at all (a small panel over a popup, whose controls have no Escape of
 *  their own). Modal, Drawer and FloatingPanel stack through it. */
export function useLayer(box: RefObject<HTMLElement | null>, close: () => void, stopEscape = false) {
  const closeRef = useRef(close);
  useEffect(() => { closeRef.current = close; });
  useEffect(() => {
    const me = {};
    stack.push(me);
    const top = () => stack[stack.length - 1] === me;
    const claim = (ev: KeyboardEvent) => {
      if (ev.key !== "Escape" || !top()) return;
      ev.preventDefault();
      if (stopEscape) { ev.stopImmediatePropagation(); closeRef.current(); }
    };
    const onKey = (ev: KeyboardEvent) => {
      if (!top()) return;
      if (ev.key === "Escape") closeRef.current();
      trapTab(ev, box.current);
    };
    window.addEventListener("keydown", claim, true);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", claim, true);
      window.removeEventListener("keydown", onKey);
      stack.splice(stack.indexOf(me), 1);
      };
  }, [box, stopEscape]);
}

/** A side drawer over a dimmed page (the phone's menu): a dialog on the
 *  popups' stack whose focus starts on `initialFocus` (else the panel), stays
 *  inside on Tab, and goes back where it was when it closes; Escape or the
 *  dim closes it. */
export function Drawer({ label, onClose, initialFocus, className = "", panelClassName = "", children }: {
  label: string;
  onClose: () => void;
  initialFocus?: RefObject<HTMLElement | null>;
  className?: string;
  panelClassName?: string;
  children: ReactNode;
}) {
  const box = useRef<HTMLDivElement>(null);
  useLayer(box, onClose);
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    (initialFocus?.current ?? box.current)?.focus();
    return () => before?.focus?.();
  }, [initialFocus]);
  return (
    <div className={`fixed inset-0 z-50 ${className}`} role="dialog" aria-modal="true" aria-label={label}>
      <button type="button" aria-label={`Close ${label.toLowerCase()}`} onClick={onClose} className="absolute inset-0 bg-black/45 backdrop-blur-[2px] animate-[drawerfade_0.2s_ease-out]" />
      <div ref={box} tabIndex={-1} className={`absolute top-0 h-full bg-surface text-foreground shadow-2xl flex flex-col outline-none ${panelClassName}`}>{children}</div>
    </div>
  );
}

/** What a popup is about — its colour: the icon's tile and the line over the
 *  head. One per area of the app, the same wherever that area's popups open:
 *  `brand` planning and production, `closeout` anything of the ERP's, `material`
 *  stock and consumption, `people` workers and accounts, `ai` the assistant,
 *  `settings` the admin's lists, `danger` a destructive question. */
export type ModalTone = "brand" | "closeout" | "material" | "people" | "ai" | "settings" | "danger";

/** A titled group inside a popup's body — a form's "who", "when", "what": a
 *  small heading in the popup's colour over its fields. */
export function ModalSection({ title, hint, children, className = "" }: { title: React.ReactNode; hint?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <section className={`modal-section ${className}`}>
      <header className="modal-section-head">
        <h3 className="modal-section-title">{title}</h3>
        {hint && <p className="modal-section-hint">{hint}</p>}
      </header>
      <div className="modal-section-body">{children}</div>
    </section>
  );
}

/** A popup's buttons, in a bar that stays at its foot while the body scrolls:
 *  the way out on the left of the main action, at the end. `start`: what sits
 *  at the other end (a count, a note, a secondary link). */
export function ModalActions({ children, start, className = "" }: { children: React.ReactNode; start?: React.ReactNode; className?: string }) {
  return (
    <div className={`modal-actions ${className}`}>
      {start && <div className="modal-actions-start">{start}</div>}
      {children}
    </div>
  );
}

export function Modal({
  title,
  sub,
  icon: Icon,
  tone = "brand",
  onClose,
  busy = false,
  width = "max-w-2xl",
  focusField = true,
  quiet = false,
  children,
}: {
  title: React.ReactNode;
  sub?: React.ReactNode;
  /** The popup's icon, in a tile of its tone's colour beside the title. */
  icon?: LucideIcon;
  tone?: ModalTone;
  onClose: () => void;
  /** A save is running: the popup stays until it answers. */
  busy?: boolean;
  width?: string;
  /** Focus the first field when it opens — a form's. A list whose rows hold
   *  controls passes false: the popup itself takes the focus, so it does not
   *  open scrolled to the first row's control with the keys on it. Read when
   *  it opens; a later change is not followed. */
  focusField?: boolean;
  /** It opened by itself (news), not from a click: the focus stays where the
   *  person is — a figure half typed in a cell is not recorded by the popup
   *  taking the focus from it. Tab still comes into the popup. Read when it
   *  opens. */
  quiet?: boolean;
  children: React.ReactNode;
}) {
  const box = useRef<HTMLDivElement>(null);
  // the popup is named by its title on screen, whatever the title holds (a name with a badge, a link): audit UI-23
  const titleId = useId();
  const body = useRef<HTMLDivElement>(null);
  const focusFieldRef = useRef(focusField);
  const quietRef = useRef(quiet);
  useLayer(box, () => { if (!busy) onClose(); });

  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    // the first field (unless told not to), or the body — the part that
    // scrolls, so the keys (arrows, Page Down) scroll it from the start
    const first = focusFieldRef.current ? box.current?.querySelector<HTMLElement>("input:not([type=hidden]):not([disabled]), select:not([disabled]), textarea:not([disabled])") : null;
    if (!quietRef.current) (first ?? body.current ?? box.current)?.focus();
    return () => {
      document.body.style.overflow = overflow;
      before?.focus?.();
    };
  }, []);

  return createPortal(
    <div className="fixed inset-0 z-50 grid place-items-center p-3 no-print" role="dialog" aria-modal="true" aria-labelledby={titleId}>
      <button type="button" aria-label="Close" tabIndex={-1} onClick={() => { if (!busy) onClose(); }} className="modal-scrim cursor-default" />
      <div ref={box} tabIndex={-1} className={`modal-box modal-tone-${tone} relative w-full ${width} max-h-[92dvh] flex flex-col overflow-hidden bg-surface border rounded-xl shadow-lg outline-none`}>
        <div className="modal-head">
          {Icon && <span className="modal-icon" aria-hidden><Icon size={18} /></span>}
          <div className="min-w-0 flex-1">
            <div role="heading" aria-level={2} id={titleId} className="modal-title">{title}</div>
            {sub && <p className="modal-sub">{sub}</p>}
          </div>
          <button type="button" onClick={onClose} disabled={busy} aria-label="Close" title="Close" className="modal-close icon-btn"><X size={16} aria-hidden /></button>
        </div>
        <div ref={body} tabIndex={-1} className="modal-body flex-1 min-h-0 overflow-y-auto p-4 outline-none">{children}</div>
      </div>
    </div>,
    document.querySelector(".old") ?? document.body,
  );
}
