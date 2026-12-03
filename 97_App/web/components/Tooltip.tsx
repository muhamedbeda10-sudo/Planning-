"use client";

import { cloneElement, isValidElement, useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type ReactElement, type ReactNode } from "react";
import { createPortal } from "react-dom";

const EDGE = 8;
const GAP = 6;

/**
 * The one tooltip (Production-Control components/Tooltip): opens on hover
 * after a short pause and on keyboard focus, closes on leave, blur, Escape
 * and scroll. Drawn on the body at a fixed position, so no table scroll box
 * clips it; kept inside the window and flipped where it would run off.
 */
export function Tooltip({ content, children, side = "top", delay = 250 }: {
  content: ReactNode;
  children: ReactElement<Record<string, unknown>>;
  side?: "top" | "bottom";
  delay?: number;
}) {
  const id = useId();
  const ref = useRef<HTMLSpanElement>(null);
  const bubble = useRef<HTMLSpanElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [pos, setPos] = useState<{ x: number; top: number; bottom: number; below: boolean } | null>(null);

  const show = useCallback((now = false) => {
    clearTimeout(timer.current ?? undefined);
    const open = () => {
      const r = ref.current?.getBoundingClientRect();
      if (!r) return;
      setPos({ x: r.left + r.width / 2, top: r.top, bottom: r.bottom, below: side === "bottom" || r.top < 48 });
    };
    if (now) open(); else timer.current = setTimeout(open, delay);
  }, [delay, side]);
  const hide = useCallback(() => { clearTimeout(timer.current ?? undefined); setPos(null); }, []);

  useLayoutEffect(() => {
    const el = bubble.current;
    if (!pos || !el) return;
    const { width, height } = el.getBoundingClientRect();
    const half = width / 2;
    const x = Math.max(half + EDGE, Math.min(pos.x, window.innerWidth - half - EDGE));
    let below = pos.below;
    if (below && pos.bottom + GAP + height > window.innerHeight - EDGE && pos.top - GAP - height >= EDGE) below = false;
    else if (!below && pos.top - GAP - height < EDGE) below = true;
    el.style.left = `${x}px`;
    el.style.top = `${below ? pos.bottom + GAP : pos.top - GAP}px`;
    el.style.transform = below ? "translate(-50%, 0)" : "translate(-50%, -100%)";
    el.style.visibility = "visible";
  }, [pos]);

  const open = pos !== null;
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") hide(); };
    window.addEventListener("keydown", onKey);
    window.addEventListener("scroll", hide, true);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("scroll", hide, true); };
  }, [open, hide]);
  useEffect(() => () => clearTimeout(timer.current ?? undefined), []);

  if (content === null || content === undefined || content === "") return children;
  const trigger = isValidElement(children) ? cloneElement(children, { "aria-describedby": pos ? id : undefined }) : children;
  return (
    <span ref={ref} className="inline-flex max-w-full" onMouseEnter={() => show()} onMouseLeave={hide} onFocus={() => show(true)} onBlur={hide}>
      {trigger}
      {pos && createPortal(
        <span ref={bubble} id={id} role="tooltip" className="tooltip" style={{ left: 0, top: 0, visibility: "hidden" }}>{content}</span>,
        document.body,
      )}
    </span>
  );
}
